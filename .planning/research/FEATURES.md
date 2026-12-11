# Feature Research

**Domain:** Finishing a cited-answer RAG portfolio project (eval report, case study, public demo, codebase explainer)
**Researched:** 2026-12-11
**Confidence:** MEDIUM-HIGH. Eval metric design and demo controls are backed by current literature and official Anthropic docs. Case-study and portfolio advice comes mostly from practitioner blogs (LOW-MEDIUM individually, but they agree with each other). Graphify capabilities were checked against its README.

This milestone has four deliverables, (a) to (d). Each has its own table stakes, differentiators and anti-features below. The "users" differ by deliverable:
- (a) Engineers who check the numbers.
- (b) Hiring managers who skim, then engineers who dig in.
- (c) Anonymous visitors who arrive from a CV link.
- (d) The author, who has to explain the system in an interview.

---

## (a) RAG Evaluation Report (baseline, then fix, then re-run, 40 questions, qwen2.5:3b)

### What already exists (from `src/kb/evalrun.py`)

The outcome classes are `correct`, `wrong_answer`, `wrong_citation`, `false_refusal`, `justified_refusal`, `unsupported_answer` and `technical_failure`. Mean, median, p95 and max latency are reported. There is a per-question Markdown table, a JSON dump and a `latest.md` file. Known bugs:
- Latency mixes in zero-latency gate refusals.
- p95 is computed with a wrong index.
- A provider that returns non-JSON crashes the whole run.

