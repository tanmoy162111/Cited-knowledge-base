import dataclasses
import json

import pytest

from conftest import PAGES, make_pdf, write_corpus
from kb.config import ROOT, Settings
from kb.ingest import IngestError, corpus_fingerprint, index_is_current, ingest, load_chunks, load_corpus, parse_toc

DASH = "–"


def test_extraction_keeps_page_labels_and_pdf_pages(chunks):
    labels = {c.page_label for c in chunks}
    assert labels == {f"9{DASH}1", f"9{DASH}2", f"9{DASH}3"}
    assert {c.pdf_page for c in chunks} == {1, 2, 3}
    drying = next(c for c in chunks if "40 to 45 degrees" in c.text)
    assert drying.page_label == f"9{DASH}2" and drying.pdf_page == 2 and drying.doc_id == "fixture"
    assert drying.section == "Widget Drying"  # heading comes from the contents list


def test_running_footer_is_not_part_of_chunk_text(chunks):
    assert not any(c.text.endswith(f"9{DASH}2") for c in chunks)


def test_toc_parser():
    heads = parse_toc(
        "Contents\n\nFiber Saturation and Maximum\nContent 4"
        + DASH
        + "2\nWater Vapor Sorption 4"
        + DASH
        + "3\n\nBody text"
    )
    assert heads == {"Fiber Saturation and Maximum Content", "Water Vapor Sorption"}


def test_ingest_is_repeatable_without_duplicates(settings):
    r1 = ingest(settings)
    ids1 = [c.id for c in load_chunks(settings)]
    r2 = ingest(settings)
    ids2 = [c.id for c in load_chunks(settings)]
    assert ids1 == ids2 and len(ids1) == len(set(ids1)) == r2.chunks == r1.chunks
    assert r2.ok


def test_every_page_is_accounted_for(settings):
    r = ingest(settings)
    assert r.pages_expected == r.pages_extracted == 3
    meta = json.loads((settings.index_dir / "meta.json").read_text())
    assert len(meta["pages"]) == 3


def test_index_staleness_detects_manifest_change(settings, tmp_path):
    ingest(settings)
    assert index_is_current(settings)
    corpus = json.loads(settings.corpus_path.read_text())
    corpus["documents"][0]["title"] = "Changed title"
    settings.corpus_path.write_text(json.dumps(corpus))
    assert not index_is_current(settings)


def test_changed_source_file_is_rejected_not_silently_indexed(settings, tmp_path):
    make_pdf(tmp_path / "fixture.pdf", PAGES[:2] + ["Widget Fasteners\nDifferent text.\n\n9" + DASH + "3"])
    with pytest.raises(IngestError, match="checksum"):
        ingest(settings)


def test_missing_file_is_reported(settings, tmp_path):
    (tmp_path / "fixture.pdf").unlink()
    with pytest.raises(IngestError, match="missing"):
        ingest(settings)


def test_unsupported_format_is_reported(tmp_path, settings):
    corpus = write_corpus(tmp_path, filename="notes.txt")
    s = dataclasses.replace(settings, corpus_path=corpus)
    with pytest.raises(IngestError, match="unsupported"):
        ingest(s)


def test_malformed_pdf_fails_loudly(tmp_path, settings):
    corpus = write_corpus(tmp_path)
    bad = tmp_path / "fixture.pdf"
    bad.write_bytes(b"%PDF-1.4 garbage that is not a pdf")
    data = json.loads(corpus.read_text())
    import hashlib

    data["documents"][0]["sha256"] = hashlib.sha256(bad.read_bytes()).hexdigest()
    corpus.write_text(json.dumps(data))
    with pytest.raises(IngestError):
        ingest(settings)


def test_wrong_page_label_is_an_error(tmp_path, settings):
    corpus = json.loads(settings.corpus_path.read_text())
    corpus["documents"][0]["sections"][0]["chapter"] = "7"  # printed labels say 9-x
    settings.corpus_path.write_text(json.dumps(corpus))
    with pytest.raises(IngestError, match="printed page label"):
        ingest(settings)


def test_empty_pages_are_warned_not_hidden(tmp_path, settings):
    pages = PAGES[:2] + ["\n\n9" + DASH + "3"]
    corpus = write_corpus(tmp_path, pages=pages)
    r = ingest(dataclasses.replace(settings, corpus_path=corpus))
    assert any("no chunks" in w or "little text" in w for w in r.warnings)


