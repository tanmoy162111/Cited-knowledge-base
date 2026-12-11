import copy

import pytest

from kb.answer import AnswerResult, Citation
from kb.config import Settings
from kb.evalrun import classify, facts_match, summarise
from kb.evalset import load_dataset, validate_dataset
from kb.ingest import index_is_current, load_chunks

SETTINGS = Settings.from_env()
needs_index = pytest.mark.skipif(
    not index_is_current(SETTINGS), reason="real index not built: run `python -m kb.cli ingest` (needs data/raw PDF)"
)


def test_dataset_shape():
    qs = load_dataset()
    assert len(qs) == 40
    assert sum(q["type"] == "answerable" for q in qs) == 30
    assert sum(q["type"] == "unanswerable" for q in qs) == 10
    assert len({q["id"] for q in qs}) == 40


@needs_index
def test_dataset_fully_valid_against_real_index():
    assert validate_dataset(load_dataset(), load_chunks(SETTINGS)) == []


@needs_index
def test_validator_catches_corruption():
    chunks, qs = load_chunks(SETTINGS), load_dataset()

    def problems(mutate):
        bad = copy.deepcopy(qs)
        mutate(bad)
        return validate_dataset(bad, chunks)

    assert problems(lambda b: b.pop())
    assert any(
        "not a valid document location" in p for p in problems(lambda b: b[0]["support"][0].update(page_label="99–99"))
    )
    assert any(
        "quote not found" in p
        for p in problems(lambda b: b[0]["support"][0].update(quote="invented words that are nowhere"))
    )
    assert any("refusal_reason" in p for p in problems(lambda b: b[-1].update(refusal_reason="")))
    assert any(
        "expected answer" in p or "own supporting quote" in p
        for p in problems(lambda b: b[0].update(question=b[0]["expected_answer"]))
    )
    assert any("missing supporting" in p for p in problems(lambda b: b[0].update(support=[])))


def test_every_unanswerable_has_documented_reason_and_category():
    for q in load_dataset():
        if q["type"] == "unanswerable":
            assert len(q["refusal_reason"]) >= 20 and q["category"]


def test_required_cases_are_covered():
    cats = {q["category"] for q in load_dataset() if q["type"] == "unanswerable"}
    assert {"absent_topic", "nonexistent_code", "guess_request", "weak_evidence"} <= cats


def _res(status, reason="", answer="", cites=(), ids=()):
    return AnswerResult(status, reason, answer=answer, citations=list(cites), retrieved_ids=list(ids))


def test_classification_never_counts_technical_failure_as_refusal():
    rec = {"id": "U", "type": "unanswerable", "question": "q"}
    assert classify(rec, _res("error", "provider_timeout"), {})["outcome"] == "technical_failure"
    assert classify(rec, _res("refused", "model_declined"), {})["outcome"] == "justified_refusal"
    assert classify(rec, _res("answered", "verified", "x"), {})["outcome"] == "unsupported_answer"


def test_classification_of_answerable_outcomes():
    rec = {
        "id": "A",
        "type": "answerable",
        "question": "q",
        "required_facts": [["twelve|12"]],
        "support": [{"doc_id": "d", "page_label": "1–1", "quote": "abc def ghi jkl"}],
    }
    text = {("d", "1–1"): "abc def ghi jkl mno"}

    def cite(p):
        return Citation(1, "S1", "d", "t", p, 1, "s", "abc def ghi jkl", "abc def ghi jkl mno", "")

    assert (
        classify(rec, _res("answered", "verified", "12 hours", [cite("1–1")], ["d:1–1:0"]), text)["outcome"]
        == "correct"
    )
    assert (
        classify(rec, _res("answered", "verified", "5 hours", [cite("1–1")], ["d:1–1:0"]), text)["outcome"]
        == "wrong_answer"
    )
    assert (
        classify(rec, _res("answered", "verified", "12 hours", [cite("1–2")], ["d:1–1:0"]), text)["outcome"]
        == "wrong_citation"
    )
    assert classify(rec, _res("refused", "model_declined"), text)["outcome"] == "false_refusal"
    assert classify(rec, _res("error", "model_output_invalid"), text)["outcome"] == "technical_failure"


def test_summary_denominators():
    rows = [
        {
            "id": "A",
            "type": "answerable",
            "status": "error",
            "outcome": "technical_failure",
            "latency_s": 1.0,
            "input_tokens": None,
            "output_tokens": None,
            "cost_usd": None,
            "citations": [],
        },
        {
            "id": "U",
            "type": "unanswerable",
            "status": "refused",
            "outcome": "justified_refusal",
            "latency_s": 2.0,
            "input_tokens": None,
            "output_tokens": None,
            "cost_usd": None,
            "citations": [],
        },
    ]
    s = summarise(rows)
    assert s["answerable_total"] == 1 and s["unanswerable_total"] == 1 and s["unanswerable_justified_refusal"] == 1
    assert s["answerable_technical_failure"] == 1 and s["cost_usd_total"] is None


def test_facts_match():
    assert facts_match("Between 12 and 48 hours", [["12"], ["48"]])
    assert not facts_match("12 hours", [["12"], ["48"]])


def test_eval_runner_refuses_test_double_by_default(monkeypatch, capsys):
    from kb import evalrun

    monkeypatch.setenv("LLM_PROVIDER", "fake")
    if not index_is_current(SETTINGS):
        pytest.skip("real index not built")
    assert evalrun.main([]) == 2
