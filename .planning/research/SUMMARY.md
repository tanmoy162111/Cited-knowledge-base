# Project Research Summary

**Project:** Sourcebook, the Cited-Answer Knowledge Assistant (milestone: prototype to finished portfolio piece)
**Domain:** Brownfield finish of a small cited-answer RAG system. Covers eval integrity, verifier hardening, a public paid-LLM demo, a layered case study and a codebase knowledge graph.
**Researched:** 2026-12-11
**Confidence:** MEDIUM-HIGH

## Executive Summary

Sourcebook already works: it does hybrid BM25+LSA retrieval with an evidence gate, raw-httpx model adapters, in-code citation verification, a hardened FastAPI app and a 40-question eval set. This milestone adds no new architecture. It is about **measurement integrity and honest presentation**. Experts finish projects like this in a fixed order. First they fix the ruler, then they measure the "before", then they change the system only for reasons the evidence supports, then they measure the "after" with the same ruler, and only after that do they publish. All four research files reach this ordering on their own. The existing layered pipeline (`api -> answer -> retrieve -> index -> ingest -> config`) stays. Every change fits into an existing module, and there are no new subpackages and no new heavy infrastructure.

**Recommended approach.**
- Keep the custom, deterministic, judge-free eval runner. Do not use RAGAS or DeepEval: an LLM judge on a 3B CPU model would be slower, noisier and harder to reproduce than the system it grades.
- Before the baseline: fix the eval's measurement bugs, give the eval its own strict citation grader, and record full run provenance (git SHA, Ollama model digest and version, seed, index fingerprint, dataset hash).
- Commit the prebuilt index (`chunks.jsonl` + `meta.json`, about 357 KB, public-domain text). Use it both as the eval's reproducibility anchor and as the only corpus artefact shipped to production (`AUTO_INGEST=0`, no PDF, no poppler in the image).
- Deploy on **Fly.io**: one Machine, a 1 GB volume for `usage.json`, `auto_stop = "suspend"`, count pinned to 1.
- Make `/api/ask` non-blocking by wrapping the *whole* `answerer.answer` call in `run_in_threadpool` with a small concurrency limiter.
- Count spend through a `CappedProvider` decorator, so only real model calls use up the cap. Back it with an **Anthropic dedicated-workspace monthly spend limit** as the real hard ceiling.
- Build the knowledge graph last, from a tagged final SHA, using static-only edges.

**Key risks.**
1. **The eval cannot detect fabrication today.** `evalrun.classify` re-checks citations with the same fuzzy `quote_in_text` that the verifier uses. Loosening the verifier would loosen the grader at the same moment, so "0 fabricated" would prove nothing.
2. **The Anthropic adapter will break on Haiku 5.5.** It sends `temperature` and `max_tokens: 700`, and thinking tokens count toward `max_tokens`. The result is empty text, which looks like a false "non-JSON" failure.
3. **Overfitting.** The fixes are tuned on the same 40 questions that are used to score them.
4. **Demo spend and cap holes.** These include an ephemeral disk, refusals that use up the budget, a spoofable client IP and leaked secrets.
5. **Overclaiming or stale artefacts in the write-up and graph.**

Each risk has a concrete, cheap mitigation, set out below. Most of them belong in the first two phases.

## Key Findings

### Recommended Stack

Nothing heavy is added. Every runtime change uses libraries that are already installed. New dev tooling is limited to ruff, respx and (optionally) pytest-cov. See STACK.md.

