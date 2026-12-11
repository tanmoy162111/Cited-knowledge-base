# Requirements: Sourcebook — Cited-Answer Knowledge Assistant

**Defined:** 2026-12-11
**Core Value:** Every published claim about the system is backed by a real, reproducible measurement — answers are grounded and verified, and the numbers in the write-up are real.

## v1 Requirements

Requirements for this milestone (prototype → finished portfolio piece). Each maps to one roadmap phase.

### Foundations (FND)

- [x] **FND-01**: Repo has a ruff lint + format config, and the codebase is reformatted in a single formatting-only commit
- [ ] **FND-02**: Every push and PR runs GitHub Actions CI (uv, poppler-utils, ruff check, ruff format --check, `pytest -rs`); a CI badge is shown in the README
- [ ] **FND-03**: The prebuilt index (`data/index/chunks.jsonl`, `meta.json`) is committed, and CI fails (not skips) when the committed index is stale relative to `corpus.json`/`CHUNKER_VERSION`
- [x] **FND-04**: `.env` is loaded explicitly at entry points only (no import-time env mutation), and `Settings.from_env()` has no side effects
- [x] **FND-05**: The corpus manifest is validated with a pydantic model in `load_corpus`; a missing field raises a clear `IngestError`, non-http(s) URLs are rejected, and the corpus fingerprint is unchanged (test)
- [x] **FND-06**: Dead parameters and state are removed or implemented (`ingest(force)`, `state["retriever"]`, unused `best`), and logging is configured with provider error details passed through `redact`
- [x] **FND-07**: An `AUTO_INGEST` setting controls whether the app may ingest at startup (off in production)

### Eval Harness (EVH)

