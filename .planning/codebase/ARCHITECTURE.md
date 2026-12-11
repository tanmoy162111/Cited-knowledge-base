<!-- refreshed: 2026-12-11 -->
# Architecture

**Analysis Date:** 2026-12-11

## System Overview

The project ("Sourcebook") is a single-process Python prototype: an offline ingestion pipeline turns a checksummed PDF into page-aware chunks on disk, and a FastAPI app loads those chunks into an in-memory hybrid index. The app answers questions only from retrieved text and checks every citation in code. There is no database, no vector store and no background worker.

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                           Entry Points                                   │
├──────────────────────┬──────────────────────┬───────────────────────────┤
│  HTTP API + UI        │  CLI (ingest/status) │  Evaluation runner        │
│  `src/kb/api.py`      │  `src/kb/cli.py`     │  `src/kb/evalrun.py`      │
│  `src/kb/web/*`       │                      │  `src/kb/evalset.py`      │
└──────────┬───────────┴──────────┬───────────┴─────────────┬─────────────┘
           │ security gate        │                         │
           │ `src/kb/security.py` │                         │
           ▼                      │                         ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  Answering (orchestration + verification)   `src/kb/answer.py`           │
│  Answerer.answer() -> retrieve -> prompt -> provider -> parse -> verify   │
└──────────┬──────────────────────────────────────────────┬────────────────┘
           ▼                                              ▼
┌─────────────────────────────────────┐   ┌────────────────────────────────┐
│ Retrieval + evidence gate           │   │ Model adapter (Protocol)        │
│ `src/kb/retrieve.py`                │   │ `src/kb/llm.py`                 │
│ HybridIndex (BM25 + LSA + RRF)      │   │ Ollama | Anthropic | Fake       │
│ `src/kb/index.py`                   │   │ (httpx, no SDKs)                │
└──────────┬──────────────────────────┘   └────────────────────────────────┘
           ▼
┌──────────────────────────────────────────────────────────────────────────┐
│ Ingestion   `src/kb/ingest.py`  (pdftotext subprocess -> chunks)          │
└──────────┬───────────────────────────────────────────────────────────────┘
           ▼
