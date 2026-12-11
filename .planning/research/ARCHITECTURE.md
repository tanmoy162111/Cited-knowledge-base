# Architecture Research

**Domain:** Cited-answer RAG portfolio piece (brownfield finish milestone): eval measurement, verifier fixes, API hardening, deployment packaging, CI, codebase knowledge graph
**Researched:** 2026-12-11
**Confidence:** HIGH for where changes land and how they integrate (read directly from `src/kb/*`). MEDIUM for hosting and proxy details (official docs, not tested). LOW for graphify specifics (third-party tool, flags change between versions).

> Scope: this is not a new architecture. The existing layered pipeline (`api -> answer -> retrieve -> index -> ingest -> config`, see `.planning/codebase/ARCHITECTURE.md`) is sound and stays. This document maps each milestone change onto that pipeline, names the seams to use, and sets a build order that keeps the before/after evaluation honest.

## Standard Architecture

### System Overview (target state at end of milestone)

```
                ┌──────────────────────────── Delivery ─────────────────────────────┐
 Browser ──────►│ uvicorn (--proxy-headers, FORWARDED_ALLOW_IPS)                    │
 (app.js sends  │   └─ FastAPI create_app()  src/kb/api.py                          │
  X-Access-Token│        ├─ security headers middleware                             │
  if configured)│        ├─ /api/ask: rate limit -> token -> validate               │
                │        │     -> await run_in_threadpool(answerer.answer, q)       │
                │        └─ maps AnswerResult -> 200 / 429 (daily_cap) / 503 / 500   │
                │ kb.cli (ingest|status)      kb.evalrun (baseline/final runs)      │
                └────────┬───────────────────────────────┬──────────────────────────┘
                         ▼                               ▼ (no cap wrapper in eval)
                ┌──────────────── Answering + Verification  src/kb/answer.py ────────┐
                │ Answerer.answer: retrieve -> [gate] -> provider.generate -> parse   │
                │ _verify: cited ids retrieved; every quote verified (list per source)│
                │          numbers checked after stripping [S#] markers               │
                └────────┬───────────────────────────────┬──────────────────────────┘
                         ▼                               ▼
                ┌──── Retrieval/Index ────┐   ┌──── Model adapter  src/kb/llm.py ─────┐
                │ retrieve.py, index.py   │   │ CappedProvider(DailyCap) wraps        │
                │ (unchanged semantics)   │   │   Ollama | Anthropic | Fake           │
                └────────┬────────────────┘   │ r.json() ValueError -> ProviderError  │
                         ▼                    └───────────────────────────────────────┘
                ┌──────────────────────── File storage ────────────────────────────┐
                │ data/corpus.json (pydantic-validated)  data/synonyms.json         │
                │ data/index/chunks.jsonl + meta.json  -> COMMITTED, shipped in image│
                │ data/raw/*.pdf  -> local only, never shipped                      │
                │ USAGE_PATH (usage.json, UTC, atomic replace + flock) -> volume     │
                │ eval/results/run-*-baseline.*, run-*-final.*, latest.md            │
                └───────────────────────────────────────────────────────────────────┘
   Derived, built last from final commit:  docs/CASE_STUDY.md, README results,
   docs/knowledge-graph/*.html + study guide, .planning/graphs/ (graphify)
```

### Component Responsibilities (what changes where)

