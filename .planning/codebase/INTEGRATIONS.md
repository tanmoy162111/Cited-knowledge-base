# External Integrations

**Analysis Date:** 2026-12-11

## APIs & External Services

**LLM providers (swappable via `LLM_PROVIDER`, factory `make_provider()` in `src/kb/llm.py`):**

All providers implement the `LLMProvider` Protocol (`name`, `model`, `is_test_double`, `generate(system, user) -> LLMResult`, `cost_usd(result)`). Add new providers as a class in `src/kb/llm.py` plus a branch in `make_provider()`; call the REST API with `httpx` directly (no vendor SDKs).

- **Ollama (default, local)** - `OllamaProvider` in `src/kb/llm.py`
  - Endpoint: `POST {OLLAMA_HOST}/api/chat` with `stream: false`, `format: "json"`, `options: {temperature: 0, num_ctx: 6144}`
  - SDK/Client: `httpx.post` (no SDK)
  - Auth: none; config via `OLLAMA_HOST` (default `http://localhost:11434`), `OLLAMA_MODEL` (default `qwen2.5:3b`)
  - Token counts read from `prompt_eval_count` / `eval_count`; `cost_usd()` returns `0.0`
- **Anthropic Messages API (optional, hosted)** - `AnthropicProvider` in `src/kb/llm.py`
  - Endpoint: `POST https://api.anthropic.com/v1/messages`, header `anthropic-version: 2023-06-01`, `max_tokens: 700`, `temperature: 0`
  - SDK/Client: `httpx.post` (no `anthropic` SDK)
  - Auth: `ANTHROPIC_API_KEY` sent as `x-api-key` header; model via `ANTHROPIC_MODEL` (default `claude-haiku-5-5`)
  - Cost: computed from `usage.input_tokens/output_tokens` only if `ANTHROPIC_INPUT_USD_PER_MTOK` and `ANTHROPIC_OUTPUT_USD_PER_MTOK` are set (prices intentionally not hard-coded)
  - Eval runner (`src/kb/evalrun.py`) refuses to call a paid hosted provider without `--yes`
- **Fake provider (test double)** - `FakeProvider` in `src/kb/llm.py`; `LLM_PROVIDER=fake` shows a TEST MODE banner; used by unit tests; evalrun requires `--allow-test-double`

**Error mapping:** All provider failures raise `ProviderError(code, message, detail)` with safe `code` values: `provider_timeout`, `provider_unavailable`, `provider_not_configured`. `message` is user-safe; `detail` is log-only and must never contain secrets (Anthropic path logs only exception type / HTTP status).

**Source documents (manual download, not called at runtime):**
- USDA Forest Service Treesearch - Wood Handbook FPL-GTR-282
  - Landing: `https://research.fs.usda.gov/treesearch/62200`
  - PDF: `https://research.fs.usda.gov/download/treesearch/62200.pdf` (downloaded by the user with `curl` per `README.md` into `data/raw/wood-handbook-fpl-gtr-282.pdf`)
  - Registered in `data/corpus.json` (id, title, file, sections/page ranges, licence, source_url, download_url, retrieved, checksum); provenance in `docs/SOURCES.md`
  - `download_url` is also used to build citation deep links `{download_url}#page={pdf_page}` (`source_link()` in `src/kb/answer.py`) that the browser opens

## Data Storage

**Databases:**
- None. No SQL/NoSQL database is used (host Postgres/Redis/Mongo are not referenced by the code)

**File Storage (local filesystem only):**
- `data/corpus.json` - Document manifest (committed); path override `CORPUS_PATH`
- `data/synonyms.json` - Query synonym expansion (committed), loaded by `load_synonyms()` in `src/kb/index.py`
- `data/raw/*.pdf` - Source PDFs (git-ignored)
- `data/index/chunks.jsonl` + `data/index/meta.json` - Built index, written by `write_index_files()` in `src/kb/ingest.py` (git-ignored); path override `INDEX_DIR`. Retrieval vectors (BM25 + TF-IDF/LSA) are rebuilt in memory from chunks at startup (`src/kb/index.py`, `src/kb/retrieve.py`)
- `data/usage.json` - Persisted daily request counter for `DailyCap` in `src/kb/security.py` (git-ignored); path override `USAGE_PATH`
- `eval/questions.json` - Evaluation dataset; results written to `eval/results/` by `src/kb/evalrun.py`

**Caching:**
- None external. Index staleness detected via manifest/chunker fingerprint in `data/index/meta.json` (`index_is_current()` in `src/kb/ingest.py`); stale index is rebuilt automatically by `load_retriever()`

## Authentication & Identity

**Auth Provider:**
- None. The web app and `/api/*` endpoints are unauthenticated
  - Abuse controls instead (`src/kb/security.py`): `validate_question()` (length/control chars), per-client-IP sliding-window `RateLimiter` (in-memory), global persisted `DailyCap`
  - Security headers (CSP `default-src 'self'`, `X-Frame-Options: DENY`, `nosniff`, `no-referrer`) applied by middleware in `src/kb/api.py`

## Monitoring & Observability

**Error Tracking:**
- None (no Sentry or similar). `opentelemetry-api` appears only as a transitive lock entry; not used by the code

**Logs:**
- Standard library `logging`, logger name `"kb"` (`src/kb/api.py`)
- Log hygiene: log question length + SHA-256 hash prefix, never question text or keys; `redact()` in `src/kb/security.py` scrubs `sk-...`, `x-api-key`, `ANTHROPIC_API_KEY=` patterns from exception messages

## CI/CD & Deployment

**Hosting:**
- Not deployed (prototype). Local Uvicorn only: `uvicorn --factory kb.api:app_factory --port 8123`

**CI Pipeline:**
- None (no `.github/workflows`, no other CI config)

## Environment Configuration

**Required env vars:**
- None strictly required for the default local setup (Ollama defaults)
- `LLM_PROVIDER=anthropic` requires `ANTHROPIC_API_KEY`; without it the app still starts and returns `provider_not_configured` (HTTP 503) from `/api/ask`
- Full list and defaults: see `src/kb/config.py` and `.env.example`

**Secrets location:**
- `.env` at repo root (git-ignored; existence noted, contents not inspected). `.env.example` holds placeholders only

## Webhooks & Callbacks

**Incoming (HTTP endpoints served by `src/kb/api.py`):**
- `GET /` - UI (`src/kb/web/index.html`)
- `GET /static/*` - UI assets
- `GET /api/health` - `{ok: bool}`
- `GET /api/collection` - collection metadata, example questions, model info, setup problem
- `POST /api/ask` - `{question}` -> cited answer / refusal / error JSON
- No webhooks

**Outgoing:**
- `POST {OLLAMA_HOST}/api/chat` or `POST https://api.anthropic.com/v1/messages` per question
- Subprocess call to local `pdftotext` during ingestion (`src/kb/ingest.py`)
- No webhooks

---

*Integration audit: 2026-12-11*