┌──────────────────────────────────────────────────────────────────────────┐
│ File-based storage                                                        │
│ `data/corpus.json` (manifest)  `data/synonyms.json`  `data/raw/*.pdf`      │
│ `data/index/chunks.jsonl` + `data/index/meta.json` (generated)             │
│ `data/usage.json` (daily cap counter)  `eval/results/` (eval output)       │
└──────────────────────────────────────────────────────────────────────────┘
```

All runtime settings flow through `Settings.from_env()` in `src/kb/config.py`.

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| Settings | Frozen dataclass built from env vars; minimal `.env` loader runs at import time | `src/kb/config.py` |
| Ingestion | Manifest validation, checksum, `pdftotext` extraction, header/footer cleanup, TOC-based headings, chunking (<= 900 chars, never across pages), page-label verification, atomic index write, fingerprint staleness check | `src/kb/ingest.py` |
| Hybrid index | Tokenizer/stemmer, BM25, TF-IDF + TruncatedSVD (LSA), synonym query expansion, unknown-identifier detection, reciprocal-rank fusion | `src/kb/index.py` |
| Retriever | Runs search, applies pre-model evidence gate (`MIN_BM25_NORM`, `MIN_SEMANTIC`, coverage >= 0.34), auto-rebuilds stale index | `src/kb/retrieve.py` |
| Model adapter | `LLMProvider` Protocol, `OllamaProvider`, `AnthropicProvider`, `FakeProvider` (test double), `make_provider()` factory, `ProviderError` | `src/kb/llm.py` |
| Answerer | System prompt, prompt construction with escaped `<source>`/`<question>` tags, JSON parsing via pydantic, citation/quote/number verification, refusal vs. error classification | `src/kb/answer.py` |
| Security controls | Question validation, in-memory sliding-window rate limiter, persisted daily cap, secret redaction for logs | `src/kb/security.py` |
| HTTP app | FastAPI factory, security headers middleware, `/api/health`, `/api/collection`, `/api/ask`, static UI | `src/kb/api.py` |
| Web UI | Vanilla JS single page; renders answers, citations, refusals using `textContent` only | `src/kb/web/index.html`, `src/kb/web/app.js`, `src/kb/web/styles.css` |
| CLI | `ingest` and `status` commands | `src/kb/cli.py` |
| Evaluation | Dataset validation against the real index (40 questions: 30 answerable / 10 unanswerable), runner, outcome classification, Markdown/JSON reports | `src/kb/evalset.py`, `src/kb/evalrun.py` |

## Pattern Overview

**Overall:** Layered retrieval-augmented generation (RAG) pipeline with a "model proposes, code verifies" contract, packaged as a flat Python module set under one package (`kb`).

**Key Characteristics:**
- Flat package, one module per pipeline stage; dependencies point strictly downward (api -> answer -> retrieve -> index -> ingest -> config).
- Dependency injection by constructor: `Answerer(retriever, provider, docs)`, `Retriever(index, top_k)`, `create_app(settings, answerer)`. Tests inject `FakeProvider` and tmp-path `Settings`.
- Results are typed dataclasses with explicit `status`/`reason` strings rather than exceptions crossing layer boundaries (`Retrieval`, `AnswerResult`, `IngestReport`).
- Everything is in memory and file-backed; index rebuild is triggered by a fingerprint of the manifest plus `CHUNKER_VERSION`.
- Providers are called with plain `httpx` — no vendor SDKs; retrieval never imports a provider.

## Layers

**Configuration:**
- Purpose: Single source of runtime settings and project root path.
- Location: `src/kb/config.py`
- Contains: `ROOT`, `_load_dotenv()`, `Settings` frozen dataclass, `Settings.from_env()`.
- Depends on: stdlib only.
- Used by: every other module.

**Ingestion / Storage:**
- Purpose: Convert source PDFs into citation-ready `Chunk` records persisted as JSONL.
- Location: `src/kb/ingest.py`
- Contains: `Chunk`, `IngestReport`, `IngestError`, `ingest()`, `load_chunks()`, `index_is_current()`, `corpus_fingerprint()`, `write_index_files()`.
- Depends on: `config`, external `pdftotext` binary (poppler-utils).
- Used by: `index`, `retrieve`, `cli`, `api`, `evalset`, `evalrun`.

**Search:**
- Purpose: Rank chunks for a query.
- Location: `src/kb/index.py`
- Contains: `tokenize()`, `stem()`, `load_synonyms()`, `Hit`, `HybridIndex`.
- Depends on: `ingest.Chunk`, numpy, scikit-learn.
- Used by: `retrieve`.

**Retrieval + Evidence Gate:**
- Purpose: Decide whether there is enough evidence to call a model at all.
- Location: `src/kb/retrieve.py`
- Contains: `Retrieval`, `evidence_status()`, `Retriever`, `load_retriever()`.
- Depends on: `index`, `ingest`, `config`.
- Used by: `answer`, `api`, `evalrun`.

**Model Adapter:**
- Purpose: Uniform `generate(system, user) -> LLMResult` and `cost_usd()` across providers.
- Location: `src/kb/llm.py`
- Depends on: `config`, httpx.
- Used by: `answer`, `api`, `evalrun`.

**Answering / Verification:**
- Purpose: Orchestrate retrieve -> generate -> verify; produce `AnswerResult`.
- Location: `src/kb/answer.py`
- Depends on: `retrieve`, `llm`, pydantic.
- Used by: `api`, `evalrun`, `evalset` (imports `normalise`).

**Delivery:**
- Purpose: Expose the pipeline over HTTP, CLI and the evaluation harness.
- Location: `src/kb/api.py`, `src/kb/security.py`, `src/kb/web/`, `src/kb/cli.py`, `src/kb/evalrun.py`
- Depends on: all lower layers.
- Used by: users, uvicorn, tests.

## Data Flow

### Primary Request Path (POST /api/ask)

1. Browser submits `{question}` via `fetch("/api/ask")` (`src/kb/web/app.js`, ~line 160).
2. `ask()` handler validates input with `validate_question()` -> 400 on `InvalidQuestion` (`src/kb/api.py:91`, `src/kb/security.py:20`).
3. Startup/provider errors short-circuit to 503; `RateLimiter.allow()` and `DailyCap.try_consume()` enforce limits -> 429 (`src/kb/api.py:104-113`, `src/kb/security.py:44`, `src/kb/security.py:69`).
4. `Answerer.answer()` calls `Retriever.retrieve()` (`src/kb/answer.py:160`, `src/kb/retrieve.py:39`).
5. Retriever checks for unknown identifiers (`HybridIndex.has_unknown_identifier`, `src/kb/index.py:101`), runs `HybridIndex.search()` (BM25 + LSA fused by RRF with k=60, `src/kb/index.py:129`), then `evidence_status()` (`src/kb/retrieve.py:26`). Weak evidence or unknown codes -> refusal with no model call.
6. `build_user_prompt()` wraps hits in `<source id="S1"...>` tags and the question in `<question>` tags, escaping tag injection (`src/kb/answer.py:136`).
7. `provider.generate(SYSTEM_PROMPT, prompt)` (`src/kb/llm.py:48` / `:84` / `:135`). `ProviderError` -> `status="error"`.
8. `parse_model_json()` extracts and validates JSON with pydantic `_ModelOut` (`src/kb/answer.py:121`). Unparseable -> `error/model_output_invalid`; `answerable=false` -> `refused/model_declined`.
9. `Answerer._verify()` (`src/kb/answer.py:183`): each cited `S#` must be a retrieved hit; quotes must match the page's retrieved text (`verified_quote()`, fuzzy >= 92%); every number in the answer must appear in cited evidence; `[S#]` markers are renumbered to `[1]..[n]`. Any failure -> `refused` with a specific reason.
10. API logs status/reason/hashed question (never raw text), returns `AnswerResult.public()` (excludes `raw_model_text`) with 200, or 503 when `status == "error"` (`src/kb/api.py:115-122`).