### Table Stakes (a reviewing engineer distrusts the report without these)

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Run provenance block** | Without it the numbers can't be reproduced or attributed | LOW | Include: git SHA (plus a dirty flag), dataset SHA-256, index fingerprint plus `CHUNKER_VERSION`, model name **and Ollama model digest** (`ollama show`/`/api/tags`), Ollama version, generation params (temperature, seed, num_ctx, max tokens), retrieval config (top_k, `MIN_BM25_NORM`, `MIN_SEMANTIC`, coverage threshold, fuzzy-quote threshold), Python/uv lock hash, CPU/RAM/OS, wall-clock date (UTC), total runtime. |
| **One-line reproduction command** | The project's core value is "reproducible measurement" | LOW | Exact command plus prerequisites (PDF download plus checksum, `ollama pull qwen2.5:3b`). Include the expected runtime (~40+ min CPU). |
| **Headline pass/fail against the declared thresholds** | The thresholds were set before the run, so state them and say whether they were met | LOW | 0 fabricated/unsupported citations; at least 8/10 unanswerable questions refused; at most 35% false refusals on answerable questions. Show **n/N plus %** each time, never % alone. |
| **Outcome confusion matrix** | Standard way to show both failure modes at once | LOW | Rows: answerable (30) / unanswerable (10). Columns: answered-correct, answered-wrong-answer, answered-wrong-citation, refused, technical failure. Every cell sums back to 40. |
| **Refusal correctness and false-refusal rate as separate numbers** | The literature treats over-refusal and under-refusal as distinct failure modes (RefusalBench, AbstentionBench, DeclineCraft) | LOW | Correct abstention rate is computed on the unanswerable questions only. Answer/attempt rate (equivalently, false-refusal rate) is computed on the answerable questions only. Don't fold them into one "accuracy". |
| **Fabrication / unsupported-claim count** | This is the system's central safety claim, and the zero-tolerance threshold applies to it | LOW | Define it exactly: an answered response whose answer is wrong, or whose citation doesn't support it, counts as an unsupported incident (`unsupported_incidents_total` already exists). Report it even when it is 0. |
| **Citation metrics, stated honestly** | Reviewers will ask "precision of what?" | MEDIUM | Report two things. (1) *Citation validity*: the quote is verbatim in the retrieved source and the numbers are in the cited text. This is ~100% by construction for answered items, so say so and don't sell it as an achievement. (2) *Citation correctness*: the cited page matches the gold `support` page from the answer key. This is the independent check. Note that this is page-match, not ALCE-style NLI entailment precision/recall. |
| **Answer-correctness method disclosed** | Graders vary a lot (exact match, regex, LLM judge) | LOW | State that grading is a deterministic regex over `required_facts` and that no LLM judge is used. Give the main limitation: regex can miss paraphrases, so a "wrong_answer" may sometimes be a grader miss. Spot-check and say so. |
| **Refusal-reason breakdown (which layer refused)** | A false refusal is only useful if you know where it came from | LOW | Count by `reason`: `no_evidence` (gate), `unknown_identifier`, `model_declined`, `quote_not_in_source`, `unsupported_numbers`, `missing_citation`, `invalid_citation`. This drives the failure analysis. |
| **Technical failures separated and never counted as refusals** | Otherwise an Ollama crash makes the refusal rate look better | LOW | Already a design rule. The report must show a technical-failure count, and the run must survive non-JSON output (a bug fix, not a new feature). |
| **Correct latency stats** | Wrong latency numbers make the whole report look careless | LOW | Split into (1) requests that called the model and (2) requests refused before any model call (~0 s). Report median and p95 per group, with p95 by nearest-rank method stated. At n≈30, p95 is essentially the 2nd-largest value, so say that. Also give hardware and total wall time. |
| **Per-question table** | Lets a reader audit any single number | LOW | id, type, outcome, status/reason, gold page, cited page, latency, truncated answer. Link to the JSON for full text. Already mostly exists. |
| **Failure taxonomy with counts and one real example each** | "Failure analysis" is listed as an Active requirement, and it is what separates real engineering from a demo | MEDIUM | Group baseline failures by root cause, not by symptom. Examples: quote normalisation (dashes/ligatures/whitespace), identifier regex over-trigger, gate threshold too strict, model emits a paraphrase as the quote, grader regex miss. |
| **Baseline vs final side by side, with the change list between them** | The required story is "baseline, then fix, then re-run" | MEDIUM | Same table layout for both runs. Each fix links to a commit and names the regression test that guards against fabrication. Keep the baseline report file untouched and commit it. |
| **Small-sample caveat / confidence intervals** | With n=10, 8/10 has a 95% Wilson interval of about 49% to 94%. Engineers know this. | LOW | Report Wilson 95% CIs on the three headline rates (a few lines of stdlib math). Say plainly that 40 questions is a smoke-level benchmark, not a statistically strong one. |
| **Dataset provenance and overfitting disclosure** | The fixes are tuned on the same 40 questions, which is a validity threat | LOW | Say the questions were written from the source text before tuning, that fixes targeted *mechanisms* and not individual questions, and that there is no held-out set (or add a small one; see differentiators). |
| **Eval model vs demo model statement** | The numbers come from qwen2.5:3b and the demo runs Haiku. Mixing them up would be a false claim. | LOW | Put it in the report header, the README results section and the case study. |

### Differentiators (rare in portfolio RAG projects, and they match "every claim is measured")

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Deterministic, judge-free grading** | Most portfolio RAG evals use RAGAS or an LLM judge, which is opaque, costs money and drifts. Regex facts plus gold-page citation checks can be audited by anyone. | LOW (already built) | Present it as a deliberate choice and explain why in the case study. |
| **Adversarial fabrication regression suite** (tests, not eval questions) | Shows that loosening false-refusal handling did not open a fabrication hole | MEDIUM | Use FakeProvider cases: invented single-digit number, a quote that is 1 character off, a quote from a non-retrieved source, a second quote per source that is fabricated, a number that appears only in an uncited source. Required by the PROJECT honesty constraint. |
| **Refusal funnel / per-layer attribution** | Shows defence in depth: of N questions, X stopped at the gate, Y declined by the model, Z blocked by the verifier | LOW | Simple counts or a Sankey-style text table from the reason codes. Strong material for interviews. |
| **Layer ablation table** (verifier off / gate off on the same 40) | Quantifies what each safety layer buys, in fabrications prevented vs false refusals caused | MEDIUM-HIGH (each run is ~40 min CPU) | Do it only if time allows. It could be limited to unanswerables plus the failing answerables. Add an `--ablate` flag; never ship an ablated config. |
| **Run-to-run stability check** | Even at temperature 0, small models on CPU can be non-deterministic. Two final runs with matching outcomes is strong evidence. | LOW effort, HIGH wall time | Run the final eval twice, or report "k of 40 outcomes changed between runs". Set `seed` and `temperature: 0` in Ollama options. |
| **Small held-out set (e.g., 5 to 10 new questions written after fixes, not tuned on)** | Directly answers the overfitting objection | MEDIUM | Optional. Report it separately and never merge it into the headline 40. |
| **Haiku spot-check on a small subset, clearly labelled** | Connects the demo model to some measured evidence for a few cents | LOW | PROJECT puts Anthropic-based *headline* eval out of scope. A labelled 10-question smoke check is optional (P3). Needs `--yes`. Must not be shown as the headline. |
| **Cost per answered question** (for the Haiku spot-check or demo logs) | Hiring managers like seeing unit economics | LOW | `cost_usd()` already exists. Needs the pricing env vars set. |