| Change | Lands in (file / function) | Talks to | Affects eval numbers? |
|---|---|---|---|
| Latency split (total vs model-only), correct p95 | `src/kb/evalrun.py` `main()` (time the whole `answerer.answer` call), `summarise()` (model latency only over rows with `input_tokens is not None`; `statistics.quantiles(lat, n=20, method="inclusive")[-1]`) | `answer.AnswerResult.latency_s` | Measurement only |
| Non-JSON provider body no longer kills a run | `src/kb/llm.py` `OllamaProvider.generate` / `AnthropicProvider.generate`: wrap `r.json()` in `except ValueError -> ProviderError("provider_unavailable", ...)`; plus per-question `try/except Exception` in `evalrun.main` loop -> `technical_failure` row | `answer.Answerer.answer` already turns `ProviderError` into `status="error"` | Measurement only |
| Failure-analysis data captured | `answer.py`: add a non-public `debug: dict` on `AnswerResult` (failing source id, rejected quote, missing numbers), excluded from `public()` like `raw_model_text`; `evalrun.classify()` writes `raw_model_text` + `debug` into the JSON rows (not the Markdown) | eval JSON only, never the API | Measurement only (required for failure analysis) |
| Independent yardstick for citations | `evalrun.classify()`: use a strict check (exact normalised substring, no fuzzy) that does **not** call the verifier's `quote_in_text`; also compute `citation_valid` for answered **unanswerable** rows (currently skipped) and add `fabricated_citations` to `summarise()` | `answer.normalise` only | Measurement only |
| Run provenance | `evalrun.main()` meta: git SHA + dirty flag, `meta.json` fingerprint, `CHUNKER_VERSION`, Ollama model digest (`GET /api/tags` or `/api/show`), dataset sha256, thresholds pass/fail block in `render_markdown()` | `ingest`, Ollama HTTP | Measurement only |
| Incremental results / resume | `evalrun.main()`: append each row to `run-<stamp>.jsonl.tmp` as it finishes; `--resume` reads it | filesystem | Protects 40-min runs |
| Single-digit number bypass | `answer.py` `Answerer._verify`: delete the `re.fullmatch(r"\d", m)` filter and strip `\[S\d+\]` from `out.answer` before `numbers()` | — | **Yes** (can only add refusals) |
| Multiple quotes per source | `answer.py` `Citation`: `quote: str` -> `quotes: list[str]` (keep `quote` = first for compat during transition); `_verify` appends instead of dropping; `evalrun.classify` iterates all quotes; `web/app.js` renders a list and highlights each | API JSON contract, UI, eval | Yes (more quotes are verified, none dropped) |
| Fewer `quote_not_in_source` false refusals | `answer.py` `normalise()` / `quote_in_text()` / `verified_quote()`: targeted fixes chosen from baseline failure analysis (ligatures, soft hyphen, line-break hyphenation, unicode quote/dash/degree/multiplication variants, ellipsis splitting into fragments that each must verify) | `evalset.validate_dataset` imports `normalise` | **Yes** |
| Non-blocking `/api/ask` | `api.py` `ask()`: `result = await run_in_threadpool(state["answerer"].answer, question)` (`starlette.concurrency`) | Starlette/anyio thread pool | No |
| Spend cap at model-call time | `llm.py`: new `CappedProvider(inner, cap)` decorator whose `generate()` calls `cap.try_consume()` first and raises `ProviderError("daily_cap", ...)`; built in `api.create_app()` only; `ask()` maps `reason == "daily_cap"` to 429 | `security.DailyCap` | No (eval never wraps) |
| Atomic, UTC daily cap | `security.py` `DailyCap`: `datetime.now(timezone.utc).date()`, tmp file + `os.replace`, `fcntl.flock` on a sidecar lock file; corrupt file -> treat as **cap reached** (fail closed) or log loudly, not silently reset to 0 | filesystem | No |
| Proxy-aware rate limit | uvicorn `--proxy-headers` + `FORWARDED_ALLOW_IPS` set to the host's proxy range in the Dockerfile; optional `TRUSTED_CLIENT_IP_HEADER` setting (e.g. `Fly-Client-IP`) read by a `client_key(request)` helper in `security.py`; `RateLimiter` evicts empty deques | `api.ask` | No |
| Optional access token | `config.Settings.access_token` (`ACCESS_TOKEN`, empty = off); check in `ask()` with `hmac.compare_digest` against `X-Access-Token`; `/api/collection` exposes `auth_required`; `app.js` reads `?key=` once into `sessionStorage` and sends the header | UI, API | No |
| Explicit `.env` loading | `config.py`: turn `_load_dotenv` into public `load_dotenv()` with no import-time call; call it at the top of `api.app_factory`, `cli.main`, `evalrun.main`, `ingest.main` | entry points | No |
| Manifest validation | `ingest.py` `load_corpus()`: pydantic `CorpusManifest` / `Document` / `Section` models (http(s) URL check, required `sha256`, `publisher`, `collection_description`); return the **raw dict** after validating | `api.collection`, `ingest`, `corpus_fingerprint` | No, if fingerprint stays on raw JSON |
| Dead params / logging | `ingest(force)` implement or remove (+ `cli.py`), drop `state["retriever"]`, `best` in `evidence_status`; `logging.basicConfig`/dictConfig in `app_factory`; log `ProviderError.code` + `redact(detail)` | — | No |
| App never ingests in production | `config.Settings.auto_ingest` (`AUTO_INGEST`, default `1` locally, `0` in the image); `create_app()` calls `load_retriever(s, auto_ingest=s.auto_ingest)` | `retrieve.load_retriever` | No |
| Deployment packaging | new `Dockerfile`, `.dockerignore`, host config (`fly.toml` or `render.yaml`) | — | No |
| CI | new `.github/workflows/ci.yml`, `[tool.ruff]` in `pyproject.toml`, badge in `README.md` | — | No |
| Knowledge graph | new `scripts/build_graph.py` (or graphify run), outputs under `docs/knowledge-graph/` and `.planning/graphs/` | reads `src/kb/**`, `data/`, `eval/` | No |