### Ingestion Flow (`python -m kb.cli ingest` or auto on startup)

1. `load_corpus()` validates `data/corpus.json` required keys (`src/kb/ingest.py:60`).
2. Per document: suffix, existence, size (<= 200 MB) and SHA-256 checks against manifest (`src/kb/ingest.py:224-240`).
3. Per section: `extract_page_texts()` runs `pdftotext -f -l` and splits on form feed; page count must match (`src/kb/ingest.py:85`).
4. `parse_toc()` builds heading vocabulary from the chapter's "Contents" list (`src/kb/ingest.py:128`).
5. Each page's computed label (`page_label()`, e.g. `13–2`) must be printed on the page, otherwise error (`src/kb/ingest.py:254-257`).
6. `chunk_page()` cleans noise lines, tracks headings, skips reference lists, splits to <= `MAX_CHUNK_CHARS` (`src/kb/ingest.py:169`). Chunk id format: `{doc_id}:{page_label}:{idx}`.
7. Duplicates on the same page are dropped; any error raises `IngestError` and nothing is written.
8. `write_index_files()` writes `data/index/chunks.jsonl` atomically (tmp + replace) and `meta.json` with fingerprint, report and page list (`src/kb/ingest.py:295`).

### App Startup Flow

1. `uvicorn --factory kb.api:app_factory` -> `create_app()` (`src/kb/api.py:137`, `:40`).
2. `load_retriever()` rebuilds the index if `index_is_current()` is false, loads chunks and `synonyms.json` (sibling of the corpus manifest), builds `HybridIndex` (`src/kb/retrieve.py:50`).
3. `make_provider()` builds the provider; `IngestError`/`ProviderError` are captured in a `state` dict and surfaced as `setup_problem` / 503 instead of crashing.

### Evaluation Flow

1. `python -m kb.evalrun` loads chunks and `eval/questions.json`, validates with `validate_dataset()` (`src/kb/evalset.py`).
2. Refuses `FakeProvider` without `--allow-test-double` and paid Anthropic runs without `--yes`.
3. Runs each question through the same `Answerer`, classifies with `classify()` (technical failures never count as refusals), summarises, writes `eval/results/run-<stamp>.{json,md}` and `latest.md` for full real runs.