### Anti-Features (for the eval report)

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| RAGAS / LLM-as-judge faithfulness scores | "Industry-standard RAG metrics" | Adds a judge model (cost or another local model) and judge variance. Literature notes surface-level agreement misses subtle hallucinations. Conflicts with free, reproducible grading. | Deterministic verifier plus gold-page citation checks; mention RAGAS in "future work" |
| One composite "accuracy" or "score" | Easy headline | Hides the tradeoff between refusing too much and too little; reviewers see through it | Three headline numbers with n/N |
| Special-casing failing questions (per-question synonyms, prompt hacks) | Raises the final numbers | Overfits the test set and makes the before/after claim dishonest | Mechanism-level fixes only; disclose every change |
| Dropping, rewriting or replacing hard questions after the baseline | Same as above | Invalidates the comparison | Freeze `eval/questions.json` at baseline (record its hash in both reports) |
| Loosening the quote threshold to cut false refusals without regression tests | Fastest route to the 35% target | Breaks the core promise | Honesty constraint: a regression test first, then tune |
| Eval dashboards / tracing platforms (Langfuse, Phoenix, Braintrust) | Looks professional | New infrastructure, accounts, little value at 40 questions | Markdown plus JSON committed to the repo |
| Comparing against GPT-4-class models or a public leaderboard | Context | Out of scope; invites the wrong comparison | Compare against your own baseline |

---

## (b) Layered Portfolio Case Study (`docs/CASE_STUDY.md` plus README results)

### Table Stakes

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **TL;DR block (5 lines or fewer) at the top** | Hiring managers skim for about 30 to 60 seconds | LOW | Problem, what was built, the 3 headline numbers (baseline to final), and links to the live demo, repo and eval report. |
| **Results table up top** | "Proof over claims" is the main screening signal in 2026 practitioner guidance | LOW | Same three metrics plus false refusals, before and after, with n/N. Generated from the eval JSON, not typed by hand. |
| **Honest status line** | The README already sets this tone ("Concept / Prototype") | LOW | Keep it. Say "deployed demo with caps", not "production". |
| **Screenshot or short GIF of a cited answer and a refusal** | Visual proof for people who won't click | LOW | Screenshots already exist. Add a refusal screenshot, since refusal is the differentiating behaviour. |
| **Architecture diagram plus a one-paragraph pipeline description** | Engineers expect it | LOW | Reuse `docs/ARCHITECTURE.md`. Keep the case-study version to one diagram. |
| **Explicit eval-model vs demo-model note** | Prevents an unintended false claim | LOW | Required by PROJECT. |
| **Limitations section** (fills `LIMITS_PLACEHOLDER`) | Signals judgement; leaving it out reads as overclaiming | LOW | Cover: single corpus (3 chapters), 40-question benchmark, regex grading, CPU 3B latency, single-process demo, English only, tables/figures in the PDF not parsed. |
| **"What I'd do next"** | Standard and expected | LOW | Short and concrete: reranker, NLI-based citation check, larger eval set, streaming. |
| **Your role and time spent** | Hiring managers want to know what *you* did | LOW | One line. Disclose AI-assisted development honestly; 2026 interview guidance treats "how you used AI and how you verified it" as a positive. |

