import dataclasses
import json
import shutil

from kb.config import ROOT, Settings
from kb.ingest import CHUNKER_VERSION, corpus_fingerprint, load_chunks

META_PATH = ROOT / "data" / "index" / "meta.json"
STALE_HINT = "committed index is stale: run `PYTHONPATH=src uv run python -m kb.cli ingest` and commit data/index"


def _real_settings() -> Settings:
    return dataclasses.replace(
        Settings.from_env(),
        corpus_path=ROOT / "data" / "corpus.json",
        index_dir=ROOT / "data" / "index",
    )


def _meta() -> dict:
    return json.loads(META_PATH.read_text())


def test_committed_index_files_exist():
    assert (ROOT / "data" / "index" / "chunks.jsonl").is_file()
    assert META_PATH.is_file()


def test_committed_index_matches_manifest():
    assert _meta()["fingerprint"] == corpus_fingerprint(_real_settings()), STALE_HINT


def test_committed_index_chunker_version():
    assert _meta()["chunker_version"] == CHUNKER_VERSION, STALE_HINT


def test_committed_chunks_match_meta():
    chunks = load_chunks(_real_settings())
    assert len(chunks) > 0
    assert len(chunks) == _meta()["report"]["chunks"], STALE_HINT


def test_gate_detects_manifest_edit(tmp_path):
    corpus = json.loads((ROOT / "data" / "corpus.json").read_text())
    corpus["documents"][0]["title"] += " (edited)"
    edited = tmp_path / "corpus.json"
    edited.write_text(json.dumps(corpus))
    shutil.copy(META_PATH, tmp_path / "meta.json")
    settings = dataclasses.replace(_real_settings(), corpus_path=edited)
    assert corpus_fingerprint(settings) != _meta()["fingerprint"]


def test_gate_detects_chunker_bump(monkeypatch):
    monkeypatch.setattr("kb.ingest.CHUNKER_VERSION", "999")
    assert corpus_fingerprint(_real_settings()) != _meta()["fingerprint"]