**Core technologies:**
- **Custom eval runner (kept), with stdlib `statistics.quantiles(..., method="inclusive")`.** Deterministic metrics computed in code, correct percentiles, no new dependency.
- **`starlette.concurrency.run_in_threadpool` / `anyio.to_thread.run_sync` with `CapacityLimiter(2)`.** Non-blocking `/api/ask` in one line. Sync providers, the CLI and eval stay unchanged. Do **not** async-ify providers: retrieval and verification are CPU-bound and would still block.
- **GitHub Actions + `astral-sh/setup-uv@v10` + `actions/checkout@v7` + Ruff 0.17.7** (pinned via `uv.lock`). CI must `apt-get install poppler-utils` because the synthetic-PDF ingest tests need it. Run pytest with `-rs` so skips are visible. Use `line-length = 120` to avoid a huge reformat diff.
- **respx 0.23.1.** Transport-level tests for the Anthropic request body, non-JSON bodies and `stop_reason` handling. Do not bump httpx (stay on 0.28.1).
- **Anthropic `claude-haiku-5-5`** ($0.10 / $0.50 per MTok, about $0.001 per question). **Required request shape:** no `temperature`/`top_p`/`top_k`; `output_config: {"effort": "low"}`; `max_tokens` about 2000; explicit handling of `stop_reason` `max_tokens` and `refusal`. Recompute cost for the new tokenizer (about 30% more tokens).
- **Fly.io** (shared-cpu-1x 1 GB, 1 GB volume at `/data`). About $0–7 per month. It has a real persistent volume, a trustworthy `Fly-Client-IP` header and cold starts of a few hundred milliseconds from suspend. Fallback: Render Starter plus a disk.
- **graphify (`graphifyy` 0.9.129)** run as the **CLI directly** (see Pitfalls), code-only on `src/`, output copied to `.planning/graphs/`.
- **Custom `scripts/build_codemap.py`** (stdlib `ast` + a curated node manifest), with **vis-network 10.1.7 inlined** into one self-contained HTML file. This produces the curated 30–50-node interactive map, which graphify's exhaustive auto-clustered graph cannot provide.

**Version constraints:** Python 3.14, httpx 0.28.1 pinned, graphifyy within GSD's tested `>=0.4.0,<1.0`. FastAPI and uvicorn upgrades are not needed.

### Expected Features

See FEATURES.md for the full tables. Audiences: (a) engineers who audit numbers, (b) hiring managers who skim, (c) anonymous demo visitors, (d) the author preparing for interviews.

**Must have (table stakes):**
- **Eval report:**
  - provenance block and a one-line reproduction command
  - pass/fail against the declared thresholds, always shown as n/N
  - an outcome confusion matrix, with refusal rate (on unanswerables) and false-refusal rate (on answerables) reported separately
  - fabrication count, including when it is 0
  - citation *validity* (verbatim, true by construction, so say so) and citation *correctness* (matches the gold page) as separate numbers
  - refusal-reason / layer breakdown
  - technical failures kept separate from refusals
  - split latency with n stated
  - per-question table and failure taxonomy with one real example per cause
  - baseline vs final with the change list between them
  - Wilson 95% CIs and caveats for small n and overfitting
  - an eval-model vs demo-model statement
- **Fabrication regression test suite**, landed *before* any verifier loosening (a PROJECT honesty constraint).
- **Case study:**
  - TL;DR of 5 lines or fewer, then a results table generated from the eval JSON (never typed by hand)
  - screenshots of both a cited answer and a refusal
  - limitations, design decisions with rejected alternatives, and a before/after narrative
  - a "model box" (eval on qwen2.5:3b, demo on Haiku)
- **Demo:**
  - workspace spend limit, and a cap that counts only model calls, with atomic writes and UTC days
  - proxy-aware per-IP limiter, access control that doesn't kill click-through, and a kill switch (`DEMO_ENABLED`)
  - demo banner, and example chips that include an unanswerable question
  - a friendly "budget used / resets 00:00 UTC" state
  - secrets kept in the host store only
- **Knowledge graph:** a curated map of about 40 nodes with request, ingest and eval flow overlays; a study guide (flows, data-artefact table, key functions, decisions, 30+ tiered interview Q&A, 60-second and 5-minute pitches); a graphify graph in `.planning/graphs/`; everything stamped with the SHA.

**Should have (differentiators):**
- Refusal funnel (per-layer attribution), shared by the eval, case study and study guide.
- One question traced end to end with real intermediate values, shared by the case study and study guide.
- A "how this answer was verified" panel in the UI (booleans and scores only).
- **Cached answers for the example chips.** They cost nothing and keep the demo usable when the cap is hit or the visitor has no token.
- A run-to-run stability check, reported as "k of 40 outcomes changed".
- A small held-out question set (see the reconciliation below; recommended, so effectively P1).

**Defer / P3:**
- Layer ablation runs (each is about 40 minutes of CPU).
- A labelled Haiku spot-check on about 10 questions (about $0.01; never the headline).
- Remaining-quota display and aggregate usage counters.
- Glossary, self-quiz `<details>`, whiteboard checklist.

**Anti-features (do not build):** RAGAS or an LLM judge as the headline; a single composite "accuracy" score; per-question fixes or editing questions after the baseline; streaming (it conflicts with verify-before-show); user accounts or OAuth; PDF upload; chat history; model picker; storing raw questions; multi-replica deployment or Redis; an every-function graph; LLM-written graph edges; the claims "hallucination-free" or "100% accurate".

