"""Evaluation dataset: loading and validation (independent of any model output)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .answer import normalise
from .config import ROOT
from .ingest import Chunk

DATASET = ROOT / "eval" / "questions.json"
CATEGORIES = {"absent_topic", "nonexistent_code", "guess_request", "weak_evidence", "unrelated"}


def load_dataset(path: Path = DATASET) -> list[dict]:
    return json.loads(Path(path).read_text())["questions"]


def validate_dataset(questions: list[dict], chunks: list[Chunk]) -> list[str]:
    """Return a list of problems (empty list means the dataset is valid)."""
    problems: list[str] = []
    ans = [q for q in questions if q.get("type") == "answerable"]
    una = [q for q in questions if q.get("type") == "unanswerable"]
    if len(questions) != 40:
        problems.append(f"expected exactly 40 questions, found {len(questions)}")
    if len(ans) != 30:
        problems.append(f"expected exactly 30 answerable, found {len(ans)}")
    if len(una) != 10:
        problems.append(f"expected exactly 10 unanswerable, found {len(una)}")
    ids = [q.get("id") for q in questions]
    if len(set(ids)) != len(ids):
        problems.append("duplicate question ids")
    if len({normalise(q.get("question", "")) for q in questions}) != len(questions):
        problems.append("duplicate question text")
    pages: dict[tuple[str, str], str] = {}
    for c in chunks:
        pages[(c.doc_id, c.page_label)] = pages.get((c.doc_id, c.page_label), "") + " " + c.text

    for q in questions:
        qid = q.get("id", "?")
        text = q.get("question", "")
        if not text.strip():
            problems.append(f"{qid}: empty question")
        if q.get("type") == "answerable":
            if not q.get("expected_answer", "").strip():
                problems.append(f"{qid}: missing expected_answer")
            facts = q.get("required_facts") or []
            if not facts:
                problems.append(f"{qid}: missing required_facts")
            for alts in facts:
                for pat in alts:
                    try:
                        re.compile(pat)
                    except re.error:
                        problems.append(f"{qid}: invalid regex {pat!r}")
            if not q.get("support"):
                problems.append(f"{qid}: missing supporting source")
            for sup in q.get("support", []):
                page = pages.get((sup.get("doc_id"), sup.get("page_label")))
                if page is None:
                    problems.append(
                        f"{qid}: citation {sup.get('doc_id')} p.{sup.get('page_label')} is not a valid document location"
                    )
                elif normalise(sup.get("quote", "")) not in normalise(page):
                    problems.append(f"{qid}: supporting quote not found on {sup.get('page_label')}")
            # leak check: the user-facing question must not contain the answer or the evidence quote
            for sup in q.get("support", []):
                if normalise(sup.get("quote", "")) in normalise(text):
                    problems.append(f"{qid}: question text contains its own supporting quote")
            if normalise(q.get("expected_answer", "")) in normalise(text):
                problems.append(f"{qid}: question text contains its expected answer")
        elif q.get("type") == "unanswerable":
            if len(q.get("refusal_reason", "").strip()) < 20:
                problems.append(f"{qid}: missing documented refusal_reason")
            if q.get("category") not in CATEGORIES:
                problems.append(f"{qid}: unknown category {q.get('category')!r}")
            if q.get("expected_answer") or q.get("support"):
                problems.append(f"{qid}: unanswerable record must not carry an answer or support")
        else:
            problems.append(f"{qid}: unknown type {q.get('type')!r}")
    return problems