## Recommended Project Structure (additions only)

```
.
├── .github/workflows/ci.yml        # uv sync, ruff check, ruff format --check, pytest (poppler-utils apt for synthetic-PDF tests)
├── Dockerfile                      # python:3.14-slim + uv, no poppler, no PDF
├── .dockerignore                   # excludes data/raw, .venv, eval/results, .planning, docs/*.png
├── fly.toml | render.yaml          # whichever host is chosen in planning
├── data/index/chunks.jsonl         # NOW COMMITTED (348 KB) - un-ignore in .gitignore
├── data/index/meta.json            # NOW COMMITTED (fingerprint, page list, report)
├── eval/results/
│   ├── run-<stamp>-baseline.{json,md}
│   ├── run-<stamp>-final.{json,md}
│   └── latest.md
├── docs/
│   ├── CASE_STUDY.md               # layered write-up, consumes eval/results/*
│   └── knowledge-graph/
│       ├── index.html              # interactive map (self-contained, no CDN)
│       ├── STUDY_GUIDE.md
│       └── graph.json              # nodes/edges + source commit SHA
├── scripts/build_graph.py          # optional: regenerates graph.json/index.html from code
└── .planning/graphs/               # graphify output (queryable)
```

### Structure Rationale

- **Commit `data/index/`:** it is the reproducibility anchor for the eval (questions are validated against exact chunk text), unblocks the 3 skipped real-corpus tests in CI, and is the only corpus artefact the server needs. See "Ship chunks.jsonl, not the PDF" below.
- **Knowledge graph under `docs/`** (human-facing, linked from README) and **graphify under `.planning/graphs/`** (tool-facing), so the portfolio artefact is not mixed with planning state.
- **No new Python subpackages.** Every code change fits an existing module's responsibility; keep the flat `kb` package.

## Architectural Patterns

### Pattern 1: Provider decorator for spend control

**What:** Wrap the real provider in a `CappedProvider` that implements the same `LLMProvider` Protocol and consumes the daily cap inside `generate()`.
**When to use:** Any cost control that must count only real model calls. Retrieval refusals (`no_evidence`, `unknown_identifier`) never reach `generate()`, so they never consume the cap; this is exactly the CONCERNS.md recommendation, without teaching `Answerer` about security.
**Trade-offs:** Provider errors after the cap was consumed still count (an attempt that may have cost money). That is the correct, conservative behaviour for a paid API. Requires one new reason code (`daily_cap`) that the API maps to 429 instead of 503.

