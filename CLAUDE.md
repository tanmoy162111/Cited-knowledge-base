<!-- GSD:project-start source:PROJECT.md -->
## Project

**Sourcebook — Cited-Answer Knowledge Assistant**

Sourcebook is a portfolio prototype that answers questions only from a defined set of real documents (currently three chapters of the USDA Forest Service *Wood Handbook*, FPL-GTR-282). Every answer carries citations that are checked in code, and the assistant refuses when the documents do not establish the answer. This milestone turns it from a working prototype into a **finished portfolio piece**: real, measured evaluation numbers, an honest layered case study, a hardened live demo, and a codebase knowledge graph the author can use to explain the whole system in interviews.

**Core Value:** Every published claim about the system is backed by a real, reproducible measurement — answers are grounded and verified, and the numbers in the write-up are real.

### Constraints

- **Eval model**: local `qwen2.5:3b` via Ollama — free and reproducible by anyone cloning the repo
- **Demo model**: Anthropic Haiku — CPU Ollama hosting too slow; spend must be capped and access controlled
- **Honesty**: never loosen verification thresholds without a fabricated-quote/number regression test; report baseline even if poor
- **Hardware**: CPU-only, ~1 min per question locally
- **Tech stack**: Python (uv), FastAPI, httpx, scikit-learn; no new heavy infra
<!-- GSD:project-end -->

<!-- GSD:stack-start source:codebase/STACK.md -->
## Technology Stack

