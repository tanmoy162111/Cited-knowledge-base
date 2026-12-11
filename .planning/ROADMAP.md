# Roadmap: Sourcebook — Cited-Answer Knowledge Assistant

## Overview

This milestone turns a working cited-answer prototype into a finished portfolio piece. The order is set by measurement integrity: first clean the code and fix the measuring tool (Phases 1-2). Then measure the honest "before" (Phase 3), change the verifier only where the baseline evidence supports it, and measure the "after" with the same tool (Phase 4). A separate demo track hardens the API and ships a capped, invite-gated live demo on Anthropic Haiku (Phases 5-6). It can run in parallel with the CPU-bound eval runs. Last come the derived artefacts: the layered write-up built from committed numbers (Phase 7), then the codebase knowledge graph and study guide built from the tagged final code (Phase 8).

**Critical path:** 1 → 2 → 3 → 4 → 7 → 8. **Demo track:** 5 → 6, which can start once Phases 1-2 are done.

**Parallelism and eval-run discipline:** Phases 5 and 6 (API hardening, deployment and demo UX) can be worked while the roughly 40-minute CPU eval runs of Phases 3 and 4 are in progress. **No commits to the measured modules (`src/kb/answer.py`, `src/kb/retrieve.py`, `src/kb/index.py`) may happen while an eval run is in progress.** Record the git SHA at the start of each run (provenance, EVH-04), or develop demo-track work on a branch, so that demo commits do not blur the run's provenance.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [ ] **Phase 1: Foundations** - Lint/format, CI with badge, committed prebuilt index, and behaviour-neutral hygiene before anything is measured
- [ ] **Phase 2: Eval Harness Integrity** - Fix the ruler: correct latency, crash-proof runs, provenance, an independent strict citation grader, threshold reporting, and a frozen dataset
- [ ] **Phase 3: Baseline Run & Failure Analysis** - Full 40-question qwen2.5:3b baseline committed untouched, plus a root-cause failure taxonomy
- [ ] **Phase 4: Verifier Fixes & Final Re-run** - Evidence-driven verifier fixes guarded by regression tests, the final run tagged `eval-final`, a stability re-run, and generated results tables
- [ ] **Phase 5: API Hardening & Haiku Adapter** - Non-blocking `/api/ask`, Haiku 5.5 adapter, model-call-only spend cap, safe rate limiting, invite-link access and a kill switch
- [ ] **Phase 6: Live Demo Deployment & Demo UX** - A single Fly.io machine serving the prebuilt index, with a persistent cap, spend-limited key, banner, cached chips, verification panel and monitoring
- [ ] **Phase 7: Write-up** - README placeholders filled from real results, a layered case study, an explicit eval-model vs demo-model statement, and every number linked to evidence
- [ ] **Phase 8: Codebase Knowledge Graph & Study Guide** - Generated interactive map from tagged final code, a study guide with traced flows and an interview bank, and a queryable graphify graph

## Phase Details

### Phase 1: Foundations
**Goal**: The codebase is formatted, CI-guarded and free of dead code and import-time side effects, and it ships a committed prebuilt index, so that every later behaviour diff is readable and the baseline SHA describes clean code
**Depends on**: Nothing (first phase)
**Requirements**: FND-01, FND-02, FND-03, FND-04, FND-05, FND-06, FND-07
**Success Criteria** (what must be TRUE):
  1. Every push and PR runs a GitHub Actions workflow (ruff check, ruff format --check, `pytest -rs`) that passes on `main`, and the README shows a live CI badge; the formatting change sits in its own formatting-only commit
  2. `data/index/chunks.jsonl` and `meta.json` are in git, and editing `corpus.json` or bumping `CHUNKER_VERSION` without rebuilding makes CI fail (not skip)
  3. A malformed corpus manifest (a missing field or a non-http(s) URL) raises a clear `IngestError`, while the corpus fingerprint of the real manifest is unchanged (test)
  4. Importing `kb` or calling `Settings.from_env()` changes no environment state; `.env` is loaded only at entry points, and with `AUTO_INGEST=0` the app starts without ever attempting ingestion
  5. Dead parameters and state (`ingest(force)`, `state["retriever"]`, `best`) are gone or implemented, and provider errors appear in configured logs only after passing through `redact`