```python
class CappedProvider:
    def __init__(self, inner: LLMProvider, cap: DailyCap):
        self.inner, self.cap = inner, cap
        self.name, self.model, self.is_test_double = inner.name, inner.model, inner.is_test_double
    def generate(self, system: str, user: str) -> LLMResult:
        if not self.cap.try_consume():
            raise ProviderError("daily_cap", "The demo has reached its daily question limit. Please try again tomorrow.")
        return self.inner.generate(system, user)
    def cost_usd(self, r): return self.inner.cost_usd(r)
```

Rejected alternative: passing a cap into `Answerer`. It works but couples the core contract to request-abuse policy, and the eval runner would need a "no cap" special case.

### Pattern 2: Threadpool offload, keep providers synchronous

**What:** `await run_in_threadpool(answerer.answer, question)` in `ask()`.
**When to use:** Sync pipeline that is shared with a sync CLI/eval runner.
**Trade-offs:** One-line change; eval and tests stay synchronous; `RateLimiter`/`DailyCap` already use `threading.Lock`, which is correct for threads. The anyio default limiter is 40 threads, far more than a capped demo needs; optionally add an `asyncio.Semaphore(2-4)` around the call so a burst cannot open many parallel Haiku calls. Converting providers to `httpx.AsyncClient` would force an async `Answerer` and an async eval loop for no portfolio benefit. Do not do it.

### Pattern 3: Fixed yardstick, variable system (eval integrity)

**What:** Everything that measures (`evalrun.classify`, `summarise`, `render_markdown`, dataset, committed index) is frozen **before** the baseline. Everything being improved (`answer._verify`, `normalise`, `verified_quote`, `numbers`) changes only **between** baseline and final.
**When to use:** Any before/after claim in the write-up.
**Trade-offs:** Forces measurement work first and delays the baseline by one phase. Without it, the before/after delta mixes "system got better" with "ruler changed", which breaks the project's core value.

Key detail: `evalrun.classify` currently re-checks citations with `answer.quote_in_text`, the same fuzzy function the verifier uses. If the verifier's matching is loosened, the "independent re-check" loosens with it and can never catch a fabrication. Give the eval its own strict check (exact substring after a minimal, frozen normalisation) before the baseline.

### Pattern 4: Pre-built artefacts, no build-time corpus work in production

**What:** The container ships `chunks.jsonl` + `meta.json`; `HybridIndex` (TF-IDF + SVD over 384 chunks) is built in memory at startup, which takes seconds. The app runs with `AUTO_INGEST=0`, so a stale or missing index produces the existing friendly 503 instead of an attempt to run `pdftotext`.
**Trade-offs:** The index must be regenerated and committed when `corpus.json` or `CHUNKER_VERSION` changes. That is rare in this milestone (no corpus growth is in scope), and CI can enforce it (see below). Persisting the vectoriser/SVD with joblib is not worth it at this size.

## Data Flow

### Request Flow (POST /api/ask, after hardening)

```
app.js fetch("/api/ask", {question}, headers: X-Access-Token?)
  -> uvicorn ProxyHeadersMiddleware: request.client.host = real client IP (trusted proxy only)
  -> ask():
       limiter.allow(client_key(request))            -- 429 rate_limited
       token check (if ACCESS_TOKEN set)              -- 401 unauthorized
       validate_question()                            -- 400 invalid_input
       startup/provider setup errors                  -- 503
       await run_in_threadpool(answerer.answer, q)    -- event loop stays free
         Retriever.retrieve -> refusal? return (cap NOT consumed)
         CappedProvider.generate -> cap.try_consume() -- ProviderError("daily_cap")
           inner.generate (httpx, sync, in worker thread)
         parse_model_json -> _verify (all quotes, numbers sans [S#])
  -> map: answered/refused 200 | reason daily_cap 429 | other error 503
  -> log status/reason/q_hash/ms (logging now configured)
```

### Eval Flow (after measurement fixes)