**State Management:**
- Process-level state lives in closures inside `create_app()`: a `state` dict (`answerer`, `startup_error`, `provider_error`, `retriever`), one `RateLimiter`, one `DailyCap`, the loaded corpus.
- `RateLimiter` is in-memory per process (thread lock); `DailyCap` persists to `data/usage.json` (thread lock, not process-safe).
- The index is immutable after construction; no per-request mutable state besides limiter/cap.

## Key Abstractions

**Chunk:**
- Purpose: Unit of evidence with full citation metadata (doc id/title, printed page label, PDF page, section, text).
- Examples: `src/kb/ingest.py:35`, serialized in `data/index/chunks.jsonl`.
- Pattern: plain `@dataclass`, round-tripped via `asdict()` / `Chunk(**json)`.

**Hit / Retrieval:**
- Purpose: Scored search result (`score`, `bm25`, `bm25_norm`, `coverage`, `semantic`, `methods`) and retrieval outcome (`status`: `ok` | `no_evidence` | `unknown_identifier`).
- Examples: `src/kb/index.py:56`, `src/kb/retrieve.py:19`.

**LLMProvider (Protocol):**
- Purpose: Swappable model backend with `name`, `model`, `is_test_double`, `generate()`, `cost_usd()`.
- Examples: `OllamaProvider`, `AnthropicProvider`, `FakeProvider` in `src/kb/llm.py`.
- Pattern: structural typing (`typing.Protocol`) + factory `make_provider(settings)`.

**AnswerResult / Citation:**
- Purpose: Final outcome contract shared by API, UI and evaluation. `status` is `answered` | `refused` | `error`; `reason` is a machine code (`verified`, `no_evidence`, `unknown_identifier`, `model_declined`, `missing_citation`, `invalid_citation`, `quote_not_in_source`, `unsupported_numbers`, `model_output_invalid`, provider codes).
- Examples: `src/kb/answer.py:42`, `src/kb/answer.py:56`.
- Pattern: dataclass with `public()` serializer that strips `raw_model_text`.

**ProviderError / IngestError / InvalidQuestion:**
- Purpose: Domain exceptions carrying safe user-facing messages; `ProviderError` has `code`, `message`, and log-only `detail`.
- Examples: `src/kb/llm.py:13`, `src/kb/ingest.py:30`, `src/kb/security.py:16`.

## Entry Points

**Web server:**
- Location: `src/kb/api.py` (`app_factory()`)
- Triggers: `PYTHONPATH=src uv run uvicorn --factory kb.api:app_factory --port 8123`
- Responsibilities: Build index/provider, serve `/` (`web/index.html`), `/static/*`, `/api/health`, `/api/collection`, `/api/ask`. OpenAPI/docs are disabled.

**CLI:**
- Location: `src/kb/cli.py` (`main()`)
- Triggers: `PYTHONPATH=src uv run python -m kb.cli ingest|status`
- Responsibilities: Force ingestion and print report; report index freshness.

**Evaluation:**
- Location: `src/kb/evalrun.py` (`main()`)
- Triggers: `PYTHONPATH=src uv run python -m kb.evalrun [--limit N] [--allow-test-double] [--yes] [--tag T]`
- Responsibilities: Validate dataset, run pipeline, write reports to `eval/results/`.

**Ingest module (secondary):**
- Location: `src/kb/ingest.py` (`main()`), `python -m kb.ingest`.

## Architectural Constraints

- **Threading:** FastAPI/uvicorn; `/api/ask` is `async` but calls the synchronous `Answerer.answer()` (blocking httpx) directly on the event loop, so one slow model call blocks other requests in the worker. `RateLimiter` and `DailyCap` use `threading.Lock`.
- **Global state:** `src/kb/config.py` mutates `os.environ` at import (`_load_dotenv(ROOT / ".env")`, `setdefault` only). `ROOT` is derived from the file location (`parents[2]`). Per-app state is closure-scoped inside `create_app()`.
- **Circular imports:** None. `evalset` imports `answer.normalise`; `answer` does not import `evalset`.
- **External binary:** Ingestion requires `pdftotext` on `PATH`.
- **Single-process limits:** Rate limiter is per-process memory; daily cap file is not safe across multiple workers.
- **Index in memory:** The whole corpus (384 chunks) and LSA matrices are held in RAM; BM25 scoring is a Python loop over all chunks per term.
- **Import path:** Package is not installed; run with `PYTHONPATH=src` (pytest sets `pythonpath = ["src"]` in `pyproject.toml`).