**Plans**: 4 plans
Plans:
- [x] 01-01-PLAN.md — ruff config, formatting-only commit, lint fixes, .git-blame-ignore-revs (wave 1)
- [x] 01-02-PLAN.md — explicit load_env/configure_logging at entry points, AUTO_INGEST, redacted provider logging, dead code removal (wave 2)
- [ ] 01-03-PLAN.md — pydantic corpus manifest validation with unchanged fingerprint (wave 3)
- [ ] 01-04-PLAN.md — committed index + staleness gate, CI skip gate, GitHub Actions workflow and badge, push and confirm green (wave 4)
**Research**: Not needed (standard patterns)

### Phase 2: Eval Harness Integrity
**Goal**: The evaluation is a trustworthy, frozen yardstick: it survives bad provider responses, records full provenance, grades citations independently of the system under test, and reports results against the declared thresholds with honest statistics
**Depends on**: Phase 1
**Requirements**: EVH-01, EVH-02, EVH-03, EVH-04, EVH-05, EVH-06, EVH-07, EVH-08, EVH-09, EVH-10
**Success Criteria** (what must be TRUE):
  1. A FakeProvider end-to-end run of `evalrun.main` writes results files and a report showing three latency series (end-to-end, model-reached, retrieval), each with median, inclusive p95, max and n. The report also shows threshold pass/fail, n/N with Wilson 95% CIs, a confusion matrix, a refusal-by-layer breakdown, citation validity vs gold-page correctness, and a per-question table
  2. Injecting a non-JSON or timed-out provider response produces a `technical_failure` row and the run continues; killing a run midway and restarting with `--resume` completes it without redoing finished rows, and `--only` restricts a run to named questions
  3. Every run's output carries a provenance block (git SHA and dirty flag, Ollama model digest and version, seed, num_ctx, TOP_K, thresholds, index fingerprint, CHUNKER_VERSION, dataset sha256, hardware), uses a fixed seed and a warm-up call, and flags prompt truncation
  4. Citations are graded by an eval-side strict checker and number audit that do not import the verifier's `quote_in_text`. A `fabricated_citations` count, which includes answered unanswerable questions, appears in the report, and the definition of "fabricated" is written down in the repo. `raw_model_text` and verifier debug appear in the eval JSON but never in the public API
  5. The adversarial fabrication suite (near-miss quotes, edge rewrites, inserted negation, invented single digits, invented numbers) is in `tests/`. The 40-question dataset is frozen by hash, and the runner refuses to report a run whose dataset hash differs
**Plans**: TBD
**Research**: Mostly standard. Quick check of Ollama 0.24.0 `/api/show` digest fields and the `seed` option during planning

### Phase 3: Baseline Run & Failure Analysis
**Goal**: An honest, committed "before" measurement on local qwen2.5:3b exists, and every failure in it is explained by root cause, so that later fixes are justified by evidence rather than by question IDs
**Depends on**: Phase 2
**Requirements**: EVR-01, EVR-02
**Success Criteria** (what must be TRUE):
  1. A full 40-question baseline on qwen2.5:3b has 40/40 rows and 0 technical failures, and its `run-*-baseline.{json,md}` files are committed exactly as produced (no hand edits)
  2. A written failure taxonomy groups every baseline failure by root cause (for example quote verifier, identifier regex, evidence gate, model), with counts that add up to the total failures and one real rejected quote or example per cause
  3. The baseline run's provenance SHA matches a commit where `answer.py`, `retrieve.py` and `index.py` were not modified during the run
**Plans**: TBD
**Research**: Not needed (execution and analysis)
**Notes**: The run takes about 40-45 min on CPU and runs detached. Demo-track work (Phases 5-6) may proceed meanwhile, but makes no commits to measured modules while the run is in progress.

### Phase 4: Verifier Fixes & Final Re-run
**Goal**: The verifier's known bugs and the baseline's evidenced false-refusal causes are fixed without loosening fabrication protection, and a final run measured with the unchanged yardstick shows the result against the relaxed thresholds
**Depends on**: Phase 3
**Requirements**: VER-01, VER-02, VER-03, VER-04, EVR-03, EVR-04, EVR-05, EVR-06
**Success Criteria** (what must be TRUE):
  1. An answer with an invented single-digit number (1-9) absent from the cited text is withheld (the regression test landed before the fix). A citation keeps every verified quote for its source, and the API, UI highlighting and eval all show multiple quotes per source
  2. Quote-matching normalisation (NFKC, ligatures, soft and line-break hyphens, Unicode dashes, °, ×, spaces) is shared between the verifier and the UI highlight, match thresholds are not loosened, and every adversarial fixture from Phase 2 still fails to verify
  3. A change log lists every post-baseline verifier, gate or regex change by failure category (never by question ID), each with its guarding regression test
  4. The final 40-question run uses the same model digest, index and dataset hash as the baseline, is committed and tagged `eval-final`, and either meets the thresholds (0 fabricated or unsupported citations; at least 8/10 unanswerable refused; at most 35% false refusals) or, after at most one extra fix loop, records the miss honestly
  5. A stability re-run of the final configuration reports how many of the 40 outcomes changed, and a script regenerates the README/case-study results tables from the committed eval JSON with no hand-typed numbers