```
evalrun.main
  load_dotenv(); Settings.from_env(); load_chunks (committed index)
  validate_dataset (uses answer.normalise -- frozen for baseline)
  meta: git sha/dirty, index fingerprint, CHUNKER_VERSION, model digest, dataset sha
  for q in questions:
      t0; try: res = answerer.answer(q) except Exception -> technical_failure row
      row = classify(rec, res, chunk_text)  # strict independent citation check, raw_model_text + debug
      append row to run-<stamp>.jsonl.tmp   # survives a crash at question 37
  summarise: total latency (all rows), model latency (rows that reached the model), proper p95,
             fabricated_citations (answerable + unanswerable), threshold pass/fail
  write run-<stamp>-<tag>.{json,md}; latest.md only for full real runs
```

### Key Data Flows

1. **Corpus -> runtime:** `data/raw/*.pdf` -> `kb.cli ingest` (local machine only, needs poppler) -> `data/index/chunks.jsonl` + `meta.json` (committed) -> Docker image -> `load_retriever(auto_ingest=False)` -> `HybridIndex` in RAM. Citation links point at the USDA `download_url#page=N` (`answer.source_link`), so users never need our copy of the PDF.
2. **Eval -> write-up:** `eval/results/run-*-baseline.json` and `run-*-final.json` (committed) -> failure-analysis tables and before/after numbers -> `README.md` (`RESULTS_PLACEHOLDER`) and `docs/CASE_STUDY.md`. Numbers are copied from the committed JSON, never typed by hand; ideally a tiny script renders the README table from `latest.md`.
3. **Code -> knowledge graph:** final commit -> graphify (tree-sitter AST, local) + curated node list (~30-50 key functions) -> `docs/knowledge-graph/graph.json` stamped with the source commit SHA -> `index.html` + `STUDY_GUIDE.md`. Sync rule: the graph records the SHA it was built from; regenerating is one documented command; a CI check (optional) warns if any `src/kb/*.py` changed after the stamped SHA.
4. **Spend control:** request -> rate limiter (per real IP) -> token -> retrieval gate (free) -> `CappedProvider` (counts paid calls only) -> `usage.json` on a persistent volume. Backstop outside the app: a provider-side monthly spend limit on the Anthropic account/workspace.

## Should the deployed app ship pre-built chunks.jsonl rather than the PDF?

**Yes. Ship `data/index/chunks.jsonl` + `data/index/meta.json` (about 357 KB together), never the 104 MB PDF.** Verified in code:

- `index_is_current()` (`src/kb/ingest.py:311`) only needs `meta.json`, `chunks.jsonl` and `corpus.json`; the fingerprint is `sha256(corpus.json + CHUNKER_VERSION)` and never touches the PDF. So a container with the index and manifest but no PDF passes the freshness check, and `load_retriever` never calls `ingest()`.
- Nothing at serve time reads the PDF: passages come from chunk text and links go to the publisher's URL.
- The image then needs no `poppler-utils`, startup is fast, and there is no 104 MB layer.
- Pinning the chunk text in git removes the drift risk from `pdftotext` versions (CONCERNS.md: the fingerprint does not track the poppler version). This matters more for the eval than for deployment: `eval/questions.json` support quotes are validated against exact chunk text.
- Licence: `corpus.json` records the source as a US federal government work, public domain in the US. Redistributing extracted text is consistent with that; keep `docs/SOURCES.md` attribution and the manifest's caveat about third-party figures (text-only chunks do not include figures).

Required follow-ups: remove `data/index/` from `.gitignore`; add a CI test that **fails** (not skips) when `CI=true` and `index_is_current()` is false, so a `corpus.json` or `CHUNKER_VERSION` change without a re-ingest is caught; set `AUTO_INGEST=0` in the image.

## Suggested Build Order

Dependencies: measurement fixed -> baseline -> analysis -> verifier fixes -> final -> write-up; hardening -> deploy; all code -> knowledge graph. The API/security track does not touch the pipeline modules that decide eval outcomes (`answer.py`, `retrieve.py`, `index.py`, `ingest.py` chunk output), so it can run alongside the eval track. Record the git SHA in every run so this is provable.

