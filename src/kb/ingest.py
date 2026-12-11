"""Document ingestion: PDF -> page-aware text -> chunks with citation metadata.

Every chunk keeps the document id, the printed page label (e.g. "8-3"), the PDF page
number, and the nearest section heading, so a citation can always be traced back.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, StrictInt, ValidationError, field_validator, model_validator

from .config import ROOT, Settings, configure_logging, load_env

CHUNKER_VERSION = "1"
MAX_CHUNK_CHARS = 900
MIN_PAGE_CHARS = 200  # a real text page shorter than this is treated as suspicious
MAX_PDF_BYTES = 200 * 1024 * 1024
DASH = "–"  # printed page labels use an en dash: "8–3"

_NOISE = re.compile(
    r"^(CHAPTER \d+ \|.*|General Technical Report FPL.GTR.282|\d{1,2}[–-]\d{1,3}|[A-Za-z]?\s*\d{1,2}[–-]\d{1,3}\s+General Technical Report.*)$"
)
_RUN_IN = re.compile(r"^([A-Z][A-Za-z ,\-/()]{3,60})—(?=[A-Z])")


class IngestError(Exception):
    """Raised when ingestion cannot be completed honestly."""


@dataclass
class Chunk:
    id: str
    doc_id: str
    doc_title: str
    page_label: str
    pdf_page: int
    section: str
    text: str


@dataclass
class IngestReport:
    documents: int = 0
    pages_expected: int = 0
    pages_extracted: int = 0
    chunks: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    source_sha256: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors and self.pages_extracted == self.pages_expected > 0


class _Section(BaseModel):
    label: str = Field(min_length=1)
    chapter: str = Field(min_length=1)
    first_pdf_page: StrictInt = Field(ge=1)  # strict: ingestion consumes the raw dict, so no "95" -> 95 coercion
    last_pdf_page: StrictInt = Field(ge=1)

    @model_validator(mode="after")
    def _ordered(self) -> _Section:
        if self.last_pdf_page < self.first_pdf_page:
            raise ValueError("last_pdf_page is before first_pdf_page")
        return self


class _Document(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    file: str = Field(min_length=1)
    retrieved: str = Field(min_length=1)
    licence: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_url: str
    download_url: str
    sections: list[_Section] = Field(min_length=1)

    @field_validator("source_url", "download_url")
    @classmethod
    def _http_url(cls, v: str) -> str:
        parts = urlsplit(v)
        if parts.scheme not in {"http", "https"} or not parts.netloc:  # these become links in the UI
            raise ValueError("must be an http(s) URL")
        return v


class _Manifest(BaseModel):
    # Extra fields (e.g. short_title) are allowed: descriptive metadata must not break ingestion.
    collection_name: str = Field(min_length=1)
    collection_description: str
    documents: list[_Document] = Field(min_length=1)


def _manifest_problem(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors()[:5]:
        loc = ".".join(str(p) for p in err["loc"])
        parts.append(f"{loc}: {'missing field' if err['type'] == 'missing' else err['msg']}")
    return "corpus manifest invalid: " + "; ".join(parts)


def load_corpus(path: Path) -> dict:
    """Read and validate the corpus manifest; return the raw dict (the fingerprint hashes it unchanged)."""
    try:
        data = json.loads(Path(path).read_text())
    except json.JSONDecodeError as exc:
        raise IngestError(f"corpus manifest {Path(path).name} is not valid JSON: line {exc.lineno}") from exc
    try:
        _Manifest.model_validate(data)
    except ValidationError as exc:
        raise IngestError(_manifest_problem(exc)) from exc
    return data


def resolve_file(doc: dict) -> Path:
    p = Path(doc["file"])
    return p if p.is_absolute() else ROOT / p


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def extract_page_texts(pdf: Path, first: int, last: int) -> list[str]:
    """Return one text string per PDF page in [first, last] (1-based, inclusive)."""
    if shutil.which("pdftotext") is None:
        raise IngestError("pdftotext (poppler-utils) is required: sudo apt install poppler-utils")
    try:
        proc = subprocess.run(
            ["pdftotext", "-f", str(first), "-l", str(last), str(pdf), "-"],
            capture_output=True,
            timeout=300,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise IngestError(f"pdftotext timed out on {pdf.name}") from exc
    if proc.returncode != 0:
        raise IngestError(f"pdftotext failed on {pdf.name}: {proc.stderr.decode(errors='replace')[:200]}")
    pages = proc.stdout.decode("utf-8", errors="replace").split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    expected = last - first + 1
    if len(pages) != expected:
        raise IngestError(f"expected {expected} pages from {pdf.name} [{first}-{last}], got {len(pages)}")
    return pages


def clean_page(text: str) -> list[list[str]]:
    """Drop running headers/footers; return paragraphs (blank-line separated) as lists of lines."""
    lines = [ln.rstrip() for ln in text.replace("\r", "").split("\n")]
    kept = [ln for ln in lines if not _NOISE.match(ln.strip())]
    paras: list[list[str]] = []
    cur: list[str] = []
    for ln in kept:
        if ln.strip():
            cur.append(ln.strip())
        elif cur:
            paras.append(cur)
            cur = []
    if cur:
        paras.append(cur)
    return paras


_SKIP_HEADINGS = {"literature cited", "references", "additional references", "recommended reading"}
_TOC_LINE = re.compile(r"^(.*?)\s*(\d{1,2}\u2013\d{1,3})$")


def parse_toc(first_page_text: str) -> set[str]:
    """Heading vocabulary from the chapter's own contents list ("Oven-Drying Method 13-2").

    Entries end with a printed page label and may wrap over two lines; the list ends at the first blank line.
    """
    lines = first_page_text.replace("\r", "").split("\n")
    try:
        i = next(n for n, ln in enumerate(lines) if ln.strip() == "Contents")
    except StopIteration:
        return set()
    heads: set[str] = set()
    buf = ""
    started = False
    for ln in lines[i + 1 :]:
        ln = ln.strip()
        if not ln:
            if started:
                break
            continue
        m = _TOC_LINE.match(ln)
        if m:
            started = True
            heads.add((buf + " " + m.group(1)).strip())
            buf = ""
        else:
            buf = (buf + " " + ln).strip()
    return {h for h in heads if len(h) >= 4}


def split_heading(lines: list[str], known: set[str]) -> tuple[str | None, list[str]]:
    """If the paragraph opens with a known heading (1-3 lines), return (heading, remaining lines)."""
    for k in (3, 2, 1):
        if len(lines) >= k and " ".join(lines[:k]) in known:
            return " ".join(lines[:k]), lines[k:]
    return None, lines


def page_label(chapter: str, first_pdf_page: int, pdf_page: int) -> str:
    return f"{chapter}{DASH}{pdf_page - first_pdf_page + 1}"


def chunk_page(
    doc: dict, section: dict, pdf_page: int, text: str, heading: str, known: set[str] | None = None
) -> tuple[list[Chunk], str]:
    """Split one page into chunks <= MAX_CHUNK_CHARS. Returns chunks and the heading in force at page end."""
    label = page_label(section["chapter"], section["first_pdf_page"], pdf_page)
    chunks: list[Chunk] = []
    buf: list[str] = []
    buf_heading = heading

    def flush():
        nonlocal buf
        body = " ".join(buf).strip()
        if len(body) >= 40:
            idx = len(chunks)
            chunks.append(
                Chunk(
                    id=f"{doc['id']}:{label}:{idx}",
                    doc_id=doc["id"],
                    doc_title=doc["title"],
                    page_label=label,
                    pdf_page=pdf_page,
                    section=buf_heading or section["label"],
                    text=body,
                )
            )
        buf = []

    for lines in clean_page(text):
        if heading.lower() == "contents":  # table of contents paragraph: not useful evidence
            heading, buf_heading = "", ""
            continue
        found, lines = split_heading(lines, known or set())
        if found:
            flush()
            heading = buf_heading = found
        if heading.lower() in _SKIP_HEADINGS:  # reference lists add noise, not evidence
            continue
        par = " ".join(lines)
        if not par:
            continue
        m = _RUN_IN.match(par)
        if m:
            flush()
            heading = buf_heading = m.group(1).strip()
        # split overlong paragraphs on sentence boundaries
        pieces = [par]
        if len(par) > MAX_CHUNK_CHARS:
            pieces = re.split(r"(?<=[.!?])\s+(?=[A-Z(])", par)
        for piece in pieces:
            if sum(len(b) for b in buf) + len(piece) > MAX_CHUNK_CHARS and buf:
                flush()
                buf_heading = heading
            buf.append(piece)
    flush()
    return chunks, heading


def ingest(settings: Settings) -> IngestReport:
    """Extract, chunk and write the index files. Raises IngestError rather than half-succeeding."""
    corpus = load_corpus(settings.corpus_path)
    report = IngestReport()
    all_chunks: list[Chunk] = []
    pages_meta: list[dict] = []

    for doc in corpus["documents"]:
        report.documents += 1
        pdf = resolve_file(doc)
        if pdf.suffix.lower() != ".pdf":
            report.errors.append(f"{doc['id']}: unsupported file type '{pdf.suffix}' (only .pdf is supported)")
            continue
        if not pdf.exists():
            report.errors.append(
                f"{doc['id']}: source file missing at {doc['file']} (see docs/SOURCES.md for the download command)"
            )
            continue
        if pdf.stat().st_size == 0 or pdf.stat().st_size > MAX_PDF_BYTES:
            report.errors.append(f"{doc['id']}: file is empty or larger than {MAX_PDF_BYTES >> 20} MB")
            continue
        digest = sha256_file(pdf)
        report.source_sha256[doc["id"]] = digest
        if digest != doc["sha256"]:
            report.errors.append(
                f"{doc['id']}: checksum {digest[:12]}... does not match manifest {doc['sha256'][:12]}..."
            )
            continue
        for section in doc["sections"]:
            first, last = section["first_pdf_page"], section["last_pdf_page"]
            report.pages_expected += last - first + 1
            try:
                texts = extract_page_texts(pdf, first, last)
            except IngestError as exc:
                report.errors.append(f"{doc['id']} {section['label']}: {exc}")
                continue
            heading = ""
            known = parse_toc(texts[0])
            if len(known) < 3:
                report.warnings.append(
                    f"{doc['id']} {section['label']}: contents list not recognised; sections fall back to chapter name"
                )
            for offset, text in enumerate(texts):
                pdf_page = first + offset
                if len(text.strip()) < MIN_PAGE_CHARS:
                    report.warnings.append(
                        f"{doc['id']} pdf page {pdf_page}: very little text ({len(text.strip())} chars)"
                    )
                label = page_label(section["chapter"], first, pdf_page)
                if label not in text:  # the printed page number must match the label we will cite
                    report.errors.append(
                        f"{doc['id']} pdf page {pdf_page}: expected printed page label {label} not found on the page"
                    )
                    continue
                page_chunks, heading = chunk_page(doc, section, pdf_page, text, heading, known)
                if not page_chunks:
                    report.warnings.append(
                        f"{doc['id']} pdf page {pdf_page} ({label}): no chunks (reference list or blank page skipped on purpose)"
                    )
                report.pages_extracted += 1
                pages_meta.append(
                    {
                        "doc_id": doc["id"],
                        "pdf_page": pdf_page,
                        "label": page_label(section["chapter"], first, pdf_page),
                        "chunks": len(page_chunks),
                    }
                )
                all_chunks.extend(page_chunks)

    # de-duplicate identical text on the same page (repeatable, no uncontrolled duplicates)
    seen, unique = set(), []
    for c in all_chunks:
        key = (c.doc_id, c.page_label, c.text)
        if key in seen:
            report.warnings.append(f"duplicate chunk dropped on {c.page_label}")
            continue
        seen.add(key)
        unique.append(c)
    report.chunks = len(unique)

    if report.errors or not unique:
        if not unique and not report.errors:
            report.errors.append("no chunks produced")
        raise IngestError("; ".join(report.errors))

    write_index_files(settings, corpus, unique, report, pages_meta)
    return report


def corpus_fingerprint(settings: Settings) -> str:
    corpus = load_corpus(settings.corpus_path)
    payload = json.dumps(corpus, sort_keys=True) + CHUNKER_VERSION
    return hashlib.sha256(payload.encode()).hexdigest()


def write_index_files(
    settings: Settings, corpus: dict, chunks: list[Chunk], report: IngestReport, pages_meta: list[dict]
) -> None:
    out = settings.index_dir
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / "chunks.jsonl.tmp"
    tmp.write_text("\n".join(json.dumps(asdict(c), ensure_ascii=False) for c in chunks) + "\n")
    tmp.replace(out / "chunks.jsonl")
    meta = {
        "fingerprint": corpus_fingerprint(settings),
        "chunker_version": CHUNKER_VERSION,
        "collection_name": corpus["collection_name"],
        "report": asdict(report),
        "pages": pages_meta,
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2))


def index_is_current(settings: Settings) -> bool:
    meta_path = settings.index_dir / "meta.json"
    if not (meta_path.exists() and (settings.index_dir / "chunks.jsonl").exists()):
        return False
    try:
        return json.loads(meta_path.read_text()).get("fingerprint") == corpus_fingerprint(settings)
    except OSError, ValueError, IngestError:
        return False


def load_chunks(settings: Settings) -> list[Chunk]:
    path = settings.index_dir / "chunks.jsonl"
    if not path.exists():
        raise IngestError("index not built: run `uv run python -m kb.cli ingest`")
    return [Chunk(**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - thin CLI
    load_env()
    s = Settings.from_env()
    configure_logging(s.log_level)
    try:
        r = ingest(s)
    except IngestError as exc:
        print(f"INGEST FAILED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(asdict(r), indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