## Languages
- Python >=3.14 (`requires-python = ">=3.14"` in `pyproject.toml`) - All backend code in `src/kb/` (ingestion, indexing, retrieval, answering, API, CLI, evaluation) and tests in `tests/`
- JavaScript (vanilla, no framework, no build step) - Browser UI in `src/kb/web/app.js`
- HTML/CSS - `src/kb/web/index.html`, `src/kb/web/styles.css`
- JSON - Data/config files: `data/corpus.json` (document manifest), `data/synonyms.json` (query expansion), `eval/questions.json` (evaluation dataset)
## Runtime
- CPython 3.14 (host has system Python 3.14.4 + pyenv); no `.python-version` file pinned
- ASGI server: Uvicorn 0.54.0 with `[standard]` extras (uvloop 0.23.0, httptools 0.9.0, watchfiles 1.3.0, websockets 17.3)
- uv (host version 0.11.17) - `uv sync`, `uv run ...`
- Lockfile: present (`uv.lock`, lock version 1, revision 3, 38 packages)
- Source layout: `src/kb/` is NOT installed as a package; run commands with `PYTHONPATH=src` (pytest sets `pythonpath = ["src"]` in `pyproject.toml`)
## Frameworks
- FastAPI 0.162.0 (on Starlette 1.10.0) - HTTP API and static UI serving, `src/kb/api.py` (`create_app()` / `app_factory()`)
- Pydantic 2.14.1 - Validates the model's JSON answer schema in `src/kb/answer.py` (`BaseModel`, `Field`, `ValidationError`)
- scikit-learn 1.9.1 - `TfidfVectorizer` + `TruncatedSVD` (LSA "semantic" leg of hybrid retrieval) in `src/kb/index.py`
- NumPy 2.5.4 - Vector math for the hybrid index in `src/kb/index.py`
- pytest 9.1.1 - Test runner (`[tool.pytest.ini_options]`, `testpaths = ["tests"]`)
- pytest-asyncio 1.4.1 - Async test support
- Both in `[dependency-groups] dev` in `pyproject.toml`
- No build system / no `[build-system]` table; project is run from source via uv
- No frontend bundler; static files served directly from `src/kb/web/` at `/static`
- No linter/formatter configuration detected (no ruff/black/mypy config)
## Key Dependencies
- `httpx` 0.28.1 - The only HTTP client; used to call LLM providers directly over REST in `src/kb/llm.py` (no vendor SDKs by design: "Retrieval never imports a provider SDK")
- `fastapi` 0.162.0 - Web app; `/docs`, `/redoc`, `/openapi.json` are disabled in `src/kb/api.py`
- `scikit-learn` 1.9.1 / `scipy` 1.18.1 / `numpy` 2.5.4 - Retrieval index (BM25 implemented by hand + TF-IDF/LSA) in `src/kb/index.py`
- `pydantic` 2.14.1 - Structured output validation of LLM answers in `src/kb/answer.py`
- `uvicorn[standard]` 0.54.0 - ASGI server: `uvicorn --factory kb.api:app_factory --port 8123`
- Transitive: `starlette` 1.10.0, `anyio` 4.15.1, `joblib` 1.6.0, `threadpoolctl` 3.7.0, `python-dotenv` 1.2.4 (pulled transitively; the app uses its own `.env` loader in `src/kb/config.py`, not python-dotenv)
- `pdftotext` from poppler-utils - Required by ingestion; invoked via `subprocess.run` in `src/kb/ingest.py` (checked with `shutil.which`, raises `IngestError` if absent)
## Configuration
- All settings come from environment variables, with an optional `.env` at repo root loaded by a minimal custom parser `_load_dotenv()` in `src/kb/config.py` (uses `os.environ.setdefault`, so real env vars win)
- Settings are a frozen dataclass `Settings.from_env()` in `src/kb/config.py`; pass `Settings` explicitly into components (e.g. `create_app(settings)`), do not read `os.environ` elsewhere
- `.env.example` present (placeholders only); `.env` is git-ignored
- Key variables (defaults in `src/kb/config.py`):
- `pyproject.toml` - dependencies, dev group, pytest config
- `uv.lock` - pinned dependency versions
- `.gitignore` - ignores `.venv/`, `.env`, `data/raw/*.pdf`, `data/index/`, `data/usage.json`, `eval/results/*.tmp`
## Platform Requirements
- Linux/macOS, uv, Python 3.14
- `pdftotext` (`sudo apt install poppler-utils`)
- Ollama running locally (`ollama serve`, `ollama pull qwen2.5:3b`) for the default free model
- Source PDF downloaded manually to `data/raw/wood-handbook-fpl-gtr-282.pdf` (not in git; checksum verified against `data/corpus.json`)
- Build index: `PYTHONPATH=src uv run python -m kb.cli ingest`
- Run app: `PYTHONPATH=src uv run uvicorn --factory kb.api:app_factory --port 8123` (port 8000 deliberately avoided)
- Tests: `uv run pytest -q`
- Evaluation: `PYTHONPATH=src uv run python -m kb.evalrun [--limit N] [--allow-test-double] [--yes] [--tag X]`
- Not deployed (README states "Concept / Prototype ... not deployed"). No Dockerfile, Procfile, or platform config present
- Single-process design: in-memory rate limiter and file-based daily cap in `src/kb/security.py` assume one Uvicorn worker
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