### Differentiators

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Before/after narrative driven by the failure analysis** | Shows how you debug, which very few portfolio projects do. "Baseline refused 2 of 3 correct answers because the quote verifier..." is memorable. | MEDIUM | Depends on (a) being finished. Use 2 or 3 concrete failure stories with real model output excerpts. |
| **Design decisions with rejected alternatives** | Shows engineering judgement (why no vector DB at 384 chunks, why raw httpx and no SDK, why refuse rather than hedge, why BM25+LSA+RRF, why verify in code) | LOW | 4 to 6 short ADR-style entries. Each should have its tradeoff stated. |
| **One question traced end to end with real intermediate values** | Engineers can see the mechanism working | MEDIUM | Show retrieval scores, gate values, the prompt excerpt, the raw model JSON, the verifier checks and the final rendered answer. Doubles as study-guide material for (d). |
| **"Threats to validity" paragraph** | Uncommon, and reads like a senior engineer wrote it | LOW | Small n, tuned on the test set, regex grader, single model. |
| **Defence-in-depth framing with the refusal funnel** | Turns safety layers into a picture people remember | LOW | Uses the funnel from (a). |
| **Security and cost section** (prompt-injection handling, caps, no raw-question logging) | Hiring managers in 2026 care about AI safety and cost hygiene | LOW | `docs/SECURITY_AND_COST.md` exists. Summarise and link. |

### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| "Hallucination-free" / "100% accurate citations" claims | Sounds impressive | False or trivially true by construction; any engineer will push back | "0 unsupported answers on 40 questions; verifier blocks X" |
| Wall-of-text single-level document | Completeness | Loses the hiring-manager reader | Layered: TL;DR, then results, then depth sections with anchors |
| Buzzword stack listing ("LangChain, agents, vector DB...") | SEO / keywords | None of it is used here; it signals cargo-culting | Name what is actually used and why |
| Long demo video as the main artefact | Common practice | People skip it; it goes stale | GIF of 15 seconds or less, plus a live link |
| Hand-typed numbers | Convenience | They drift from the real results, which breaks the core value | Generate the README/case-study results block from `eval/results/*.json` (small script or a fill step) |

---

## (c) Hardened Public Live Demo (Anthropic Haiku)

### Table Stakes

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Provider-side spend ceiling** | The app-side cap can have bugs; the provider cap is the last line of defence | LOW | Put the demo key in a **dedicated Anthropic Console workspace with a monthly spend limit and alert thresholds**. The Default Workspace cannot have limits. Also set per-workspace rate limits (RPM / input TPM / output TPM). (HIGH, official docs) |
| **App-side daily cap counting model calls only, atomic, UTC-dated** | PROJECT requirement. Gate refusals cost nothing and shouldn't use up the budget. | MEDIUM | Count when the provider is actually called (or count tokens/$ through `cost_usd()`). Write the file atomically (tmp + replace) under a lock. Use UTC date rollover. |
| **Hard `max_tokens` and input-length caps** | Bounds the worst-case cost of each call | LOW | Input is already capped at 500 chars. Set an explicit low `max_tokens` (the answer JSON is small). |
| **Proxy-aware per-IP rate limiting** | Behind a host proxy, every request comes from the proxy IP | MEDIUM | Trust `X-Forwarded-For` / platform header (e.g. `Fly-Client-IP`) **only** when the request comes from the configured proxy. Otherwise anyone can spoof it. Uvicorn `--proxy-headers --forwarded-allow-ips`. |
| **Access control without killing click-through** | PROJECT says "access token or equivalent". Hiring managers won't fill in a sign-up form. | LOW-MEDIUM | Recommendation: a **shareable link with a token** (`/?k=...`). The UI stores it and sends it as a header. Tokens are listed in env, can be revoked, and can be issued one per application. Combine with low global caps. Open access with caps alone is acceptable as a fallback. |
| **"Demo mode" messaging** | Visitors need to know what this is and what it can answer | LOW | Banner: "Demo: answers only from 3 chapters of the USDA Wood Handbook; runs on Claude Haiku; eval numbers are from local qwen2.5:3b (link)". Add a scope line and a privacy line ("questions aren't stored; logs keep only a hash"). |
| **Example question chips, including at least one unanswerable** | Visitors don't know the corpus; an empty box leads to off-topic questions and refusals that look like bugs | LOW | 4 to 6 chips: 3 answerable, 1 unknown-identifier, 1 off-topic. Make the refusal look like the intended feature. |
| **Graceful budget-exhausted / rate-limited state** | Caps *will* be hit; a raw 429 looks broken | LOW | Friendly message with the reset time (UTC), plus links to the screenshots, eval report and "run it locally". |
| **Non-blocking `/api/ask`** | One slow Haiku call shouldn't freeze the demo for everyone else | LOW | `run_in_threadpool` / `def` endpoint. Already an Active requirement. |
| **Health check plus kill switch** | Lets you shut off spend immediately without redeploying | LOW | `DEMO_ENABLED=false` env var turns the provider off; `/api/health` for the host's checks. |
| **Secret handling** | Key leaks are the top demo risk | LOW | Host secrets store, never in the image. `redact()` already exists. |
| **Cold-start / wake-up messaging if the host sleeps** | Free tiers spin down; a 30-second blank page loses visitors | LOW | "Waking up..." state in the UI, or a host config that doesn't sleep. |

