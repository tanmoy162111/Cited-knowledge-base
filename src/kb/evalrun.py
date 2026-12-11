"""Run the 40-question evaluation through the real retrieval + answering pipeline and report honestly."""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from datetime import UTC, datetime

from .answer import Answerer, AnswerResult, quote_in_text
from .config import ROOT, Settings, configure_logging, load_env
from .evalset import load_dataset, validate_dataset
from .ingest import load_chunks, load_corpus
from .llm import make_provider
from .retrieve import load_retriever

RESULTS = ROOT / "eval" / "results"


def facts_match(answer: str, facts: list[list[str]]) -> bool:
    return all(any(re.search(p, answer, re.I) for p in alts) for alts in facts)


def classify(rec: dict, res: AnswerResult, chunk_text: dict[tuple[str, str], str]) -> dict:
    """Classify one result. Technical failures are never counted as refusals."""
    out = {
        "id": rec["id"],
        "type": rec["type"],
        "question": rec["question"],
        "status": res.status,
        "reason": res.reason,
        "answer": res.answer,
        "message": res.message,
        "latency_s": round(res.latency_s, 2),
        "input_tokens": res.input_tokens,
        "output_tokens": res.output_tokens,
        "cost_usd": res.cost_usd,
        "citations": [
            {"doc_id": c.doc_id, "page_label": c.page_label, "section": c.section, "quote": c.quote}
            for c in res.citations
        ],
        "retrieved": res.retrieved_ids,
    }
    if rec["type"] == "unanswerable":
        out["outcome"] = (
            "technical_failure"
            if res.status == "error"
            else "justified_refusal"
            if res.status == "refused"
            else "unsupported_answer"
        )
        return out
    support = {(s["doc_id"], s["page_label"]) for s in rec["support"]}
    retrieved_pages = {(i.split(":")[0], i.split(":")[1]) for i in res.retrieved_ids}
    out["retrieval_hit"] = bool(support & retrieved_pages)
    if res.status == "error":
        out["outcome"] = "technical_failure"
    elif res.status == "refused":
        out["outcome"] = "false_refusal"
    else:
        # independent re-check of every citation against the indexed page text
        out["citation_valid"] = all(
            quote_in_text(c.quote, chunk_text.get((c.doc_id, c.page_label), "")) for c in res.citations
        )
        out["citation_correct"] = any((c.doc_id, c.page_label) in support for c in res.citations)
        out["answer_correct"] = facts_match(res.answer, rec["required_facts"])
        out["outcome"] = (
            "correct"
            if out["answer_correct"] and out["citation_correct"] and out["citation_valid"]
            else "wrong_answer"
            if not out["answer_correct"]
            else "wrong_citation"
        )
    return out


def summarise(rows: list[dict]) -> dict:
    ans = [r for r in rows if r["type"] == "answerable"]
    una = [r for r in rows if r["type"] == "unanswerable"]

    def c(xs, f):
        return sum(1 for x in xs if f(x))

    lat = [r["latency_s"] for r in rows if r["status"] != "error" or r["latency_s"]]
    toks_in = [r["input_tokens"] for r in rows if r["input_tokens"] is not None]
    toks_out = [r["output_tokens"] for r in rows if r["output_tokens"] is not None]
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    answered = [r for r in ans if r["status"] == "answered"]
    return {
        "answerable_total": len(ans),
        "unanswerable_total": len(una),
        "answerable_correct": c(ans, lambda r: r["outcome"] == "correct"),
        "answerable_answered": len(answered),
        "answerable_wrong_answer": c(ans, lambda r: r["outcome"] == "wrong_answer"),
        "answerable_wrong_citation": c(ans, lambda r: r["outcome"] == "wrong_citation"),
        "answerable_false_refusal": c(ans, lambda r: r["outcome"] == "false_refusal"),
        "answerable_technical_failure": c(ans, lambda r: r["outcome"] == "technical_failure"),
        "citations_valid_among_answered": c(answered, lambda r: r.get("citation_valid")),
        "citations_correct_among_answered": c(answered, lambda r: r.get("citation_correct")),
        "answered_with_any_citation": c(answered, lambda r: bool(r["citations"])),
        "retrieval_hit_answerable": c(ans, lambda r: r.get("retrieval_hit")),
        "unanswerable_justified_refusal": c(una, lambda r: r["outcome"] == "justified_refusal"),
        "unanswerable_unsupported_answer": c(una, lambda r: r["outcome"] == "unsupported_answer"),
        "unanswerable_technical_failure": c(una, lambda r: r["outcome"] == "technical_failure"),
        "unsupported_incidents_total": c(una, lambda r: r["outcome"] == "unsupported_answer")
        + c(ans, lambda r: r["outcome"] == "wrong_answer"),
        "latency_mean_s": round(statistics.mean(lat), 2) if lat else None,
        "latency_median_s": round(statistics.median(lat), 2) if lat else None,
        "latency_p95_s": round(sorted(lat)[max(0, int(len(lat) * 0.95) - 1)], 2) if lat else None,
        "latency_max_s": round(max(lat), 2) if lat else None,
        "input_tokens_total": sum(toks_in) if toks_in else None,
        "output_tokens_total": sum(toks_out) if toks_out else None,
        "cost_usd_total": round(sum(costs), 6) if len(costs) == len(rows) and costs else None,
    }


def pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.1f}%)" if d else "n/a (0 in denominator)"


def render_markdown(meta: dict, s: dict, rows: list[dict]) -> str:
    L = [
        "# Evaluation report",
        "",
        f"- Run at (UTC): {meta['run_at']}",
        f"- Provider / model: **{meta['provider']} / {meta['model']}**",
        f"- Test double used: {meta['test_double']}",
        f"- Questions run: {meta['questions_run']} (dataset version {meta['dataset_version']})",
        f"- Retrieval: hybrid BM25 + LSA, top_k={meta['top_k']}",
        f"- Index chunks: {meta['index_chunks']}",
        "",
    ]
    if meta["questions_run"] != 40:
        L += [
            "> **Partial run:** fewer than 40 questions were run; these numbers do not satisfy the acceptance criteria.",
            "",
        ]
    A, U = s["answerable_total"], s["unanswerable_total"]
    L += [
        "## Results (raw counts; denominator in each row)",
        "",
        "| Metric | Result | Denominator |",
        "|---|---|---|",
        f"| Unanswerable correctly refused (justified refusal) | {pct(s['unanswerable_justified_refusal'], U)} | all unanswerable questions |",
        f"| Unanswerable answered anyway (unsupported answer) | {pct(s['unanswerable_unsupported_answer'], U)} | all unanswerable questions |",
        f"| Unanswerable ending in technical failure (not counted as refusal) | {pct(s['unanswerable_technical_failure'], U)} | all unanswerable questions |",
        f"| Answerable fully correct (key facts + correct page + valid quote) | {pct(s['answerable_correct'], A)} | all answerable questions |",
        f"| Answerable answered at all | {pct(s['answerable_answered'], A)} | all answerable questions |",
        f"| Answerable wrongly refused | {pct(s['answerable_false_refusal'], A)} | all answerable questions |",
        f"| Answerable with wrong/incomplete answer accepted | {pct(s['answerable_wrong_answer'], A)} | all answerable questions |",
        f"| Answerable right answer but citation not on a supporting page | {pct(s['answerable_wrong_citation'], A)} | all answerable questions |",
        f"| Answerable ending in technical failure | {pct(s['answerable_technical_failure'], A)} | all answerable questions |",
        f"| Citations valid (quote found in cited passage, independent re-check) | {pct(s['citations_valid_among_answered'], s['answerable_answered'])} | answerable questions that were answered |",
        f"| Citations correct (cited page is a supporting page in the key) | {pct(s['citations_correct_among_answered'], s['answerable_answered'])} | answerable questions that were answered |",
        f"| Answered with at least one citation | {pct(s['answered_with_any_citation'], s['answerable_answered'])} | answerable questions that were answered |",
        f"| Retrieval found a supporting page in the top-{meta['top_k']} | {pct(s['retrieval_hit_answerable'], A)} | all answerable questions |",
        f"| Unsupported-answer incidents (unanswerable answered + wrong answers accepted) | {s['unsupported_incidents_total']} | {A + U} questions |",
        "",
        "## Latency, tokens, cost",
        "",
        f"- Latency per question: mean {s['latency_mean_s']} s, median {s['latency_median_s']} s, p95 {s['latency_p95_s']} s, max {s['latency_max_s']} s",
        f"- Tokens: input {s['input_tokens_total']}, output {s['output_tokens_total']} (counts include only questions that reached the model)",
        f"- Cost: {('$' + str(s['cost_usd_total'])) if s['cost_usd_total'] is not None else 'not computed (provider reports no price, or local model)'}"
        + (" (local inference: no per-token charge)" if meta["provider"] == "ollama" else ""),
        "",
        "## Every question",
        "",
        "| ID | Type | Outcome | Status/reason | Pages cited | Answer (truncated) |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        pages = ", ".join(sorted({c["page_label"] for c in r["citations"]})) or "-"
        text = (r["answer"] or r["message"] or "").replace("|", "/").replace("\n", " ")[:110]
        L.append(f"| {r['id']} | {r['type']} | **{r['outcome']}** | {r['status']}/{r['reason']} | {pages} | {text} |")
    L += [
        "",
        "## Notes",
        "",
        "- 'Correct' for answerable questions is checked automatically by matching required facts (regular expressions in `eval/questions.json`) and the cited page against the answer key. This is stricter than 'citation valid' but can still miss a subtly wrong sentence; read the table above.",
        "- A technical failure (provider error, unreadable model output) is never counted as a refusal.",
    ]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the evaluation suite")
    ap.add_argument("--limit", type=int, help="run only the first N questions (partial run, for smoke tests)")
    ap.add_argument("--allow-test-double", action="store_true", help="permit LLM_PROVIDER=fake (results are labelled)")
    ap.add_argument("--yes", action="store_true", help="confirm a run against a paid hosted provider")
    ap.add_argument("--tag", default="", help="suffix for result file names")
    args = ap.parse_args(argv)
    load_env()
    s = Settings.from_env()
    configure_logging(s.log_level)
    chunks = load_chunks(s)
    questions = load_dataset()
    problems = validate_dataset(questions, chunks)
    if problems:
        print("Dataset invalid:\n" + "\n".join(problems), file=sys.stderr)
        return 1
    provider = make_provider(s)
    if provider.is_test_double and not args.allow_test_double:
        print("Refusing to evaluate a test double. Use a real provider, or pass --allow-test-double.", file=sys.stderr)
        return 2
    if provider.name == "anthropic" and not args.yes:
        print("This will make up to 40 paid API calls. Re-run with --yes to confirm.", file=sys.stderr)
        return 2
    corpus = load_corpus(s.corpus_path)
    docs = {d["id"]: d for d in corpus["documents"]}
    retriever = load_retriever(s, auto_ingest=s.auto_ingest)
    answerer = Answerer(retriever, provider, docs)
    chunk_text: dict[tuple[str, str], str] = {}
    for c in chunks:
        chunk_text[(c.doc_id, c.page_label)] = chunk_text.get((c.doc_id, c.page_label), "") + " " + c.text
    run = questions[: args.limit] if args.limit else questions
    rows = []
    for i, rec in enumerate(run, 1):
        res = answerer.answer(rec["question"])  # only the question text reaches the pipeline
        row = classify(rec, res, chunk_text)
        rows.append(row)
        print(
            f"[{i}/{len(run)}] {rec['id']} {row['outcome']} ({res.status}/{res.reason}) {res.latency_s:.1f}s",
            flush=True,
        )
    summary = summarise(rows)
    meta = {
        "run_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
        "provider": provider.name,
        "model": provider.model,
        "test_double": provider.is_test_double,
        "questions_run": len(run),
        "dataset_version": 1,
        "top_k": s.top_k,
        "index_chunks": len(chunks),
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + (f"-{args.tag}" if args.tag else "")
    (RESULTS / f"run-{stamp}.json").write_text(
        json.dumps({"meta": meta, "summary": summary, "rows": rows}, indent=1, ensure_ascii=False)
    )
    md = render_markdown(meta, summary, rows)
    (RESULTS / f"run-{stamp}.md").write_text(md)
    if len(run) == len(questions) and not provider.is_test_double:
        (RESULTS / "latest.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
