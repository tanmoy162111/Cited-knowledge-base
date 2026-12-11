# Codebase Structure

**Analysis Date:** 2026-12-11

## Directory Layout

```
Cited Answer Knowledge Base/
├── src/
│   └── kb/                    # The only Python package (flat, one module per pipeline stage)
│       ├── __init__.py        # Package docstring only
│       ├── config.py          # Settings + .env loader + ROOT
│       ├── ingest.py          # PDF -> chunks -> data/index/
│       ├── index.py           # HybridIndex (BM25 + LSA + synonyms + RRF)
│       ├── retrieve.py        # Retriever + evidence gate + load_retriever()
│       ├── llm.py             # LLMProvider protocol + Ollama/Anthropic/Fake providers
│       ├── answer.py          # Prompting, JSON parsing, citation verification
│       ├── security.py        # Input validation, rate limiter, daily cap, redaction
│       ├── api.py             # FastAPI app factory + routes
│       ├── cli.py             # `python -m kb.cli ingest|status`
│       ├── evalset.py         # Eval dataset loading/validation
│       ├── evalrun.py         # Eval runner + report rendering
│       └── web/               # Static UI served by api.py
│           ├── index.html
│           ├── app.js
│           └── styles.css
├── tests/                     # pytest suite (synthetic fixture PDF, FakeProvider)
├── data/
│   ├── corpus.json            # Document manifest (ids, checksums, page ranges, licence)
│   ├── synonyms.json          # Query-expansion lexicon
│   ├── raw/                   # Source PDFs (gitignored *.pdf)
│   ├── index/                 # Generated chunks.jsonl + meta.json (gitignored)
│   └── usage.json             # Daily cap counter (generated, gitignored)
├── eval/
│   ├── questions.json         # 40-question evaluation dataset
│   └── results/               # Eval run outputs (run-*.json/md, latest.md)
├── docs/                      # Human docs: architecture, sources, security/cost, screenshots, eval log
├── .planning/                 # GSD planning state (HANDOFF.json, codebase/ maps)
├── pyproject.toml             # Project metadata, deps, pytest config
├── uv.lock                    # uv lockfile
├── .env.example               # Placeholder env vars (real .env is gitignored)
└── README.md                  # Quick start, config, how it works
```

## Directory Purposes

**`src/kb/`:**
- Purpose: All application code. No subpackages except the static `web/` asset folder.
- Contains: Pipeline modules, delivery modules (API, CLI, eval).
- Key files: `src/kb/answer.py` (core contract), `src/kb/api.py` (server), `src/kb/ingest.py` (index build).

**`src/kb/web/`:**
- Purpose: Framework-free single-page UI; served at `/` and `/static/*`.
- Contains: `index.html`, `app.js` (vanilla JS, `"use strict"`, `el()` DOM helper, `fetch` to `/api/collection` and `/api/ask`), `styles.css`.
- Key files: `src/kb/web/app.js`.

**`tests/`:**
- Purpose: pytest unit/integration tests; no real model calls.
- Contains: `conftest.py` (builds a minimal synthetic PDF with `make_pdf()`, writes a temp `corpus.json` via `write_corpus()`, fixtures `settings`, `chunks`, `retriever`, `make_answerer`, helper `answer_json()`), and `test_<area>.py` files.
- Key files: `tests/conftest.py`, `tests/test_answer.py`, `tests/test_api.py`, `tests/test_ingest.py`, `tests/test_retrieval.py`, `tests/test_providers_security.py`, `tests/test_evalset.py`.

**`data/`:**
- Purpose: Corpus manifest, lexicon, source files and generated index.
- Contains: JSON manifests (committed), PDFs and index (not committed).
- Key files: `data/corpus.json`, `data/synonyms.json`. `synonyms.json` must sit next to the manifest — `load_retriever()` looks for it at `Path(settings.corpus_path).parent / "synonyms.json"`.