## Anti-Patterns

### Calling a provider or SDK from retrieval/index code

**What happens:** Mixing model calls into search would bypass the evidence gate.
**Why it's wrong:** `src/kb/llm.py` header states retrieval never imports a provider; the gate in `src/kb/retrieve.py` must run before any model call so weak queries cost nothing.
**Do this instead:** Keep model calls inside `Answerer.answer()` (`src/kb/answer.py:160`) and add providers only as new classes in `src/kb/llm.py` registered in `make_provider()`.

### Trusting model output without verification

**What happens:** Returning the model's `answer` text directly.
**Why it's wrong:** The core product promise is that every shown claim is backed by a quote found in retrieved text.
**Do this instead:** Route every answer through `Answerer._verify()` (`src/kb/answer.py:183`); new checks should return `withheld(reason, why)` with a new reason code.

### Treating technical failures as refusals

**What happens:** Mapping a provider timeout or bad JSON to `status="refused"`.
**Why it's wrong:** Evaluation (`src/kb/evalrun.py` `classify()`) and the UI rely on `error` vs `refused` being distinct.
**Do this instead:** Raise/return `ProviderError` codes and produce `AnswerResult("error", ...)`; the API maps `error` to HTTP 503.

### Inserting server text as HTML in the UI

**What happens:** Using `innerHTML` with answer/quote/passage text.
**Why it's wrong:** Document text and model output are untrusted; CSP forbids inline scripts.
**Do this instead:** Use the `el()` helper with `text:` (textContent) in `src/kb/web/app.js`.

### Reading `os.environ` directly in feature code

**What happens:** Ad-hoc env lookups scattered across modules.
**Why it's wrong:** Tests replace `Settings` with `dataclasses.replace(...)` (`tests/conftest.py`); direct env reads bypass that.
**Do this instead:** Add a field to `Settings` in `src/kb/config.py` and pass `Settings` through.

## Error Handling

**Strategy:** Fail loudly at ingestion (all-or-nothing), degrade gracefully at serving (setup message instead of crash), and always distinguish refusal from error.

**Patterns:**
- Ingestion accumulates messages in `IngestReport.errors` then raises a single `IngestError`; no index files are written on failure (`src/kb/ingest.py:217-286`).
- Providers translate `httpx` timeouts/HTTP errors into `ProviderError(code, message, detail)`; `detail` never includes secrets (Anthropic uses `type(exc).__name__` only).
- `create_app()` catches `IngestError`/`ProviderError` at startup and stores them in `state`; `/api/ask` returns 503 with a friendly message.
- `/api/ask` wraps `answer()` in a broad `except Exception` that logs only the exception type; a global `exception_handler(Exception)` logs `redact(str(exc))`.
- HTTP status mapping: 400 invalid input, 429 rate/daily cap, 503 provider/index problems or `status="error"`, 500 internal error, 200 for both answers and refusals.

## Cross-Cutting Concerns

**Logging:** stdlib `logging.getLogger("kb")` in `src/kb/api.py`; logs status, reason, question length and a 10-char SHA-256 prefix of the question — never raw questions or secrets. `redact()` in `src/kb/security.py` scrubs key-like strings.
**Validation:** `validate_question()` strips control characters, collapses whitespace, enforces 3..`MAX_QUESTION_CHARS`; pydantic `_ModelOut` validates model JSON; `load_corpus()` validates manifest keys; `validate_dataset()` validates eval data.
**Authentication:** None (public demo prototype). Abuse controls are rate limit per client IP + persisted daily cap. Security headers (CSP, nosniff, no-referrer, DENY framing) added by middleware in `src/kb/api.py`.
**Prompt injection:** Untrusted text is wrapped in `<source>`/`<question>` tags with closing-tag escaping (`_escape()`, `src/kb/answer.py:132`), and the system prompt declares that content untrusted; verification in code is the final defence.

---

*Architecture analysis: 2026-12-11*