### Differentiators

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **"How this answer was verified" panel** | Makes the invisible safety layer visible: retrieved sources, quote match %, numbers checked | MEDIUM | Expose only booleans and scores, not raw model text. The strongest demo "wow" for engineers. |
| **Cached answers for the example chips** | Zero cost; the demo works instantly even when the budget is exhausted | LOW-MEDIUM | Precompute answers for the chips and label them "cached example". Live questions still go to the model. |
| **Visible remaining daily quota / cost transparency** | Signals cost awareness and sets expectations | LOW | "142 of 200 demo questions left today". Optionally "~$0.00X per answer". |
| **Basic usage metrics (counts by status/reason per day, no question text)** | Lets you say "N visitors asked M questions, X% refused" in interviews | LOW | Aggregated counters only. |

### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| User accounts / OAuth sign-up | "Proper" access control | Friction kills hiring-manager visits; adds PII handling | Token-in-link plus caps |
| "Upload your own PDF" | Impressive-looking | Abuse vector (cost, illegal content), breaks the checksum/manifest design, out of scope | Fixed corpus, stated clearly |
| Chat history / multi-turn | Feels like ChatGPT | Follow-ups make grounding harder to verify; scope creep | Single-question Q&A |
| Model picker / bring-your-own-key | Flexibility | Cost and security surface; confuses the eval story | One model, stated |
| Streaming | Nicer UX | Verification needs the full answer before anything is shown, so streaming would show unverified text. Out of scope. | Spinner with stage text ("searching... checking citations...") |
| CAPTCHA on every request | Abuse control | Friction; token plus caps is enough at this scale | Turnstile only if abuse actually happens |
| Storing raw questions "for analytics" | Insight | Privacy promise in the UI; liability | Hash plus reason-code counters |
| Multi-replica scaling / Redis-backed limiter | "Production-grade" | Out of scope; single process behind caps is enough | Pin to 1 instance |

---

## (d) Codebase Knowledge Graph and Interview Study Guide