### Architecture Approach

The pipeline is sound and stays. Changes land in existing modules. Five patterns drive the work (see ARCHITECTURE.md).

- **Fixed yardstick, variable system.** Freeze `classify`, `summarise`, the dataset and the index before the baseline. Change only the verifier and normalisation between baseline and final.
- **Provider decorator for spend.** `CappedProvider(inner, DailyCap)` implements `LLMProvider` and is built only in `create_app()`. The eval never wraps it, and retrieval refusals never reach it. It adds a new reason `daily_cap` that maps to HTTP 429.
- **Threadpool offload with synchronous providers.**
- **Prebuilt artefacts, no corpus work in production.**
- **Graph derived from the final tagged code.**

The API/security track does not touch the modules that decide eval outcomes, so it can run in parallel with the eval track.

**Major components and changes:**
1. **`evalrun.py` (measurement).**
   - Split latency (end-to-end vs model-reached vs retrieval) with correct quantiles.
   - Isolate each question with try/except, so a failure becomes a `technical_failure` row.
   - Write results incrementally to `.jsonl` and support `--resume`.
   - Add a provenance and thresholds block.
   - Add a **strict independent citation check** that does not import `quote_in_text`, a `fabricated_citations` count that also covers answered unanswerables, and capture of `raw_model_text` + `debug`.
2. **`answer.py` (verification).**
   - Fix the single-digit bypass: delete the filter and strip `[S#]` before `numbers()`.
   - Change `Citation.quote` to `quotes: list[str]`; the API, `app.js` and the eval change in the same commit.
   - Make targeted normalisation fixes: NFKC, ligatures, soft hyphen, line-break hyphenation, °, ×, Unicode dashes and spaces.
   - Add a non-public `debug` field that is excluded from `public()`.
3. **`llm.py` (adapters).**
   - Guard `r.json()` so a `ValueError` becomes `ProviderError`.
   - Correct the Haiku 5.5 request shape and handle `stop_reason`.
   - Add an Ollama `seed`, a warm-up call and a `prompt_eval_count` check against `num_ctx` to catch silent truncation.
   - Add `CappedProvider`.
4. **`security.py` / `api.py` (delivery).**
   - Use `run_in_threadpool` with a limiter, returning 503 "busy" when full.
   - `DailyCap`: UTC dates, tmp file + `os.replace` under a lock, and fail closed on a corrupt file.
   - Add a `client_key(request)` helper that reads `Fly-Client-IP` behind a setting.
   - Evict empty limiter keys.
   - Add access control, a kill switch, `AUTO_INGEST` and a model ID set by env.
5. **Packaging.**
   - `Dockerfile` (`python:3.14-slim` + uv multi-stage, `uv sync --locked --no-dev`, no PDF, no poppler), `.dockerignore` (excluding `.env*`, `data/raw`, `.planning`, `eval/results`), `fly.toml`.
   - A committed `data/index/`, with a CI test that **fails** when the index is stale.
6. **Derived artefacts.** `docs/CASE_STUDY.md`, the README results (generated), `docs/knowledge-graph/{index.html, STUDY_GUIDE.md, graph.json}` and `.planning/graphs/`.

**Anti-pattern warning (hygiene):** pydantic manifest validation must return the **raw dict**, or the fingerprint must be computed from the raw bytes. Otherwise `corpus_fingerprint()` changes and the committed index looks stale.

### Critical Pitfalls

1. **The grader shares the verifier's fuzzy matcher, so "0 fabricated" cannot be falsified.**
   - Before the baseline, add an eval-side strict exact-substring checker (minimal, frozen normalisation) and an eval-side number audit (each number must appear in the verified quote spans).
   - Write down the definition of "fabricated citation" before the run.
   - Keep the adversarial fixtures (near-miss quotes, edge rewrites, inserted negation, invented single digits) failing forever.
   - If raw answers are saved, stored rows can be re-graded offline later.
2. **The Haiku 5.5 request shape is wrong.** It sends `temperature` and `max_tokens: 700`, and thinking eats the budget. Fix it with respx request-body tests plus one live smoke call before any hosting work.
3. **Overfitting / Goodhart on 40 questions.** Each answerable question is 3.3 percentage points.
   - Write and commit a timestamped hold-out set *before* reading the baseline failures.
   - Fixes must target mechanisms, not question IDs. `synonyms.json` should not grow during the fix phase.
   - Report Wilson CIs, keep the thresholds fixed, and publish a miss if the final run fails them.
   - Pair every false-refusal fix with a check that unanswerables are still refused.