**`eval/`:**
- Purpose: Evaluation dataset and outputs.
- Contains: `eval/questions.json` (fields: `id`, `type` answerable/unanswerable, `question`, `expected_answer`, `required_facts` regex alternatives, `support` [{doc_id, page_label, quote}], `refusal_reason`, `category`), `eval/results/`.

**`docs/`:**
- Purpose: Human-facing documentation and evidence.
- Key files: `docs/ARCHITECTURE.md`, `docs/SECURITY_AND_COST.md`, `docs/SOURCES.md`, `docs/eval-iteration0-partial.log`, `docs/screenshot-desktop.png`, `docs/screenshot-mobile.png`. (`README.md` links `docs/CASE_STUDY.md`, which does not exist.)

## Key File Locations

**Entry Points:**
- `src/kb/api.py`: `app_factory()` for `uvicorn --factory kb.api:app_factory --port 8123`; `create_app(settings, answerer)` for tests.
- `src/kb/cli.py`: `main()` — `ingest` / `status`.
- `src/kb/evalrun.py`: `main()` — evaluation runner.
- `src/kb/ingest.py`: `main()` — alternative ingest entry.

**Configuration:**
- `src/kb/config.py`: `Settings` fields and env var names/defaults (`CORPUS_PATH`, `INDEX_DIR`, `USAGE_PATH`, `LLM_PROVIDER`, `OLLAMA_HOST`, `OLLAMA_MODEL`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ANTHROPIC_INPUT_USD_PER_MTOK`, `ANTHROPIC_OUTPUT_USD_PER_MTOK`, `LLM_TIMEOUT_S`, `MAX_QUESTION_CHARS`, `RATE_LIMIT_PER_MINUTE`, `DAILY_REQUEST_CAP`, `TOP_K`).
- `.env.example`: placeholder values; `.env` present locally and gitignored.
- `pyproject.toml`: dependencies (fastapi, httpx, numpy, pydantic, scikit-learn, uvicorn), dev group (pytest, pytest-asyncio), `[tool.pytest.ini_options] pythonpath = ["src"]`.
- `data/corpus.json`: document list with `sha256`, `download_url`, and `sections` (`label`, `chapter`, `first_pdf_page`, `last_pdf_page`).

**Core Logic:**
- `src/kb/answer.py`: `SYSTEM_PROMPT`, `Answerer`, `_verify()`, `verified_quote()`, `numbers()`.
- `src/kb/retrieve.py`: thresholds `MIN_BM25_NORM`, `MIN_SEMANTIC`; `Retriever`.
- `src/kb/index.py`: `HybridIndex.search()`, `has_unknown_identifier()`, `tokenize()`.
- `src/kb/ingest.py`: `ingest()`, `chunk_page()`, `CHUNKER_VERSION`, `MAX_CHUNK_CHARS`.
- `src/kb/llm.py`: providers and `make_provider()`.

**Testing:**
- `tests/conftest.py`: synthetic fixtures (never real source text).
- `tests/test_*.py`: one file per area.

## Naming Conventions

**Files:**
- Python modules: short lowercase single words, no underscores where avoidable (`answer.py`, `retrieve.py`, `evalrun.py`, `evalset.py`).
- Tests: `tests/test_<area>.py`; combined areas joined by underscore (`test_providers_security.py`).
- Test function names are descriptive sentences in snake_case stating the behaviour (`test_invented_number_is_withheld`, `test_refusal_is_a_normal_200`).
- Data/config: lowercase JSON (`corpus.json`, `synonyms.json`, `questions.json`); generated index `chunks.jsonl` + `meta.json`.
- Docs: UPPER_SNAKE Markdown in `docs/` (`SECURITY_AND_COST.md`).

**Directories:**
- Lowercase, single word (`src/kb`, `web`, `tests`, `data/raw`, `data/index`, `eval/results`).

**Code identifiers:**
- Classes PascalCase (`HybridIndex`, `AnswerResult`, `OllamaProvider`); private pydantic models prefixed `_` (`_ModelOut`, `_Cite`).
- Module constants UPPER_SNAKE (`MAX_CHUNK_CHARS`, `REFUSAL_TEXT`, `SECURITY_HEADERS`); private regexes `_UPPER` (`_NOISE`, `_NUM`).
- Status/reason values are lowercase snake strings (`"no_evidence"`, `"quote_not_in_source"`).
- Every module starts with `from __future__ import annotations` and a one-line docstring explaining its role.

## Where to Add New Code

**New LLM provider:**
- Implementation: new class in `src/kb/llm.py` exposing `name`, `model`, `is_test_double`, `generate()`, `cost_usd()`; map transport errors to `ProviderError`; register in `make_provider()`.
- Settings: add fields in `src/kb/config.py` `Settings` + `from_env()`; document in `.env.example` and `README.md`.
- Tests: `tests/test_providers_security.py` (monkeypatch `httpx.post`).

**New retrieval method / embedder:**
- Implementation: `src/kb/index.py` (add a scoring channel to `HybridIndex` and fuse in `search()`); thresholds in `src/kb/retrieve.py`.
- Tests: `tests/test_retrieval.py` using the `retriever` fixture.

**New verification rule:**
- Implementation: `Answerer._verify()` in `src/kb/answer.py`, returning `withheld("<new_reason>", "<why>")`.
- Tests: `tests/test_answer.py` using `make_answerer` + `answer_json()`.
- Also update outcome handling in `src/kb/evalrun.py` if it needs a new category.

**New ingestion rule or document type:**
- Implementation: `src/kb/ingest.py`; bump `CHUNKER_VERSION` whenever chunk output changes (forces auto-rebuild via fingerprint).
- Corpus: add the document to `data/corpus.json` with `sha256`, place file under `data/raw/`, record provenance in `docs/SOURCES.md`.
- Tests: `tests/test_ingest.py` with `write_corpus()` from `tests/conftest.py`.

**New API endpoint:**
- Implementation: inside `create_app()` in `src/kb/api.py` (closure access to `state`, `s`, `limiter`, `cap`); return `JSONResponse` with `status`/`reason`/`message` on errors.
- Tests: `tests/test_api.py` using `fastapi.testclient.TestClient(create_app(settings, answerer))`.

**New UI behaviour:**
- Implementation: `src/kb/web/app.js` using the `el()` helper (textContent only), styles in `src/kb/web/styles.css`, markup in `src/kb/web/index.html`. No external scripts/styles (CSP `default-src 'self'`).

**New CLI command:**
- Implementation: branch in `main()` in `src/kb/cli.py`.

**Utilities:**
- Shared helpers: no `utils` module exists. Place text helpers next to their primary user (`normalise()` lives in `src/kb/answer.py` and is imported by `src/kb/evalset.py`); request/abuse helpers go in `src/kb/security.py`.

## Special Directories

**`data/index/`:**
- Purpose: Generated `chunks.jsonl` and `meta.json` (fingerprint, report, page list).
- Generated: Yes (`kb.cli ingest` or auto-rebuild at app startup).
- Committed: No (gitignored).

**`data/raw/`:**
- Purpose: Source PDFs (`wood-handbook-fpl-gtr-282.pdf`, ~104 MB).
- Generated: No (downloaded manually per `README.md`).
- Committed: No (`data/raw/*.pdf` gitignored).

**`data/usage.json`:**
- Purpose: Persisted daily request counter for `DailyCap`.
- Generated: Yes. Committed: No.

**`eval/results/`:**
- Purpose: `run-<UTC stamp>[-tag].json/.md`, `latest.md`.
- Generated: Yes (`kb.evalrun`). Committed: Directory tracked; only `*.tmp` ignored, so results may be committed.

**`.venv/`, `__pycache__/`, `.pytest_cache/`:**
- Purpose: uv virtualenv and caches. Generated: Yes. Committed: No.

**`.planning/`:**
- Purpose: GSD workflow state (`HANDOFF.json`) and codebase maps (`.planning/codebase/`).
- Generated: By tooling. Committed: Yes.

---

*Structure analysis: 2026-12-11*