### Table Stakes

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Curated interactive map (about 30 to 50 nodes)** | PROJECT requirement; the author has to be able to *see* the system | MEDIUM | Node types: module, key function/class, data file. Edge types: calls, reads, writes, data-flow. Colour by layer (config / ingest / index / retrieve / llm / answer / api / eval). Clicking a node shows what it does, inputs and outputs, `file:line`, and a link to the matching study-guide section. A single self-contained static HTML file that opens offline. |
| **Highlighted flows on the map** | Interviewers ask you to "walk me through a request" | MEDIUM | Toggle overlays for the 3 flows: `/api/ask` request, ingestion, eval run. |
| **Study guide: end-to-end flows with file:line references** | The core interview skill is narrating the system | MEDIUM | Request flow (10 steps), ingest flow, startup, eval flow. Base it on the existing ARCHITECTURE.md, updated to the final code. |
| **Data artefacts table** | "Where does state live?" is a common question | LOW | `corpus.json`, `synonyms.json`, `chunks.jsonl`, `meta.json`, `usage.json`, `questions.json`, `eval/results/*`. For each: who writes it, who reads it, format, when it is regenerated. |
| **Key functions and their roles** | Supports explaining from memory | LOW | About 30 to 50 entries that match the map nodes one to one. |
| **Design decisions with alternatives and tradeoffs** | "Why not a vector DB / LangChain / LLM judge?" are near-certain questions | LOW | Shared with the case-study ADRs; write once, reuse in both. |
| **Interview Q&A bank** | Explicit PROJECT requirement | MEDIUM | 30 to 50 questions in tiers: (1) overview / 60-second pitch, (2) component deep-dives (BM25, LSA, RRF k=60, evidence gate thresholds, fuzzy quote match at 92%), (3) eval methodology and numbers, (4) "why not X", (5) scaling ("10k docs? 1M users?"), (6) security (prompt injection, caps), (7) debugging scenarios ("a correct answer was refused; how do you find out why?"), (8) "what would you change". Each answer is short and has a `file:line` pointer. |
| **Queryable graph (graphify) stored in `.planning/graphs/`** | PROJECT requirement | LOW-MEDIUM | Graphify outputs `graph.html`, `GRAPH_REPORT.md` and `graph.json` to `graphify-out/` by default (a `GRAPHIFY_OUT` setting exists). Query with `graphify query`, `path A B`, `explain`, `callers`, `callees`. Code extraction is local tree-sitter and needs no API key. **Docs/PDF semantic extraction needs an LLM key or local Ollama, so run it on code plus Markdown docs only, never the 104 MB PDF.** Confirm Python parsing coverage at install time (the README language list was not conclusive). |
| **Generated from the final commit, with the SHA stamped** | A stale graph is worse than none for interview prep | LOW | Build last (PROJECT decision). Record the SHA in every artefact. |
| **60-second and 5-minute pitch scripts** | The most common opening question is "tell me about a project" | LOW | Include the headline numbers to memorise. |

### Differentiators

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Map nodes generated from code (AST) plus a curation list** | Stays accurate without hand-maintenance | MEDIUM | Use the graphify `graph.json` or Python `ast` as the source, filtered by an allowlist of about 40 key symbols. The visual map is a curated *view* of the queryable graph, so both forms agree. |
| **Worked trace of one real question** | Concrete numbers make answers believable in interview | LOW (reuse from the case study) | Same trace as in (b). |
| **Self-quiz mode** (answers collapsed with `<details>`) | Active recall beats rereading | LOW | Plain Markdown `<details>`; no app needed. |
| **"What breaks if..." drills** | Interviewers love failure-mode questions | LOW | E.g. pdftotext missing, stale index, Ollama down, quote has a ligature, two workers share `usage.json`. |
| **Glossary of terms** | Quick reference for terms you'll be asked to define: BM25, TF-IDF, LSA/SVD, RRF, Wilson interval, nearest-rank p95, CSP | LOW | |
| **Whiteboard checklist** | Practise redrawing the architecture from memory | LOW | A list of boxes and arrows to reproduce. |

### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Every-function graph | "Complete" | Explicitly out of scope; too much noise to explain from | About 40 curated nodes; graphify holds the full detail for queries |
| Graph database / React app / build step | "Real" graph tooling | Heavy infrastructure for a study aid | A static HTML file with one vendored JS lib (or plain SVG) |
| Uncurated LLM-generated study guide | Fast | Confidently wrong `file:line` refs and invented behaviour, the very thing the project argues against | Draft with assistance, then verify every reference against the code (a script can check that the `file:line` anchors exist) |
| Hand-drawn diagram that is kept separate from code | Pretty | Drifts after the next refactor | Generated or anchored to the SHA |
| Treating the graph as a public portfolio centrepiece | Extra showcase | Its purpose is author prep; polishing it for the public costs time | Optionally link it from the case study as "explore the code" |