4. **Fuzzy-edge tolerance and page-level number checks.** The 0.92 longest-match rule lets the first and last ~8% of a quote be rewritten. Numbers are matched anywhere on a dense page.
   - Fix false refusals by **normalising more, not matching more loosely**: exact substring after better normalisation.
   - If fuzz stays, digit runs must appear inside the matched span.
   - Share that normalisation with the UI `highlight`.
   - The single-digit fix may *raise* false refusals (for example A02, "3-hour"). Report that honestly.
5. **Unreproducible or fragile runs.** There is no Ollama seed, the `:3b` tag can change underneath, truncation by `num_ctx` is silent, a 40-minute run dies on one bad response, and A01's latency includes the cold model load.
   - Add a seed, record the digest and versions, and warm up before timing.
   - Write rows incrementally and support `--resume`.
   - Run detached (`nohup`/`systemd-run`) with sleep disabled.
   - Do not write `latest.md` if there are any technical failures.
6. **Demo spend and cap holes.**
   - Use a dedicated Anthropic workspace with a monthly limit (the default workspace cannot have one).
   - Count the cap in `CappedProvider` only.
   - Keep `usage.json` on the volume.
   - Run `fly scale count 1` and check it with `fly machines list`, because per-Machine volumes would double the cap.
   - Never use `--forwarded-allow-ips='*'`.
   - Never put the key in the image, config or logs: use `.dockerignore`, `fly secrets` and `redact`, then grep the image for `sk-ant`.
7. **A stale, dense or invented knowledge graph.** Tag the code before building it. Use static AST/EXTRACTED edges only, each carrying `file:line`. Keep each view to about 50 nodes or fewer. Add a symbol-existence test.

## Reconciled Conflicts (decisions for the roadmapper)

| Topic | Research positions | **Recommendation** |
|---|---|---|
| **Demo access control** | STACK: Turnstile on by default, optional bearer token. FEATURES: token-in-link (`/?k=`), Turnstile only if abused. ARCHITECTURE: `ACCESS_TOKEN` in an `X-Access-Token` header, `?key=` saved to sessionStorage. PITFALLS: query tokens leak via Referer, logs and screenshots; use an invite link that sets an HttpOnly cookie and redirects, and give anonymous visitors cached answers. | **Invite link → HttpOnly cookie → redirect** (`/demo?invite=<token>`; tokens listed in env, revocable, compared with `hmac.compare_digest`; one per application if wanted). Anonymous visitors without a cookie get the **cached example-chip answers**, so the product is always visible. The real money boundary is the workspace spend limit plus `CappedProvider`. **Turnstile is deferred** (P3, used only if abuse happens): it needs CSP widening and has MEDIUM-confidence details. Keep a `DEMO_ENABLED` kill switch. Reject Basic auth and accounts. |
| **Hold-out question set** | PITFALLS: required, 10–15 questions committed before the baseline failure analysis. FEATURES: optional P3. | **Yes, 10–12 questions** (about 2/3 answerable with paraphrased wording, 1/3 in-domain-absent or false-premise unanswerables), written and committed with a timestamp **before the baseline report is read**, and run **once**, on the final config only. Cost: about 1–2 hours of authoring plus validating support quotes against the committed index, and about 10–15 minutes of CPU for one run. It is cheap and directly answers the most obvious reviewer objection. Report it separately; never merge it into the headline 40. |
| **Hosting** | STACK: Fly with `auto_stop = "suspend"`, `min_machines_running = 0`. PITFALLS: `min_machines_running = 1` to avoid cold starts. | **Fly.io, `suspend`, min 0, count pinned to 1.** Waking from suspend takes a few hundred ms and the index rebuild takes about 1 s, so an always-on machine is not needed. Switch to min 1 (about $6.70/mo) only if the smoke test shows slow wakes. Fallback: Render Starter plus a disk. Verify the Fly-specific claims in the deploy phase. |
| **Client IP** | ARCHITECTURE: uvicorn `--proxy-headers` + `FORWARDED_ALLOW_IPS`. STACK: don't trust XFF; read `Fly-Client-IP` behind a setting. | **One `client_key(request)` helper** that reads the header named in `TRUSTED_CLIENT_IP_HEADER` (`fly-client-ip` on Fly) and falls back to the peer IP. No `--forwarded-allow-ips='*'`. Add a spoofed-XFF test. |
| **Commit `data/index/`?** | ARCHITECTURE: commit it, and fail CI if it is stale. STACK: copy it from the build context; real-corpus tests keep skipping. | **Commit it** (about 357 KB, public domain). It pins the chunks both eval runs are measured against, lets the Docker image build from a clean checkout, and activates `test_dataset_fully_valid_against_real_index` in CI. Tests that need the PDF keep skipping, shown with `-rs`. Record the poppler version in `meta.json`. |
| **Where to count the cap** | ARCHITECTURE: `CappedProvider` decorator. PITFALLS: move the check into `Answerer`. | **`CappedProvider`.** It counts the same calls without putting abuse policy into the core contract or adding a special case for the eval. |
| **Anthropic `max_tokens`** | PITFALLS: keep 700. STACK: about 2000. | **About 2000 with `effort: low`.** 700 breaks under adaptive thinking. Bound the worst-case cost through the cap and workspace limit instead. |
| **p95 with n≈30** | STACK/ARCHITECTURE: inclusive quantiles. PITFALLS: report median and max instead. | Report **median, p95 (inclusive, stating that it is close to the 2nd-largest value) and max, each with n**, in three latency series. |
| **Haiku spot-check** | Optional in all files. | P3. If done, label it clearly, about 10 questions, cost stated, never the headline. |
| **Ollama `format` = JSON schema** | STACK: optional, only after the baseline. | Allowed only as a named fix between baseline and final, listed in the change list. |