## Naming Patterns
- Short, lowercase, single-word module names by responsibility: `src/kb/ingest.py`, `src/kb/index.py`, `src/kb/retrieve.py`, `src/kb/answer.py`, `src/kb/llm.py`, `src/kb/security.py`, `src/kb/api.py`, `src/kb/cli.py`, `src/kb/config.py`, `src/kb/evalset.py`, `src/kb/evalrun.py`.
- Web assets: `src/kb/web/index.html`, `src/kb/web/app.js`, `src/kb/web/styles.css`.
- Tests: `tests/test_<area>.py` (e.g. `tests/test_providers_security.py` groups two small areas).
- `snake_case`, verb-first: `load_corpus`, `extract_page_texts`, `validate_question`, `build_user_prompt`, `make_provider`, `load_retriever`, `index_is_current`.
- Predicates read as questions: `index_is_current`, `quote_in_text`, `has_unknown_identifier`.
- Private helpers prefixed with `_`: `_load_dotenv`, `_float_or_none` (`src/kb/config.py`), `_escape`, `_related`, `_base`, `_verify` (`src/kb/answer.py`), `_bm25`, `_semantic` (`src/kb/index.py`).
- Factories named `make_*` / `create_*`: `make_provider` (`src/kb/llm.py`), `create_app` / `app_factory` (`src/kb/api.py`).
- British spelling is used in identifiers and text: `normalise`, `summarise`, `licence`. Keep it consistent.
- `snake_case`; short local names are common and accepted (`s` for settings, `r` for response, `c` for chunk/citation, `h` for hit, `q` for question, `exc` for exceptions, `t0` for start time).
- Module constants in `UPPER_SNAKE_CASE`: `CHUNKER_VERSION`, `MAX_CHUNK_CHARS`, `MIN_PAGE_CHARS`, `MAX_PDF_BYTES` (`src/kb/ingest.py`); `MIN_BM25_NORM`, `MIN_SEMANTIC` (`src/kb/retrieve.py`); `REFUSAL_TEXT`, `SYSTEM_PROMPT` (`src/kb/answer.py`); `SECURITY_HEADERS`, `EXAMPLES` (`src/kb/api.py`).
- Compiled regexes are private module constants with a leading underscore: `_NOISE`, `_RUN_IN` (`src/kb/ingest.py`), `_TOKEN` (`src/kb/index.py`), `_WS`, `_NUM` (`src/kb/answer.py`), `_CONTROL`, `_SECRET_LIKE` (`src/kb/security.py`).
- Tuple-assignment of several attributes in `__init__` is the norm: `self.host, self.model, self.timeout_s = host.rstrip("/"), model, timeout_s`.
- `PascalCase` classes: `Settings`, `Chunk`, `IngestReport`, `Hit`, `HybridIndex`, `Retriever`, `Retrieval`, `Answerer`, `AnswerResult`, `Citation`, `LLMResult`, `OllamaProvider`, `AnthropicProvider`, `FakeProvider`.
- Exceptions end in `Error` or describe the failure: `IngestError`, `ProviderError`, `InvalidQuestion`.
- Private pydantic models for parsing untrusted model output are underscored: `_Cite`, `_ModelOut` (`src/kb/answer.py`).
- Status/reason values are lowercase snake_case string literals, documented with an inline comment on the field: `status: str  # "answered" | "refused" | "error"` (`src/kb/answer.py`), `status: str  # "ok" | "no_evidence" | "unknown_identifier"` (`src/kb/retrieve.py`).
## Code Style
- No formatter configured (no ruff/black/isort/editorconfig in `pyproject.toml` or repo root).
- 4-space indentation, double-quoted strings, f-strings for interpolation.
- Long lines are tolerated (up to ~300 chars in `src/kb/api.py` / `src/kb/answer.py`). Prefer keeping new lines under ~150 chars, wrapping long dict/call arguments with hanging indentation aligned to the opening bracket as in `src/kb/llm.py`.
- Every module starts with a one-line docstring summarising its role, then `from __future__ import annotations`:
- Use modern type syntax everywhere: `list[str]`, `dict[str, dict]`, `float | None`, `tuple[str, str]`.
- Section separators inside a class are allowed: `# ------------------------------------------------------------------ query handling` (`src/kb/index.py`).
- Not configured. No type checker (mypy/pyright) is configured. Type hints are still expected on all public function signatures and dataclass fields.
## Import Organization
- None. Inside `src/kb/` always use relative imports (`from .llm import ...`). Tests import the package absolutely (`from kb.answer import ...`) because `pyproject.toml` sets `pythonpath = ["src"]`.
- Dependency direction: `config` <- `ingest` <- `index` <- `retrieve` <- `answer` <- `api`/`evalrun`. `llm` depends only on `config`. Retrieval code must never import a provider SDK (stated in `src/kb/llm.py` docstring).
## Error Handling
- One domain exception per layer, raised with a human-readable message:
- Always chain wrapped exceptions with `from exc`:
- Map third-party errors to domain errors at the boundary (httpx -> `ProviderError` in `src/kb/llm.py`; `subprocess.TimeoutExpired` -> `IngestError` in `src/kb/ingest.py`).
- Business outcomes are values, not exceptions: `Answerer.answer` returns an `AnswerResult` with `status` in `answered | refused | error` and a `reason` code (`missing_citation`, `invalid_citation`, `quote_not_in_source`, `unsupported_numbers`, `model_declined`, `model_output_invalid`, `no_evidence`, `unknown_identifier`, provider codes). Add new failure modes as new `reason` strings, not new exception types.
- Accumulate-then-fail: `ingest()` collects `report.errors` / `report.warnings` in `IngestReport` and raises a single `IngestError("; ".join(report.errors))` at the end rather than half-succeeding (`src/kb/ingest.py`).
- Lenient parsing returns `None` instead of raising: `parse_model_json`, `verified_quote` (`src/kb/answer.py`), `_float_or_none` (`src/kb/config.py`), `DailyCap._load` returns `{}` on `(OSError, ValueError)`.
- API layer (`src/kb/api.py`): return `JSONResponse({"status": "error", "reason": <code>, "message": <friendly text>}, status_code=...)`. Codes used: 400 invalid input, 429 rate limit/daily cap, 503 index/provider unavailable, 500 internal. Catch-all `except Exception` blocks log only `type(exc).__name__` (or `redact(str(exc))`) and never echo internals to the client.
- Startup degrades gracefully: `create_app` stores `startup_error` / `provider_error` in a `state` dict and serves a setup message instead of crashing.
- CLIs return integer exit codes from `main(argv) -> int` and print errors to `sys.stderr`; invoked via `raise SystemExit(main())` (`src/kb/cli.py`, `src/kb/evalrun.py`).
## Logging
- `key=value` style with `%`-format args (not f-strings):
- Never log raw question text, API keys or exception messages unredacted. Log a truncated SHA-256 hash of user text and pass any free text through `redact()` from `src/kb/security.py`.
- CLI tools (`src/kb/cli.py`, `src/kb/evalrun.py`, `src/kb/ingest.py:main`) use `print()` to stdout for results/progress and `print(..., file=sys.stderr)` for errors.
## Comments
- Explain *why* or a security/correctness invariant, usually as a trailing inline comment:
- Tuning constants get a block comment describing rationale and what they were tuned on (`MIN_BM25_NORM` in `src/kb/retrieve.py`).
- Dataclass fields get inline comments describing units/ranges (`Hit` in `src/kb/index.py`).
- Module docstring required on every module (one line, or a short paragraph for complex modules like `src/kb/index.py`, `src/kb/ingest.py`).
- Function/class docstrings are short, one-line, plain prose, used where behaviour is non-obvious: `"""Return one text string per PDF page in [first, last] (1-based, inclusive)."""`. No Google/NumPy-style param sections.
- Mark test doubles loudly in docstrings: `"""TEST DOUBLE. Never a real model. ..."""` (`FakeProvider`).
## Function Design
- Pass the frozen `Settings` dataclass (`src/kb/config.py`) rather than reading `os.environ` in business code. Only `Settings.from_env()` reads env vars.
- Inject dependencies through constructors/params to keep code testable: `RateLimiter(per_minute, clock=time.monotonic)`, `DailyCap(cap, path, today=date.today)`, `Answerer(retriever, provider, corpus_docs)`, `create_app(settings=None, answerer=None)`, `main(argv=None)`.
- Override settings with `dataclasses.replace(settings, field=value)`, never by mutation.
- Return dataclasses for structured results (`AnswerResult`, `Retrieval`, `Hit`, `LLMResult`, `IngestReport`, `Chunk`).
- Use `X | None` for "not available"; never guess a value (e.g. `AnthropicProvider.cost_usd` returns `None` when price is unknown).
- Expose a sanitised public view explicitly: `AnswerResult.public()` strips `raw_model_text` before serialisation.
## Module Design
## Frontend (src/kb/web/)
- Plain ES2020+, `"use strict";`, no framework, no build step.
- Never use `innerHTML`; build DOM with the `el(tag, attrs, ...kids)` helper and `textContent` (`src/kb/web/app.js`). `tests/test_api.py` asserts `innerHTML` is absent from `app.js`.
- No inline scripts/styles: the CSP in `SECURITY_HEADERS` (`src/kb/api.py`) is `script-src 'self'; style-src 'self'`.
- `camelCase` for JS functions/variables (`loadCollection`, `updateCount`, `maxChars`); kebab-case element ids/classes (`ask-form`, `coll-meta`).
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