**Plans**: TBD
**Research**: Light (normalisation choices come from Phase 3 data, not external research)
**Notes**: The final run and the stability re-run are each about 40-45 min of CPU time. Phases 5-6 may proceed in parallel, but nothing is committed to `answer.py`, `retrieve.py` or `index.py` while a run is in progress.

### Phase 5: API Hardening & Haiku Adapter
**Goal**: The API is safe to expose publicly: slow model calls cannot stall the server, Haiku 5.5 is called correctly, spend is capped on real model calls only, rate limiting cannot be spoofed, and access is invite-gated with an instant kill switch
**Depends on**: Phase 1 (and Phase 2 for the shared `llm.py` ProviderError change, EVH-02)
**Requirements**: API-01, API-02, API-03, API-04, API-05, API-06, API-07
**Success Criteria** (what must be TRUE):
  1. While a slow model request is in flight, `/api/health` still answers promptly (test), and requests beyond the concurrency limit get a 503 "busy" response
  2. The Anthropic adapter sends a Haiku 5.5-compatible request (no temperature/top_p/top_k, low effort, max_tokens about 2000, model ID and API version from env), handles `max_tokens`/`refusal` stop reasons (respx body tests), and one live smoke call succeeds
  3. Only real model calls count toward the daily cap; hitting it returns 429 with a friendly reset-time message, the cap resets on UTC days, writes atomically under a lock, and fails closed on a corrupt usage file
  4. Rate limiting keys on the configured trusted client-IP header (for example `Fly-Client-IP`) or the peer IP, ignores a spoofed `X-Forwarded-For` (test), is thread-safe and evicts empty keys
  5. Opening `/demo?invite=TOKEN` with a valid env-listed token sets an HttpOnly cookie that allows free-form questions; revoked or wrong tokens do not (constant-time compare); `DEMO_ENABLED=0` stops all model calls immediately; and a test shows the API key never appears in logs or responses
**Plans**: TBD
**Research**: **Needs research.** Haiku 5.5 request specifics (whether `temperature` returns a 400, the `output_config`/effort field shape, structured-output options) and how the HttpOnly invite cookie works under the existing CSP
**Notes**: Can run in parallel with the eval runs of Phases 3-4. It does not touch `answer.py`, `retrieve.py` or `index.py`. Its `llm.py` Anthropic-path changes must not land while an Ollama eval run is in progress.

### Phase 6: Live Demo Deployment & Demo UX
**Goal**: Anyone with the link can see Sourcebook working live: invite holders ask free-form questions on Haiku within a hard spend boundary, and every visitor can try cached example answers and see how each answer was verified
**Depends on**: Phase 5 (and Phase 1 for the committed index)
**Requirements**: DEMO-01, DEMO-02, DEMO-03, DEMO-04, DEMO-05, DEMO-06, DEMO-07, DEMO-08
**Success Criteria** (what must be TRUE):
  1. The demo is reachable at a public URL (Fly.io unless research says otherwise), served by exactly one machine from a Docker image that contains the prebuilt index but no PDF, secrets or poppler, with `AUTO_INGEST=0`; a post-deploy smoke test confirms a fresh deploy answers without the PDF
  2. The daily usage count survives a restart and a redeploy (persistent volume). The Anthropic key lives only in the host's secret store, in a dedicated workspace with a monthly spend limit and alerts
  3. A visitor sees a demo banner (scope, model, privacy) and example chips, including one unanswerable question. Clicking a chip returns a cached answer instantly at zero model cost, even without an invite and after the cap is hit
  4. Each answer shows a "how this was verified" panel (quote matched, numbers checked, retrieval scores) built from public booleans and scores only, and the visitor can see how many questions remain today
  5. A scheduled uptime check pings `/api/health` and reports failures