---

## Feature Dependencies

```
[Eval measurement-bug fixes (latency split, p95, non-JSON survival, provenance block)]
    └──required by──> [Baseline full run (committed, frozen)]
                           └──required by──> [Failure taxonomy]
                                                 └──required by──> [Verifier fixes + fabrication regression tests]
                                                                       └──required by──> [Final re-run (+ optional 2nd run for stability)]
                                                                                             └──required by──> [README results / LIMITS fill]
                                                                                             └──required by──> [Case study before/after narrative]

[Freeze eval/questions.json hash] ──required by──> [Honest baseline vs final comparison]

[Non-blocking /api/ask] ──required by──> [Public demo]
[Proxy-aware limiter + atomic UTC model-call cap + workspace spend limit + kill switch] ──required by──> [Public demo]
[Public demo URL] ──required by──> [Case study TL;DR links]
[CI badge] ──enhances──> [Case study / README]

[Final code (all fixes, hygiene, demo hardening merged)]
    └──required by──> [Graphify queryable graph]
                          └──enhances──> [Curated visual map (generated view)]
    └──required by──> [Study guide file:line refs]
[Final eval numbers + case-study ADRs] ──required by──> [Study guide Q&A and pitch scripts]

[End-to-end question trace] ──shared by──> [Case study] and [Study guide]
[Refusal funnel (reason counts)] ──shared by──> [Eval report], [Case study], [Study guide]

[Loosening quote matching] ──conflicts──> [0-fabrication guarantee] (unless regression tests land first)
[Streaming responses] ──conflicts──> [Verify-before-show contract]
[Open, unauthenticated demo] ──tension──> [Hiring-manager click-through] (resolved by token-in-link)
```

### Dependency Notes

- **Measurement fixes come before the baseline.** A baseline produced with the buggy p95 or latency code can't be compared cleanly with the final run. Fix the *measurement* bugs first and the *verifier* bugs after the baseline, so the baseline shows the real "before" behaviour.
- **Regression tests come before verifier tuning.** This is the PROJECT honesty constraint. Ordering it any other way puts the zero-fabrication claim at risk.
- **The case study needs final numbers and the demo URL.** Write its structure early if you like, but fill it last (before the knowledge graph).
- **The knowledge graph needs the final code.** Every `file:line` and node must match the commit being presented.
- **The ~40-min CPU eval runs drive the schedule.** Baseline, final and optional stability/ablation runs come to 2 to 4 hours of background runtime. Plan phases so the runs overlap with demo and CI work.

## MVP Definition (for this milestone)

### Must ship (P1)
- [ ] Eval: provenance block, reproduction command, confusion matrix, separate refusal and false-refusal rates with n/N, fabrication count, citation correctness vs gold page, refusal-reason breakdown, split latency with a correct p95, per-question table, failure taxonomy, baseline vs final with change list, Wilson CIs, small-n and overfitting caveats
- [ ] Fabrication regression tests before any verifier loosening
- [ ] Case study: TL;DR, generated results table, eval-vs-demo model note, limitations, design decisions, before/after narrative
- [ ] Demo: workspace spend limit, model-call-only atomic UTC cap, `max_tokens`, proxy-aware limiter, token-in-link access, demo banner, example chips including a refusal, graceful cap-hit state, non-blocking endpoint, kill switch
- [ ] Knowledge graph: curated map of about 40 nodes with flows, study guide (flows, data artefacts, functions, decisions, 30+ Q&A, pitch scripts), graphify graph in `.planning/graphs/`, SHA-stamped

### Should ship (P2)
- [ ] Refusal funnel visual/table, end-to-end question trace (shared between case study and guide)
- [ ] Verification-details panel in the UI
- [ ] Cached example answers
- [ ] Run-to-run stability check (second final run)
- [ ] Results block generated from JSON into the README and case study