## System Overview
```text
```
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
- Flat package, one module per pipeline stage; dependencies point strictly downward (api -> answer -> retrieve -> index -> ingest -> config).
- Dependency injection by constructor: `Answerer(retriever, provider, docs)`, `Retriever(index, top_k)`, `create_app(settings, answerer)`. Tests inject `FakeProvider` and tmp-path `Settings`.
- Results are typed dataclasses with explicit `status`/`reason` strings rather than exceptions crossing layer boundaries (`Retrieval`, `AnswerResult`, `IngestReport`).
- Everything is in memory and file-backed; index rebuild is triggered by a fingerprint of the manifest plus `CHUNKER_VERSION`.
- Providers are called with plain `httpx` — no vendor SDKs; retrieval never imports a provider.
## Layers
- Purpose: Single source of runtime settings and project root path.
- Location: `src/kb/config.py`
- Contains: `ROOT`, `_load_dotenv()`, `Settings` frozen dataclass, `Settings.from_env()`.
- Depends on: stdlib only.
- Used by: every other module.
- Purpose: Convert source PDFs into citation-ready `Chunk` records persisted as JSONL.
- Location: `src/kb/ingest.py`
- Contains: `Chunk`, `IngestReport`, `IngestError`, `ingest()`, `load_chunks()`, `index_is_current()`, `corpus_fingerprint()`, `write_index_files()`.
- Depends on: `config`, external `pdftotext` binary (poppler-utils).
- Used by: `index`, `retrieve`, `cli`, `api`, `evalset`, `evalrun`.
- Purpose: Rank chunks for a query.
- Location: `src/kb/index.py`
- Contains: `tokenize()`, `stem()`, `load_synonyms()`, `Hit`, `HybridIndex`.
- Depends on: `ingest.Chunk`, numpy, scikit-learn.
- Used by: `retrieve`.
- Purpose: Decide whether there is enough evidence to call a model at all.
- Location: `src/kb/retrieve.py`
- Contains: `Retrieval`, `evidence_status()`, `Retriever`, `load_retriever()`.
- Depends on: `index`, `ingest`, `config`.
- Used by: `answer`, `api`, `evalrun`.
- Purpose: Uniform `generate(system, user) -> LLMResult` and `cost_usd()` across providers.
- Location: `src/kb/llm.py`
- Depends on: `config`, httpx.
- Used by: `answer`, `api`, `evalrun`.
- Purpose: Orchestrate retrieve -> generate -> verify; produce `AnswerResult`.
- Location: `src/kb/answer.py`
- Depends on: `retrieve`, `llm`, pydantic.
- Used by: `api`, `evalrun`, `evalset` (imports `normalise`).
- Purpose: Expose the pipeline over HTTP, CLI and the evaluation harness.
- Location: `src/kb/api.py`, `src/kb/security.py`, `src/kb/web/`, `src/kb/cli.py`, `src/kb/evalrun.py`
- Depends on: all lower layers.
- Used by: users, uvicorn, tests.
## Data Flow
### Primary Request Path (POST /api/ask)
### Ingestion Flow (`python -m kb.cli ingest` or auto on startup)
### App Startup Flow
### Evaluation Flow
- Process-level state lives in closures inside `create_app()`: a `state` dict (`answerer`, `startup_error`, `provider_error`, `retriever`), one `RateLimiter`, one `DailyCap`, the loaded corpus.
- `RateLimiter` is in-memory per process (thread lock); `DailyCap` persists to `data/usage.json` (thread lock, not process-safe).
- The index is immutable after construction; no per-request mutable state besides limiter/cap.
## Key Abstractions
- Purpose: Unit of evidence with full citation metadata (doc id/title, printed page label, PDF page, section, text).
- Examples: `src/kb/ingest.py:35`, serialized in `data/index/chunks.jsonl`.
- Pattern: plain `@dataclass`, round-tripped via `asdict()` / `Chunk(**json)`.
- Purpose: Scored search result (`score`, `bm25`, `bm25_norm`, `coverage`, `semantic`, `methods`) and retrieval outcome (`status`: `ok` | `no_evidence` | `unknown_identifier`).
- Examples: `src/kb/index.py:56`, `src/kb/retrieve.py:19`.
- Purpose: Swappable model backend with `name`, `model`, `is_test_double`, `generate()`, `cost_usd()`.
- Examples: `OllamaProvider`, `AnthropicProvider`, `FakeProvider` in `src/kb/llm.py`.
- Pattern: structural typing (`typing.Protocol`) + factory `make_provider(settings)`.
- Purpose: Final outcome contract shared by API, UI and evaluation. `status` is `answered` | `refused` | `error`; `reason` is a machine code (`verified`, `no_evidence`, `unknown_identifier`, `model_declined`, `missing_citation`, `invalid_citation`, `quote_not_in_source`, `unsupported_numbers`, `model_output_invalid`, provider codes).
- Examples: `src/kb/answer.py:42`, `src/kb/answer.py:56`.
- Pattern: dataclass with `public()` serializer that strips `raw_model_text`.
- Purpose: Domain exceptions carrying safe user-facing messages; `ProviderError` has `code`, `message`, and log-only `detail`.
- Examples: `src/kb/llm.py:13`, `src/kb/ingest.py:30`, `src/kb/security.py:16`.
## Entry Points
- Location: `src/kb/api.py` (`app_factory()`)
- Triggers: `PYTHONPATH=src uv run uvicorn --factory kb.api:app_factory --port 8123`
- Responsibilities: Build index/provider, serve `/` (`web/index.html`), `/static/*`, `/api/health`, `/api/collection`, `/api/ask`. OpenAPI/docs are disabled.
- Location: `src/kb/cli.py` (`main()`)
- Triggers: `PYTHONPATH=src uv run python -m kb.cli ingest|status`
- Responsibilities: Force ingestion and print report; report index freshness.
- Location: `src/kb/evalrun.py` (`main()`)
- Triggers: `PYTHONPATH=src uv run python -m kb.evalrun [--limit N] [--allow-test-double] [--yes] [--tag T]`
- Responsibilities: Validate dataset, run pipeline, write reports to `eval/results/`.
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
### Trusting model output without verification
### Treating technical failures as refusals
### Inserting server text as HTML in the UI
### Reading `os.environ` directly in feature code
## Error Handling
- Ingestion accumulates messages in `IngestReport.errors` then raises a single `IngestError`; no index files are written on failure (`src/kb/ingest.py:217-286`).
- Providers translate `httpx` timeouts/HTTP errors into `ProviderError(code, message, detail)`; `detail` never includes secrets (Anthropic uses `type(exc).__name__` only).
- `create_app()` catches `IngestError`/`ProviderError` at startup and stores them in `state`; `/api/ask` returns 503 with a friendly message.
- `/api/ask` wraps `answer()` in a broad `except Exception` that logs only the exception type; a global `exception_handler(Exception)` logs `redact(str(exc))`.
- HTTP status mapping: 400 invalid input, 429 rate/daily cap, 503 provider/index problems or `status="error"`, 500 internal error, 200 for both answers and refusals.
## Cross-Cutting Concerns
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->
## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->
## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->



<!-- GSD:profile-start -->
## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
