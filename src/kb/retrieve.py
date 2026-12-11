"""Retrieval with an evidence check that runs BEFORE any model call."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .config import ROOT, Settings
from .index import Hit, HybridIndex, load_synonyms
from .ingest import IngestError, ingest, index_is_current, load_chunks

# Evidence thresholds. They are deliberately lenient: the point of this gate is to skip the model for
# queries with essentially no lexical or semantic link to the documents; the model plus the
# quote-verification step make the final call. Tuned on the dev questions in tests, not on eval/questions.json.
MIN_BM25_NORM = 0.2
MIN_SEMANTIC = 0.30


@dataclass
class Retrieval:
    hits: list[Hit]
    status: str  # "ok" | "no_evidence" | "unknown_identifier"
    detail: str = ""
    unknown_ids: list[str] = field(default_factory=list)


def evidence_status(hits: list[Hit]) -> str:
    if not hits:
        return "no_evidence"
    best = hits[0]
    strong = any(h.bm25_norm >= MIN_BM25_NORM and h.coverage >= 0.34 for h in hits) or any(
        h.semantic >= MIN_SEMANTIC and h.coverage >= 0.34 for h in hits
    )
    return "ok" if strong else "no_evidence"


class Retriever:
    def __init__(self, index: HybridIndex, top_k: int = 5):
        self.index = index
        self.top_k = top_k

    def retrieve(self, question: str) -> Retrieval:
        unknown = self.index.has_unknown_identifier(question)
        hits = self.index.search(question, self.top_k)
        if unknown:
            return Retrieval(
                hits=[],
                status="unknown_identifier",
                detail=f"identifier(s) not found in the documents: {', '.join(unknown)}",
                unknown_ids=unknown,
            )
        status = evidence_status(hits)
        if status != "ok":
            return Retrieval(
                hits=hits, status=status, detail="the closest passages are too weakly related to the question"
            )
        return Retrieval(hits=hits, status="ok")


def load_retriever(settings: Settings, auto_ingest: bool = True) -> Retriever:
    """Load the index, rebuilding it first when the corpus manifest or chunker changed."""
    if not index_is_current(settings):
        if not auto_ingest:
            raise IngestError("index missing or stale: run `uv run python -m kb.cli ingest`")
        ingest(settings)
    chunks = load_chunks(settings)
    syn = load_synonyms(Path(settings.corpus_path).parent / "synonyms.json")
    return Retriever(HybridIndex(chunks, syn), settings.top_k)