### Nice to have (P3)
- [ ] Layer ablation runs
- [ ] Held-out mini question set
- [ ] Labelled Haiku spot-check on about 10 questions
- [ ] Remaining-quota display, aggregate usage counters
- [ ] Self-quiz `<details>`, whiteboard checklist, glossary

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Eval measurement fixes + provenance | HIGH | LOW | P1 |
| Baseline/final comparison + failure taxonomy | HIGH | MEDIUM | P1 |
| Fabrication regression tests | HIGH | MEDIUM | P1 |
| Wilson CIs + caveats | MEDIUM | LOW | P1 |
| Case study TL;DR + results + limitations | HIGH | LOW | P1 |
| Demo spend/rate/access hardening | HIGH | MEDIUM | P1 |
| Demo banner + example chips + cap-hit state | HIGH | LOW | P1 |
| Study guide + Q&A | HIGH (for author) | MEDIUM | P1 |
| Curated interactive map | MEDIUM | MEDIUM | P1 |
| Graphify queryable graph | MEDIUM | LOW | P1 |
| Verification-details panel | HIGH | MEDIUM | P2 |
| Cached example answers | MEDIUM | LOW | P2 |
| Stability re-run | MEDIUM | LOW (wall time high) | P2 |
| Ablation | MEDIUM | HIGH (wall time) | P3 |
| Held-out set | MEDIUM | MEDIUM | P3 |
| Haiku spot-check | LOW-MEDIUM | LOW | P3 |

## Comparable Practice Analysis

| Feature | Typical portfolio RAG project | Research/industry practice | Our Approach |
|---------|-------------------------------|----------------------------|--------------|
| Grading | RAGAS / LLM judge, or none | ALCE citation precision/recall via NLI; RAGAS faithfulness | Deterministic regex facts + gold-page citation + in-code verifier; NLI listed as future work |
| Abstention | Rarely measured | Separate correct-abstention rate and answer-attempt rate (DeclineCraft, RefusalBench, UAEval4RAG) | 10 unanswerable + 30 answerable, two separate rates with n/N |
| Statistics | Single %, no n | CIs, multiple runs | Wilson CIs + optional stability run |
| Demo protection | Exposed key, or no demo | Workspace spend limits, rate limits, auth | Workspace cap + app cap + token-in-link + kill switch |
| Write-up | README feature list | Problem, approach, metrics, deployment, what broke | Layered case study with before/after failure stories |

## Sources

- ALCE citation precision/recall definitions, via surveys: https://arxiv.org/pdf/2407.13193 , https://arxiv.org/pdf/2402.04315 (MEDIUM)
- Faithfulness metric limits (RAGAS/ARES surface agreement): https://arxiv.org/pdf/2409.10102 (MEDIUM)
- Abstention evaluation: UAEval4RAG https://aclanthology.org/2025.acl-long.415/ ; RefusalBench https://arxiv.org/html/2510.10390v1 ; AbstentionBench https://arxiv.org/abs/2506.09038v1 ; DeclineCraft https://arxiv.org/pdf/2610.28340 (MEDIUM; abstracts and search summaries, not full-paper reads)
- Anthropic workspace spend and rate limits: https://platform.claude.com/docs/en/manage-claude/workspaces , https://docs.claude.com/en/api/rate-limits (HIGH)
- Portfolio/hiring signals (evals plus live demo plus "what broke"): https://datatalks.club/wiki/rag-portfolio-projects , https://datatalks.club/wiki/ai-engineering-portfolio-projects , https://www.techinterview.org/post/3233475399/ai-portfolio-built-with-ai-2026-interviews/ , https://pub.towardsai.net/your-ai-portfolio-isnt-missing-projects-it-s-missing-proof-5d738b74995b (LOW-MEDIUM: practitioner blogs that agree with each other)
- Graphify outputs, query commands, local tree-sitter extraction, LLM need for docs: https://github.com/safishamsi/graphify , https://pypi.org/project/graphifyy/ (MEDIUM)
- Project context: `.planning/PROJECT.md`, `.planning/codebase/ARCHITECTURE.md`, `README.md`, `src/kb/evalrun.py`, `docs/eval-iteration0-partial.log`

---
*Feature research for: cited-answer RAG portfolio completion*
*Researched: 2026-12-11*