| # | Phase | Depends on | Why here |
|---|---|---|---|
| 1 | **Foundations: CI + lint + committed index.** `ruff` config, one formatting-only commit, `.github/workflows/ci.yml` (uv, poppler-utils, pytest, ruff), un-ignore and commit `data/index/`, CI "index must be current" test | — | Formatting churn lands before any behaviour diff, so later verifier diffs stay readable. CI then guards every later phase, including the verifier regression tests. Committing the index pins the chunks that baseline and final are both measured against. |
| 2 | **Eval measurement fixes.** `evalrun.py` latency/p95/per-question isolation/incremental write/provenance/threshold block/strict independent citation check/fabricated-citation count; `llm.py` `r.json()` guard; `AnswerResult.debug` + `raw_model_text` in eval JSON; `evalrun.main` end-to-end test with `FakeProvider` | 1 | The ruler must be fixed before anything is measured. The debug capture is what makes the failure analysis possible. |
| 3 | **Baseline run + failure analysis.** Full 40 questions on `qwen2.5:3b` in the background (~40-45 min), commit `run-*-baseline.*`, write a failure table grouped by reason (`quote_not_in_source`, `unknown_identifier`, `no_evidence`, `model_declined`, `unsupported_numbers`) with the actual rejected quotes | 2 | Honest "before". The analysis decides which normalisation fixes are justified. |
| 3b | *(parallel with 3)* **Config + hygiene.** Explicit `load_dotenv()`, pydantic manifest validation (fingerprint still on raw JSON), dead params, logging config, `AUTO_INGEST` setting | 1 | Behaviour-neutral for eval; productive work while the CPU is busy. Do not commit edits to `answer.py`/`retrieve.py`/`index.py` while the baseline runs, so the recorded SHA describes the measured code. |
| 4 | **Verifier fixes.** Single-digit bypass (test first), quotes list per source (API + UI + eval), targeted `normalise`/`verified_quote` fixes, each paired with a fabricated-quote/number regression test. Gate/identifier-regex tweaks only if the analysis shows them, with tests in `test_retrieval.py` | 3 | Changes must be motivated by baseline evidence and must not move the yardstick from phase 2. |
| 5 | **Final run + comparison.** Same model digest, same index, same dataset; commit `run-*-final.*`, `latest.md`; check thresholds (0 fabricated, >= 8/10 refused, <= 35% false refusals). If thresholds fail, loop back to 4 once, and report honestly | 4 | Produces the "after" numbers. |
| 6 | **API hardening.** `run_in_threadpool` (+ concurrency test with a slow `FakeProvider`), `CappedProvider` + 429 mapping, UTC/atomic/flock `DailyCap`, `client_key` + limiter eviction, `ACCESS_TOKEN` (API + `app.js` + `/api/collection.auth_required`) | 1, 3b | Prerequisite for any public deployment. Independent of eval; can start in parallel with 4/5 if capacity allows. |
| 7 | **Deployment packaging + live demo.** `Dockerfile` (no PDF, no poppler, `AUTO_INGEST=0`, `--proxy-headers`, `FORWARDED_ALLOW_IPS`), `.dockerignore`, host config, persistent volume for `USAGE_PATH`, Anthropic key as a host secret, provider-side spend limit, smoke test against Haiku | 6, 1 (committed index) | Hardening before exposure. |
| 8 | **Write-up.** README placeholders from committed results, `LIMITS`, `docs/CASE_STUDY.md` (TL;DR, before/after, failure analysis, methodology, "eval = qwen2.5:3b local, demo = Haiku"), demo URL, CI badge | 5, 7 | Needs final numbers and the live URL. |
| 9 | **Knowledge graph.** graphify over final code -> `.planning/graphs/`; curated interactive `docs/knowledge-graph/index.html`; `STUDY_GUIDE.md`; all stamped with the source SHA | All code phases (1-7); ideally after 8 so docs links are final | Must reflect final code; any later code change makes it stale. |