## Cross-Cutting Critical Items (must not slip)

1. **An independent strict grader must exist before the baseline.** The eval must stop importing `quote_in_text`/`verified_quote` for its citation check. Add the eval-side number audit and the fabricated-citation count, including answered unanswerables.
2. **Haiku 5.5 request shape:** no `temperature`/`top_p`/`top_k`, `output_config.effort = "low"`, `max_tokens` about 2000, `stop_reason` `max_tokens`/`refusal` handled, respx body test plus a live smoke call, and the model ID read from env. This blocks all demo work.
3. **Ship the prebuilt index with `AUTO_INGEST=0`** in the image. Never ingest in the container. A fresh deploy must answer without the PDF.
4. **Ollama seed plus run provenance before the baseline:** seed, model digest, Ollama version, git SHA and dirty flag, index fingerprint, `CHUNKER_VERSION`, dataset sha256, `num_ctx`, `TOP_K`, thresholds, hardware, and a `prompt_eval_count` truncation flag. Also a warm-up call. Do not commit to measured modules while a run is in progress.
5. **graphify skill wiring is broken on this install.** The skill calls `$HOME/.claude/get-shit-done/bin/gsd-tools.cjs`, which does not exist; the real path is `/home/tanmoy/.claude/plugins/cache/gsd-plugin/gsd/3.4.5/bin/gsd-tools.cjs`. It also refers to a `gsd-graphify-builder` agent that does not exist. **Run the `graphify` CLI directly** (`uv tool install graphifyy==0.9.129`), code-only, on `src/` with `data/raw` excluded and no hook or `claude install`. Then copy `graph.json`, `graph.html` and `GRAPH_REPORT.md` into `.planning/graphs/`, set `graphify.enabled true` and confirm with `gsd-tools.cjs graphify status`.
6. **Threads plus a file cap is a new race.** Land the `DailyCap` lock and atomic replace in the same phase as the threadpool change, along with a thread-safe `RateLimiter`.
7. **Measurement bugs are fixed before the baseline; verifier bugs are fixed after it.** Fixing the verifier first would erase the honest "before".

## Implications for Roadmap

Suggested structure: **8 phases**. The critical path is 1 → 2 → 3 → 4 → 7 → 8. Phases 5 and 6 (the demo track) can be worked while the roughly 40-minute CPU eval runs in phases 3 and 4 are going. Phase 5 does not touch `answer.py`, `retrieve.py` or `index.py`. Its commits change the SHA, so record the SHA at the start of each run, or develop it on a branch.

### Phase 1: Foundations (CI, lint, committed index, hygiene)
**Rationale:** Formatting churn and behaviour-neutral cleanup land before any behaviour diff, so the verifier diffs stay readable and the baseline SHA describes clean code. CI then guards every later phase.
**Delivers:**
- `[tool.ruff]` (line length 120, modest rule set) and one formatting-only commit.
- `.github/workflows/ci.yml` (setup-uv, poppler-utils, `uv sync --locked`, ruff check and format, `pytest -rs`) and a README badge.
- `data/index/` un-ignored and committed, plus a CI test that fails when it is stale.
- Hygiene: explicit `load_dotenv()` at the entry points, pydantic manifest validation that returns the raw dict (with a test that the fingerprint is unchanged), dead params removed (`force`, `state["retriever"]`, `best`), logging configured with `redact`, and an `AUTO_INGEST` setting.