- [ ] **EVH-01**: The eval reports latency as three separate series (end-to-end, model-reached only, retrieval), each with median, inclusive p95, max and n
- [ ] **EVH-02**: A single bad provider response (non-JSON, timeout) is recorded as a `technical_failure` row instead of crashing the run; providers convert invalid JSON into `ProviderError`
- [ ] **EVH-03**: Eval rows are written incrementally, and an interrupted run can be resumed (`--resume`) or restricted to specific questions (`--only`)
- [ ] **EVH-04**: Every run records provenance: git SHA and dirty flag, Ollama model digest and version, seed, num_ctx, TOP_K, retrieval thresholds, index fingerprint, CHUNKER_VERSION, dataset sha256 and hardware. The run uses a fixed seed and a warm-up call, and flags prompt truncation
- [ ] **EVH-05**: The eval grades citations with its own strict checker (exact substring after minimal frozen normalisation, independent of the verifier's `quote_in_text`), plus an eval-side number audit, and reports a `fabricated_citations` count that includes answered unanswerable questions; the definition of "fabricated" is written down in the repo
- [ ] **EVH-06**: The eval report shows pass/fail against the declared thresholds (0 fabricated; ≥ 8/10 unanswerable refused; ≤ 35% false refusals), counts as n/N with Wilson 95% intervals, a confusion matrix, a refusal breakdown by layer (evidence gate / identifier / model / verifier), citation validity vs citation correctness (gold page), and a per-question table
- [ ] **EVH-07**: The eval JSON (not the public API) captures `raw_model_text` and verifier debug info (rejected quotes and reasons) for failure analysis
- [ ] **EVH-08**: An adversarial fabrication test suite (near-miss quotes, edge rewrites, inserted negation, invented single digits, invented numbers) exists in tests and must keep failing-to-verify forever
- [ ] **EVH-09**: `evalrun.main` has an end-to-end test using the FakeProvider (results files, latest.md rule, Anthropic `--yes` guard)
- [ ] **EVH-10**: The 40-question dataset is frozen by hash before the baseline; the runner refuses to report a run whose dataset hash differs

### Evaluation Runs (EVR)

- [ ] **EVR-01**: A full 40-question baseline run on local qwen2.5:3b completes with 40/40 rows and 0 technical failures, and its results files are committed unmodified as the "before"
- [ ] **EVR-02**: A written failure taxonomy groups every baseline failure by root cause, with counts and a real example (rejected quote) per cause
- [ ] **EVR-03**: A final 40-question run uses the same model digest, index and dataset as the baseline, and its results are committed and tagged `eval-final`
- [ ] **EVR-04**: The final run meets the relaxed thresholds (0 fabricated or unsupported citations; ≥ 8/10 unanswerable refused; ≤ 35% false refusals on answerable), or, after at most one extra fix loop, the miss is published honestly
- [ ] **EVR-05**: A stability re-run of the final configuration reports how many of the 40 outcomes changed between two identical runs
- [ ] **EVR-06**: A script renders the README/case-study results tables from the committed eval JSON (no hand-typed numbers)

### Verifier (VER)

- [ ] **VER-01**: An answer containing an invented single-digit number (1–9) that is absent from the cited text is withheld (regression test first)
- [ ] **VER-02**: A citation keeps every verified quote for a source (`quotes: list`), and the API, UI highlighting and eval all handle multiple quotes per source
- [ ] **VER-03**: Quote matching false refusals are reduced by better normalisation (NFKC, ligatures, soft and line-break hyphens, Unicode dashes, °, ×, spaces), shared with the UI highlight, not by loosening match thresholds; every adversarial fixture still fails to verify
- [ ] **VER-04**: Every verifier, gate or regex change made after the baseline is logged by failure category (never by question ID), with the regression test that guards it

### API Hardening (API)

- [ ] **API-01**: A slow model call no longer blocks other requests: `/api/ask` runs answering in a threadpool with a concurrency limit (503 "busy" when full), and a test proves `/api/health` answers promptly during a slow request
- [ ] **API-02**: The Anthropic adapter works with Haiku 5.5: no temperature/top_p/top_k, low effort, max_tokens ~2000, `stop_reason` `max_tokens`/`refusal` handled, model ID and API version from env; covered by respx request-body tests and one live smoke call
- [ ] **API-03**: The daily spend cap counts only real model calls (via a `CappedProvider` wrapper); hitting it returns 429 with a friendly reset message
- [ ] **API-04**: The daily cap uses UTC days, writes atomically under a lock, and fails closed on a corrupt usage file
- [ ] **API-05**: Rate limiting keys on a trusted client-IP header when configured (e.g. `Fly-Client-IP`), falls back to the peer IP, ignores spoofed `X-Forwarded-For`, is thread-safe, and evicts empty keys
- [ ] **API-06**: A visitor opening an invite link (`/demo?invite=TOKEN`) gets an HttpOnly cookie and may ask free-form questions; tokens come from env, are compared in constant time, and are revocable
- [ ] **API-07**: A `DEMO_ENABLED` kill switch turns off model calls instantly, and the API key never appears in logs or responses (test)

### Live Demo (DEMO)

- [ ] **DEMO-01**: The app is publicly hosted (Fly.io unless phase research says otherwise) as a single machine from a Docker image that contains the prebuilt index but no PDF, no secrets and no poppler, with `AUTO_INGEST=0`
- [ ] **DEMO-02**: The daily usage file lives on a persistent volume, so the cap survives restarts and redeploys, and only one machine runs
- [ ] **DEMO-03**: The Anthropic key lives in a dedicated workspace with a monthly spend limit and alerts, stored only in the host's secret store
- [ ] **DEMO-04**: Visitors see a demo banner (scope, model, privacy) and example question chips, including one unanswerable question
- [ ] **DEMO-05**: The example chips return cached answers instantly at zero model cost, including for visitors without an invite and after the cap is hit
- [ ] **DEMO-06**: Each answer has a "how this was verified" panel (quote matched, numbers checked, retrieval scores) built from public booleans/scores only
- [ ] **DEMO-07**: Visitors can see how many questions remain today
- [ ] **DEMO-08**: A scheduled uptime check pings `/api/health`, and a post-deploy smoke test confirms a fresh deploy answers without the PDF

### Write-up (DOC)

- [ ] **DOC-01**: The README's `RESULTS_PLACEHOLDER` is replaced with the generated results table and `LIMITS_PLACEHOLDER` with documented limitations; there are no broken links
- [ ] **DOC-02**: `docs/CASE_STUDY.md` exists, layered: a ≤5-line TL;DR and before/after results table (n/N, CIs) up top for hiring managers; retrieval design, verification design, eval methodology, failure stories, fixes (including any that raised refusals), design decisions with rejected alternatives, and threats to validity (including that fixes were tuned on the same 40 questions) below for engineers
- [ ] **DOC-03**: The README and case study state clearly that eval numbers come from local qwen2.5:3b while the live demo runs Anthropic Haiku, and link to the live demo
- [ ] **DOC-04**: Every number in the README, case study and `SECURITY_AND_COST.md` links to a committed results file; no overclaims ("hallucination-free", "100% accurate"); unsupported statements are corrected
- [ ] **DOC-05**: The case study includes screenshots of a cited answer and a refusal from the final version

### Knowledge Graph (KG)

- [ ] **KG-01**: An interactive single-file HTML map (`docs/knowledge-graph/index.html`) shows ~30–50 curated nodes (modules, key functions, data files) with call edges from static analysis and data-flow edges, coloured by layer, with request/ingest/eval flow overlays; clicking a node shows its role and `file:line`
- [ ] **KG-02**: The map and its `graph.json` are generated by a script from the final tagged code and stamped with the git SHA; a test checks that every node's symbol still exists
- [ ] **KG-03**: `docs/knowledge-graph/STUDY_GUIDE.md` explains the end-to-end request, ingest and eval flows, every key function's role and connections, and a table of where each data file lives and which code reads and writes it (corpus.json, chunks.jsonl, meta.json, usage.json, eval dataset, results)
- [ ] **KG-04**: The study guide includes the design decisions with rejected alternatives and one real question traced end to end through every function with real intermediate values
- [ ] **KG-05**: The study guide includes a tiered interview Q&A bank (30–50 questions with answers) and 60-second and 5-minute pitch scripts
- [ ] **KG-06**: A queryable graphify graph of `src/` (code-only, no PDF) is stored in `.planning/graphs/` and recognised by GSD (`graphify status`)

## v2 Requirements

Deferred to a future release. Tracked but not in the current roadmap.

### Evaluation

- **EVX-01**: Hold-out set of 10–12 new questions, run once on the final config and reported separately
- **EVX-02**: Haiku spot-check on ~10 questions (clearly labelled, cost stated)
- **EVX-03**: Layer ablation runs showing each retrieval/verification layer's contribution

### Demo

- **DMX-01**: Cloudflare Turnstile bot check, if invite-only access proves insufficient
- **DMX-02**: Aggregate usage counters / analytics

### Knowledge Graph

- **KGX-01**: Self-quiz section and glossary in the study guide

## Out of Scope

| Feature | Reason |
|---------|--------|
| More documents / second corpus | This milestone finishes the piece; it does not grow it |
| Anthropic-based headline eval | Local qwen2.5:3b chosen for free reproducibility |
| RAGAS / LLM-as-judge metrics | Noisier and slower than the deterministic system being graded |
| Single composite "accuracy" score | Hides the refusal/false-refusal trade-off |
| Editing questions or per-question fixes after baseline | Invalidates the before/after comparison |
| Streaming responses | Would show unverified text before verification |
| User accounts / OAuth / PDF upload / chat history / model picker | Not needed for a portfolio demo; adds attack surface |
| Storing raw visitor questions | Privacy; not needed |
| Multi-worker / multi-replica / Redis | Single-process demo behind caps is sufficient |
| Every-function graph or LLM-inferred graph edges | Too dense to explain; risk of invented edges |
| Vector database | Unnecessary at 384 chunks |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| FND-01 | Phase 1 | Complete |
| FND-02 | Phase 1 | Pending |
| FND-03 | Phase 1 | Pending |
| FND-04 | Phase 1 | Complete |
| FND-05 | Phase 1 | Complete |
| FND-06 | Phase 1 | Complete |
| FND-07 | Phase 1 | Complete |
| EVH-01 | Phase 2 | Pending |
| EVH-02 | Phase 2 | Pending |
| EVH-03 | Phase 2 | Pending |
| EVH-04 | Phase 2 | Pending |
| EVH-05 | Phase 2 | Pending |
| EVH-06 | Phase 2 | Pending |
| EVH-07 | Phase 2 | Pending |
| EVH-08 | Phase 2 | Pending |
| EVH-09 | Phase 2 | Pending |
| EVH-10 | Phase 2 | Pending |
| EVR-01 | Phase 3 | Pending |
| EVR-02 | Phase 3 | Pending |
| VER-01 | Phase 4 | Pending |
| VER-02 | Phase 4 | Pending |
| VER-03 | Phase 4 | Pending |
| VER-04 | Phase 4 | Pending |
| EVR-03 | Phase 4 | Pending |
| EVR-04 | Phase 4 | Pending |
| EVR-05 | Phase 4 | Pending |
| EVR-06 | Phase 4 | Pending |
| API-01 | Phase 5 | Pending |
| API-02 | Phase 5 | Pending |
| API-03 | Phase 5 | Pending |
| API-04 | Phase 5 | Pending |
| API-05 | Phase 5 | Pending |
| API-06 | Phase 5 | Pending |
| API-07 | Phase 5 | Pending |
| DEMO-01 | Phase 6 | Pending |
| DEMO-02 | Phase 6 | Pending |
| DEMO-03 | Phase 6 | Pending |
| DEMO-04 | Phase 6 | Pending |
| DEMO-05 | Phase 6 | Pending |
| DEMO-06 | Phase 6 | Pending |
| DEMO-07 | Phase 6 | Pending |
| DEMO-08 | Phase 6 | Pending |
| DOC-01 | Phase 7 | Pending |
| DOC-02 | Phase 7 | Pending |
| DOC-03 | Phase 7 | Pending |
| DOC-04 | Phase 7 | Pending |
| DOC-05 | Phase 7 | Pending |
| KG-01 | Phase 8 | Pending |
| KG-02 | Phase 8 | Pending |
| KG-03 | Phase 8 | Pending |
| KG-04 | Phase 8 | Pending |
| KG-05 | Phase 8 | Pending |
| KG-06 | Phase 8 | Pending |

**Coverage:**
- v1 requirements: 53 total
- Mapped to phases: 53
- Unmapped: 0 ✓

---
*Requirements defined: 2026-12-11*
*Last updated: 2026-12-11 after roadmap creation (traceability filled)*