**Plans**: TBD
**UI hint**: yes
**Research**: **Needs research.** Fly.io volumes per Machine, default Machine count, suspend behaviour with volumes, `Fly-Client-IP` guarantees, and Anthropic workspace spend-limit setup (Render Starter plus a disk as the fallback)
**Notes**: Can run in parallel with the eval runs of Phases 3-4. Regenerate the cached chip answers from the final verifier once Phase 4 is tagged, so the demo shows final behaviour (for example multi-quote citations).

### Phase 7: Write-up
**Goal**: A hiring manager gets the result in five lines and an engineer can audit every claim: the README and the layered case study present real before/after numbers, honest limits and design reasoning, each number traceable to a committed results file
**Depends on**: Phase 4 (final numbers) and Phase 6 (live URL)
**Requirements**: DOC-01, DOC-02, DOC-03, DOC-04, DOC-05
**Success Criteria** (what must be TRUE):
  1. The README has no `RESULTS_PLACEHOLDER` or `LIMITS_PLACEHOLDER` left. The results table is generated from the committed eval JSON, documented limitations are present, and a link check finds no broken links
  2. `docs/CASE_STUDY.md` opens with a TL;DR of at most 5 lines and a before/after table (n/N, CIs), followed by engineer-depth sections: retrieval, verification design, eval methodology, failure stories, fixes (including any that raised refusals), design decisions with rejected alternatives, and threats to validity (including tuning on the same 40 questions)
  3. The README and the case study both state clearly that the eval numbers come from local qwen2.5:3b while the live demo runs Anthropic Haiku, and both link to the live demo
  4. Every number in the README, case study and `SECURITY_AND_COST.md` links to a committed results file, and a grep finds no overclaims ("hallucination-free", "100% accurate") and no unsupported statements
  5. The case study shows screenshots of a cited answer and a refusal taken from the final version
**Plans**: TBD
**Research**: Not needed (standard patterns)

### Phase 8: Codebase Knowledge Graph & Study Guide
**Goal**: The author can explain the whole system in an interview from an accurate, generated map of the final code, a study guide that traces real flows, and a queryable graph
**Depends on**: Phase 7 (built last, on tagged final code)
**Requirements**: KG-01, KG-02, KG-03, KG-04, KG-05, KG-06
**Success Criteria** (what must be TRUE):
  1. Opening `docs/knowledge-graph/index.html` (a single file) shows about 30-50 curated nodes coloured by layer, with static call edges, data-flow edges and request/ingest/eval flow overlays. Clicking a node shows its role and `file:line`
  2. Re-running the generator script on the tagged final code reproduces `index.html` and `graph.json`, both stamped with the git SHA, and a test fails if any node's symbol no longer exists
  3. `docs/knowledge-graph/STUDY_GUIDE.md` explains the request, ingest and eval flows and every key function's role. It includes a table of where each data file lives and which code reads and writes it, the design decisions with rejected alternatives, and one real question traced end to end with real intermediate values
  4. The study guide contains a tiered bank of 30-50 interview questions with answers, plus 60-second and 5-minute pitch scripts
  5. A code-only graphify graph of `src/` (no PDF) is stored in `.planning/graphs/`, and `graphify status` recognises it
**Plans**: TBD
**UI hint**: yes
**Research**: **Light.** Confirm graphify 0.9.129 code-only flag names, Python coverage and `GRAPHIFY_OUT` behaviour. The GSD graphify skill wiring is broken on this install, so run the `graphify` CLI directly

## Progress

**Execution Order:**
Critical path: 1 → 2 → 3 → 4 → 7 → 8. Demo track 5 → 6 runs alongside 3-4 (after 1-2).

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Foundations | 2/4 | In Progress|  |
| 2. Eval Harness Integrity | 0/TBD | Not started | - |
| 3. Baseline Run & Failure Analysis | 0/TBD | Not started | - |
| 4. Verifier Fixes & Final Re-run | 0/TBD | Not started | - |
| 5. API Hardening & Haiku Adapter | 0/TBD | Not started | - |
| 6. Live Demo Deployment & Demo UX | 0/TBD | Not started | - |
| 7. Write-up | 0/TBD | Not started | - |
| 8. Codebase Knowledge Graph & Study Guide | 0/TBD | Not started | - |