**Addresses:** the CI and code-hygiene requirements.
**Avoids:** Architecture anti-pattern 3 (fingerprint drift); the PDF-dependent CI flakiness pitfall.
**Research flag:** standard patterns, skip research.

### Phase 2: Eval Harness Integrity (fix the ruler) and Hold-out Authoring
**Rationale:** Every later number depends on this ruler. It must be frozen before anything is measured.
**Delivers:**
- Latency split into three series with correct quantiles and n stated.
- Survival of non-JSON responses (`r.json()` guard plus a per-question try/except, recorded as `technical_failure`).
- Incremental `.jsonl` output, `--resume` and `--only`.
- Provenance block, Ollama `seed`, warm-up and the `prompt_eval_count` truncation flag.
- Thresholds pass/fail block, Wilson CIs, confusion matrix, refusal-layer breakdown, `retrieval_hit`, and tagging by question type and unanswerable type.
- **Strict independent citation grader**, eval-side number audit and `fabricated_citations` count (including answered unanswerables), with the definition of "fabricated" written down.
- `raw_model_text` + `debug` captured in the eval JSON only.
- A FakeProvider end-to-end test of `evalrun.main`.
- An adversarial fabrication fixture suite in `tests/test_answer.py`.
- A **timestamped hold-out set** (`eval/holdout.json`) committed, and a freeze of `eval/questions.json` by hash.

**Addresses:** eval report table stakes; pitfalls 1, 5, 6, 7 and 8, and part of 4.
**Research flag:** mostly standard. Check the Ollama `/api/show` digest fields and the `seed` option against the installed Ollama 0.24.0.

### Phase 3: Baseline Run and Failure Analysis
**Rationale:** This is the honest "before". The analysis decides which fixes are justified.
**Delivers:** the full 40-question run on `qwen2.5:3b` (detached, about 40–45 minutes, 40/40 rows, 0 technical failures); a committed, untouched `run-*-baseline.{json,md}`; and a failure taxonomy grouped by root cause, with counts and real rejected quotes. Run `quote_in_text` and the strict grader over the `quote_not_in_source` rows to sort each failure into a cause.
**Avoids:** pitfall 4 (the hold-out is already committed); no commits to measured modules during the run.
**Research flag:** none (execution and analysis).

### Phase 4: Verifier Fixes and Final Re-run
**Rationale:** Changes must be motivated by baseline evidence, each one guarded by a regression test, and measured with the unchanged Phase 2 ruler.
**Delivers:**
- The single-digit bypass fixed test-first.
- `quotes: list[str]` across the API, `app.js` (highlighting each quote, using the shared normalisation) and the eval.
- Normalisation fixes (NFKC, ligatures, hyphenation, glyph variants) instead of a looser threshold, with digit runs required inside any fuzzy span.
- Gate or identifier-regex tweaks only if the analysis supports them.
- Every change logged by failure category, never by question ID.
- Final run (same digest, index and dataset), the hold-out run once, and an optional stability re-run (flip rate).
- `run-*-final.*`, `latest.md`, a git tag `eval-final`, and a small script that renders the results table from the JSON.
- If the thresholds are missed, loop once, then publish the miss.

**Addresses:** the verifier-fix and final re-run requirements; pitfalls 2, 3 and 4.
**Research flag:** light. The normalisation choices come from Phase 3 data, not external research.