# ---------------------------------------------------------------- manifest validation (FND-05)


def _edit_manifest(settings, edit):
    data = json.loads(settings.corpus_path.read_text())
    edit(data)
    settings.corpus_path.write_text(json.dumps(data))
    return settings.corpus_path


def test_load_corpus_returns_raw_dict(settings):
    assert load_corpus(settings.corpus_path) == json.loads(settings.corpus_path.read_text())


def test_manifest_missing_top_level_field(settings):
    path = _edit_manifest(settings, lambda d: d.pop("collection_name"))
    with pytest.raises(IngestError, match="collection_name"):
        load_corpus(path)


def test_manifest_missing_document_title_names_the_path(settings):
    path = _edit_manifest(settings, lambda d: d["documents"][0].pop("title"))
    with pytest.raises(IngestError, match=r"documents\.0\.title.*missing"):
        load_corpus(path)


def test_manifest_missing_section_page(settings):
    path = _edit_manifest(settings, lambda d: d["documents"][0]["sections"][0].pop("first_pdf_page"))
    with pytest.raises(IngestError, match="first_pdf_page"):
        load_corpus(path)


@pytest.mark.parametrize("field", ["source_url", "download_url"])
@pytest.mark.parametrize("url", ["ftp://example.invalid/x", "javascript:alert(1)", "file:///etc/passwd", "https://"])
def test_manifest_rejects_non_http_urls(settings, field, url):
    path = _edit_manifest(settings, lambda d: d["documents"][0].__setitem__(field, url))
    with pytest.raises(IngestError, match=rf"{field}.*http"):
        load_corpus(path)


def test_manifest_rejects_string_page_numbers(settings):
    path = _edit_manifest(settings, lambda d: d["documents"][0]["sections"][0].__setitem__("first_pdf_page", "1"))
    with pytest.raises(IngestError):
        load_corpus(path)


def test_manifest_rejects_reversed_page_range(settings):
    def edit(d):
        d["documents"][0]["sections"][0].update(first_pdf_page=3, last_pdf_page=1)

    with pytest.raises(IngestError):
        load_corpus(_edit_manifest(settings, edit))


@pytest.mark.parametrize("bad", ["abc", "A" * 64, "a" * 63])
def test_manifest_rejects_bad_sha256(settings, bad):
    path = _edit_manifest(settings, lambda d: d["documents"][0].__setitem__("sha256", bad))
    with pytest.raises(IngestError, match="sha256"):
        load_corpus(path)


def test_manifest_rejects_empty_documents(settings):
    path = _edit_manifest(settings, lambda d: d.__setitem__("documents", []))
    with pytest.raises(IngestError):
        load_corpus(path)


def test_manifest_allows_extra_document_fields(settings):
    path = _edit_manifest(settings, lambda d: d["documents"][0].__setitem__("short_title", "Widgets"))
    assert load_corpus(path)["documents"][0]["short_title"] == "Widgets"


def test_manifest_invalid_json(settings):
    settings.corpus_path.write_text("{not json")
    with pytest.raises(IngestError, match="not valid JSON"):
        load_corpus(settings.corpus_path)


def test_ingest_with_invalid_manifest_writes_no_index(settings):
    _edit_manifest(settings, lambda d: d["documents"][0].pop("title"))
    with pytest.raises(IngestError):
        ingest(settings)
    assert not settings.index_dir.exists()


# Pinned in Phase 1 (FND-05); update only together with a rebuilt and committed data/index.
REAL_CORPUS_FINGERPRINT = "ace8aed105be51c28e3e20e4ad4d781de3e6f411c6f289caed96d3949ca151bd"


def test_real_manifest_validates_and_fingerprint_is_unchanged():
    real = dataclasses.replace(
        Settings.from_env(), corpus_path=ROOT / "data" / "corpus.json", index_dir=ROOT / "data" / "index"
    )
    raw = json.loads((ROOT / "data" / "corpus.json").read_text())
    assert load_corpus(real.corpus_path) == raw
    assert corpus_fingerprint(real) == REAL_CORPUS_FINGERPRINT, (
        "fingerprint changed: load_corpus altered the hashed manifest, or the manifest/CHUNKER_VERSION changed"
    )