**Critical path:** 1 -> 2 -> 3 -> 4 -> 5 -> 8 -> 9. Most of the wall-clock time goes to the two ~45-minute CPU runs; the 3b and 6 tracks fill that time.

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| Portfolio demo (tens of visitors/day) | Single uvicorn worker, threadpool offload, per-IP limiter in memory, file-based cap on a volume, token optional. This is the target. |
| Hundreds/day | Same, but the cap is the real limit; consider a small semaphore on concurrent model calls and a cost-based cap (sum of `cost_usd`) instead of a request count. |
| Multi-worker / replicas | Out of scope (PROJECT.md). Would need a shared limiter/cap store (Redis or SQLite with WAL); the file+flock cap is correct across workers on one host only. |

### Scaling Priorities

1. **First bottleneck:** event-loop blocking (fixed in phase 6). Before the fix, one slow call freezes `/api/health` and static files.
2. **Second bottleneck:** cap exhaustion by retrieval-refused junk (fixed by `CappedProvider`), then the cap file being reset on redeploy if it is not on a volume.

## Anti-Patterns

### Anti-Pattern 1: Moving the ruler between baseline and final

**What people do:** Fix `classify()`/`summarise()` or re-ingest after the baseline, then compare.
**Why it's wrong:** The before/after delta is no longer attributable to the verifier work; the case study's central claim becomes unprovable.
**Do this instead:** Phase 2 freezes measurement; runs record git SHA, index fingerprint and model digest; the case study states both SHAs.

### Anti-Pattern 2: Loosening `quote_in_text` and letting eval reuse it

**What people do:** Lower the 0.92 ratio or the 12-char floor to cut false refusals.
**Why it's wrong:** Fabricated quotes start passing, and the eval's "independent" check (same function today) cannot notice.
**Do this instead:** Fix normalisation of specific, observed PDF artefacts; keep thresholds; add a fabricated near-miss test for every relaxation; strict separate check in eval.

### Anti-Pattern 3: Pydantic manifest that rewrites the dict

**What people do:** `return CorpusManifest.model_validate(raw).model_dump()` from `load_corpus`.
**Why it's wrong:** `corpus_fingerprint()` hashes `json.dumps(load_corpus(...))`. Added defaults or reordered keys change the fingerprint, the committed index looks stale, CI fails and (locally) the app re-ingests.
**Do this instead:** Validate, then return the original dict, or compute the fingerprint from the raw file bytes. Add a test asserting the fingerprint of the committed manifest is unchanged.

### Anti-Pattern 4: Charging the cap in the handler

**What people do:** Keep `cap.try_consume()` in `ask()` before `answer()`.
**Why it's wrong:** Free refusals burn the paid budget; an attacker exhausts the 200/day cap without spending your money but denying service.
**Do this instead:** `CappedProvider` (Pattern 1).

### Anti-Pattern 5: Trusting `X-Forwarded-For` from anyone

**What people do:** Read the first `X-Forwarded-For` entry directly, or set `FORWARDED_ALLOW_IPS=*` on a host where the app port is publicly reachable.
**Why it's wrong:** Clients can spoof the header and get a fresh rate-limit bucket per request.
**Do this instead:** Trust proxy headers only from the platform proxy (uvicorn `--forwarded-allow-ips`; `*` is acceptable only when the container is reachable exclusively through the platform proxy), or read the platform's own header (Fly sets `Fly-Client-IP`) via a setting.

### Anti-Pattern 6: Building the knowledge graph before the code is final