### Phase 5: API Hardening and Haiku Adapter
**Rationale:** This is required before any public exposure. It is independent of the eval track (except `llm.py`'s Anthropic path), so it can start once Phase 1 is done.
**Delivers:**
- **Haiku 5.5 request-shape fix** with respx tests (no temperature, `effort: low`, `max_tokens` about 2000, `stop_reason` handling) and the model ID and API version read from env.
- `run_in_threadpool` around the whole `answer()` call, with a `CapacityLimiter`/semaphore of 2 that returns 503 when busy, and a concurrency test (a slow FakeProvider must not delay `/api/health`, which should answer in under 200 ms).
- `CappedProvider` with `daily_cap` mapped to 429.
- `DailyCap`: UTC, atomic replace under a lock, fail closed.
- A thread-safe `RateLimiter` with eviction, and the `client_key` helper with a spoof test.
- Invite-link → HttpOnly cookie access, `auth_required` exposed, `DEMO_ENABLED` kill switch.
- A Haiku timeout of 30 s or less, and a test that a fake key never appears in logs.

**Avoids:** pitfalls 9, 10, 11 and 12; the Haiku 5.5 critical finding.
**Research flag:** **needs research.** Verify the Haiku 5.5 behaviour (whether `temperature` returns a 400, the `output_config` field name, and the structured-outputs field if JSON is malformed at low effort) and the details of the HttpOnly invite cookie under the existing CSP.

### Phase 6: Live Demo Deployment and Demo UX
**Rationale:** Harden first, then expose. The deployed demo needs the Phase 5 hardening and the index committed in Phase 1.
**Delivers:**
- Multi-stage uv `Dockerfile` (no PDF or poppler, `AUTO_INGEST=0`, a single process with no `--workers`), `.dockerignore` and `fly.toml` (suspend, min 0, `/data` volume, `USAGE_PATH=/data/usage.json`, `TRUSTED_CLIENT_IP_HEADER=fly-client-ip`).
- `fly scale count 1`, with `fly secrets` for the key and invite tokens.
- A **dedicated Anthropic workspace with a monthly spend limit** (about $10) and alerts.
- An image scan for secrets.
- Demo UX: banner (scope, model, privacy), example chips including a refusal, cached chip answers, a cap-hit message with the reset time, and a "waking up" state.
- A smoke test: a fresh deploy answers without the PDF, and real `usage` is measured from the first 20 calls.
- Optionally, an uptime cron against `/api/health`.

**Avoids:** pitfalls 10, 12 and 13.
**Research flag:** **needs research.** Fly volumes per Machine and the default Machine count, `Fly-Client-IP` guarantees, suspend behaviour with volumes, and how to set Anthropic workspace limits (all MEDIUM confidence, from training data).

### Phase 7: Write-up (README and Case Study)
**Rationale:** It needs the final numbers (Phase 4) and the live URL (Phase 6).
**Delivers:**
- README `RESULTS_PLACEHOLDER` (generated from the JSON) and `LIMITS_PLACEHOLDER`.
- `docs/CASE_STUDY.md`, layered: TL;DR, then a before/after results table with n/N and CIs, then the model box (qwen eval vs Haiku demo), then depth sections: retrieval, verification design, eval methodology, failure stories, fixes including any that raised refusals, hold-out results, threats to validity, design decisions and rejected alternatives, the refusal funnel and an end-to-end trace.
- `SECURITY_AND_COST.md` corrected (it currently says "see the report" when no report exists).
- Overclaim grep, a claim-to-evidence link for every number, and the CI badge.

**Avoids:** pitfall 14.
**Research flag:** standard, skip research.

### Phase 8: Codebase Knowledge Graph and Study Guide
**Rationale:** It must describe final code. Tag the code first; any later code change makes it stale.
**Delivers:**
- graphify CLI (code-only, `src/`, `data/raw` excluded, no hooks) copied into `.planning/graphs/` and checked with `gsd-tools.cjs graphify status`.
- `scripts/build_codemap.py` (curated manifest, `ast` call edges between curated nodes only, hand-added data-flow edges, each edge with `file:line`) producing `docs/knowledge-graph/index.html` (vis-network inlined, flow overlays) and `graph.json`, both stamped with the SHA.
- `STUDY_GUIDE.md`: flows, data artefacts, key functions, decisions, a tiered Q&A bank, pitches and "what breaks if" drills.
- A symbol-existence test.

**Avoids:** pitfall 15 and the broken graphify skill wiring.
**Research flag:** **light research.** Confirm graphify 0.9.129's code-only flag names and Python coverage, and how `GRAPHIFY_OUT` behaves.

### Phase Ordering Rationale

- **Fixed yardstick:** the measurement phases (1–2) come before the baseline (3), the system changes (4) come after it, and the write-up (7) uses only committed and tagged results. This is the only order that keeps the before/after claim provable.
- **Behaviour-neutral churn first:** formatting and hygiene in Phase 1 keep the Phase 4 diffs reviewable and keep the baseline SHA stable.
- **Two tracks:** the eval track (2 → 3 → 4) and the demo track (5 → 6) touch disjoint modules, apart from `llm.py`'s Anthropic path. Run the demo work while the CPU runs are going, because 2–4 hours of background eval time is the schedule driver.
- **Derived artefacts last:** the case study needs the numbers and the URL; the graph needs frozen code.

### Research Flags

Phases likely to need `/gsd:plan-phase --research-phase`:
- **Phase 5:** Haiku 5.5 API specifics (the effect of `temperature`, the `output_config` shape, structured outputs) and the invite-cookie and CSP interaction.
- **Phase 6:** Fly.io volume, Machine-count, suspend and client-IP behaviour; Anthropic workspace spend-limit setup.
- **Phase 8 (light):** graphify CLI flags and output location for the installed version.

Phases with standard patterns (skip research): **1, 2, 3, 4, 7.**

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Versions, model IDs and pricing were checked against PyPI, npm, GitHub and Anthropic docs on 2026-12-11, and `run_in_threadpool` and the uvicorn defaults were checked in installed source. Hosting and Turnstile are MEDIUM. |
| Features | MEDIUM-HIGH | Eval metric design and demo controls are backed by the literature and official docs. Case-study and portfolio advice comes from practitioner blogs that agree with each other. |
| Architecture | HIGH | Read directly from `src/kb/*`. Proxy and hosting details are MEDIUM; graphify specifics are LOW. |
| Pitfalls | MEDIUM-HIGH | Project-specific pitfalls come from reading the code (HIGH). Platform claims (Fly volumes, Ollama determinism) are MEDIUM. |

**Overall confidence:** MEDIUM-HIGH

### Gaps to Address

- **Whether `temperature` returns a 400 on Haiku 5.5** is unconfirmed. Settle it with a live smoke call in Phase 5, and verify the structured-outputs field name if needed.
- **The baseline's true failure profile** is unknown. The only evidence so far is 3 of 40 questions, 2 of which were false refusals. The Phase 4 scope depends on Phase 3, so plan Phase 4 as "fix categories found", not as a fixed list.
- **Whether the thresholds will be met** is unknown. The single-digit fix may raise false refusals. Decide now that a miss is published, not hidden.
- **Ollama determinism with a seed** on this CPU and version is unknown. Measure the flip rate once.
- **Fly.io specifics** (per-Machine volumes, the default of 2 Machines, suspend with volumes) come from training data. Verify in Phase 6, or fall back to Render Starter plus a disk.
- **Anthropic workspace spend-limit setup and the new-tokenizer cost** need confirming in the Console. Measure real usage from the first 20 calls.
- **graphify's Python parsing coverage and flags** in 0.9.129 need checking at install time.
- **Scope of the eval-side number audit (quote span vs page)** and of any narrowing of the verifier's number scope: if narrowing the verifier raises false refusals too much on a 3B model, report the trade-off rather than quietly widening it again.

## Sources

### Primary (HIGH confidence)
- Anthropic docs: models overview, pricing, Haiku 5.5 overview and migration guide (request shape, thinking counted against `max_tokens`, effort, `stop_reason` refusal, structured outputs); workspaces and rate limits.
- Fly.io docs: pricing, request headers (`Fly-Client-IP`), autostop/autostart.
- Render docs: free tier spin-down, ephemeral filesystem, persistent disks.
- setup-uv README; PyPI, npm and GitHub release metadata (fetched 2026-12-11).
- Installed source: `starlette/concurrency.py`, `uvicorn/config.py`; GSD `bin/lib/graphify.cjs` and `skills/graphify/SKILL.md`.
- Project code read directly: `src/kb/{evalrun,answer,llm,api,security,ingest,retrieve,config}.py`, `eval/questions.json`, `.planning/codebase/CONCERNS.md`, `docs/eval-iteration0-partial.log`.

### Secondary (MEDIUM confidence)
- Abstention and citation evaluation literature: ALCE surveys, RefusalBench, AbstentionBench, UAEval4RAG, DeclineCraft, and work on the limits of RAGAS faithfulness.
- Ollama non-determinism: arXiv 2408.04667 and practitioner write-ups.
- uvicorn/FastAPI behind-a-proxy docs; Cloudflare Turnstile server-side validation.
- graphify README (`--code-only`, EXTRACTED vs INFERRED edges, `graphify-out/`).

### Tertiary (LOW confidence)
- Portfolio and hiring-signal practitioner blogs (DataTalks.Club, techinterview.org, Towards AI).
- graphify flags across versions; Fly per-Machine volume and default Machine count; the AnyIO default limiter in practice; Render free-tier wake time.

---
*Research completed: 2026-12-11*
*Ready for roadmap: yes*