**What people do:** Generate the graph early "to help with the work".
**Why it's wrong:** Verifier and API changes rename and add functions (`CappedProvider`, `client_key`, `quotes`), so the study guide describes code that no longer exists, and that is a bad look in an interview.
**Do this instead:** Phase 9, stamped with the source SHA.

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| Ollama (eval) | sync httpx `POST /api/chat`, `temperature: 0`, `format: json` | Record the model digest in eval meta; `qwen2.5:3b` tags can be re-pushed. No `seed` is set; temperature 0 is near-deterministic on CPU but not guaranteed. Consider adding `seed` before the baseline so baseline and final use identical options. |
| Anthropic (demo) | sync httpx Messages API, wrapped in `CappedProvider` | Key via host secret, never in the image. Set an account/workspace spend limit as a backstop. `anthropic-version` header is hard-coded. |
| Hosting proxy (Fly.io / Render) | uvicorn `--proxy-headers --forwarded-allow-ips` | Fly sets `Fly-Client-IP` and appends to `X-Forwarded-For`. The rightmost XFF entry is the app's own IP. Ephemeral root filesystem means `usage.json` needs a volume. |
| GitHub Actions | `astral-sh/setup-uv`, `apt-get install poppler-utils`, `uv run pytest`, `uv run ruff check/format --check` | Synthetic-PDF ingest tests in `tests/conftest.py` need `pdftotext`. Python 3.14 is required by `pyproject.toml`. |
| graphify (`graphifyy` on PyPI) | local CLI/skill, tree-sitter AST for code | Code stays local; docs/images are sent to the Claude API for semantic extraction. Run it on `src/` only if that is a concern. Output `graphify-out/graph.html`; copy or point output to `.planning/graphs/`. Flags vary by version (LOW confidence). |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| `api` -> `answer` | direct call, now via `run_in_threadpool` | `AnswerResult.public()` remains the only thing serialised; the new `debug` field must be excluded like `raw_model_text`. |
| `answer` -> `llm` | `LLMProvider` Protocol | `CappedProvider` slots in here with no change to `Answerer`. New reason `daily_cap` -> API 429. |
| `api` -> `security` | `RateLimiter`, `DailyCap`, `client_key`, token compare | `DailyCap` is now owned by `CappedProvider` (constructed in `create_app`). |
| `evalrun` -> `answer` | imports `Answerer`, `normalise`; must **stop** importing `quote_in_text` for the independent check | Keeps the measuring function separate from the measured one. |
| `evalset` -> `answer.normalise` | import | A `normalise` change in phase 4 also changes dataset validation. Re-run `test_dataset_fully_valid_against_real_index` (now active in CI thanks to the committed index). |
| API JSON -> `web/app.js` | `citations[].quote` -> `citations[].quotes[]` | Change both in the same commit; `highlight()` must loop over quotes; keep `textContent`-only rendering. |
| `config` -> everyone | `Settings` dataclass | New fields: `access_token`, `auto_ingest`, `trusted_client_ip_header` (optional). Never read `os.environ` in feature code. |

## Sources

- Codebase read directly: `src/kb/answer.py`, `api.py`, `security.py`, `retrieve.py`, `ingest.py` (`index_is_current`, `corpus_fingerprint`), `evalrun.py`, `config.py`, `cli.py`, `llm.py`, `tests/test_evalset.py`, `.gitignore`, `data/corpus.json`, `data/index/meta.json` (HIGH)
- `.planning/PROJECT.md`, `.planning/codebase/ARCHITECTURE.md`, `STRUCTURE.md`, `CONCERNS.md` (HIGH)
- uvicorn settings, `--proxy-headers` / `--forwarded-allow-ips` / `FORWARDED_ALLOW_IPS`: https://github.com/encode/uvicorn/blob/master/docs/settings.md (MEDIUM; official docs, not tested here)
- Fly.io request headers (`Fly-Client-IP`, `X-Forwarded-For`): https://docs.fly.io/networking/request-headers (MEDIUM)
- graphify: https://github.com/safishamsi/graphify, https://pypi.org/project/graphifyy/ (LOW; third-party, version-dependent)
- Starlette `run_in_threadpool` (`starlette.concurrency`): established API, from training data (MEDIUM)

---
*Architecture research for: cited-answer RAG portfolio finish milestone (Sourcebook)*
*Researched: 2026-12-11*
