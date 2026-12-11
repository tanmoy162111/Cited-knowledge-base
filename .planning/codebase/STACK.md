# Technology Stack

**Analysis Date:** 2026-12-11

## Languages

**Primary:**
- Python >=3.14 (`requires-python = ">=3.14"` in `pyproject.toml`) - All backend code in `src/kb/` (ingestion, indexing, retrieval, answering, API, CLI, evaluation) and tests in `tests/`

**Secondary:**
- JavaScript (vanilla, no framework, no build step) - Browser UI in `src/kb/web/app.js`
- HTML/CSS - `src/kb/web/index.html`, `src/kb/web/styles.css`
- JSON - Data/config files: `data/corpus.json` (document manifest), `data/synonyms.json` (query expansion), `eval/questions.json` (evaluation dataset)

## Runtime

**Environment:**
- CPython 3.14 (host has system Python 3.14.4 + pyenv); no `.python-version` file pinned
- ASGI server: Uvicorn 0.54.0 with `[standard]` extras (uvloop 0.23.0, httptools 0.9.0, watchfiles 1.3.0, websockets 17.3)

**Package Manager:**
- uv (host version 0.11.17) - `uv sync`, `uv run ...`
- Lockfile: present (`uv.lock`, lock version 1, revision 3, 38 packages)
- Source layout: `src/kb/` is NOT installed as a package; run commands with `PYTHONPATH=src` (pytest sets `pythonpath = ["src"]` in `pyproject.toml`)

## Frameworks

**Core:**
- FastAPI 0.162.0 (on Starlette 1.10.0) - HTTP API and static UI serving, `src/kb/api.py` (`create_app()` / `app_factory()`)
- Pydantic 2.14.1 - Validates the model's JSON answer schema in `src/kb/answer.py` (`BaseModel`, `Field`, `ValidationError`)
- scikit-learn 1.9.1 - `TfidfVectorizer` + `TruncatedSVD` (LSA "semantic" leg of hybrid retrieval) in `src/kb/index.py`
- NumPy 2.5.4 - Vector math for the hybrid index in `src/kb/index.py`

**Testing:**
- pytest 9.1.1 - Test runner (`[tool.pytest.ini_options]`, `testpaths = ["tests"]`)
- pytest-asyncio 1.4.1 - Async test support
- Both in `[dependency-groups] dev` in `pyproject.toml`

**Build/Dev:**
- No build system / no `[build-system]` table; project is run from source via uv
- No frontend bundler; static files served directly from `src/kb/web/` at `/static`
- No linter/formatter configuration detected (no ruff/black/mypy config)

## Key Dependencies

**Critical:**
- `httpx` 0.28.1 - The only HTTP client; used to call LLM providers directly over REST in `src/kb/llm.py` (no vendor SDKs by design: "Retrieval never imports a provider SDK")
- `fastapi` 0.162.0 - Web app; `/docs`, `/redoc`, `/openapi.json` are disabled in `src/kb/api.py`
- `scikit-learn` 1.9.1 / `scipy` 1.18.1 / `numpy` 2.5.4 - Retrieval index (BM25 implemented by hand + TF-IDF/LSA) in `src/kb/index.py`
- `pydantic` 2.14.1 - Structured output validation of LLM answers in `src/kb/answer.py`

**Infrastructure:**
- `uvicorn[standard]` 0.54.0 - ASGI server: `uvicorn --factory kb.api:app_factory --port 8123`
- Transitive: `starlette` 1.10.0, `anyio` 4.15.1, `joblib` 1.6.0, `threadpoolctl` 3.7.0, `python-dotenv` 1.2.4 (pulled transitively; the app uses its own `.env` loader in `src/kb/config.py`, not python-dotenv)

**External system tool (non-Python):**
- `pdftotext` from poppler-utils - Required by ingestion; invoked via `subprocess.run` in `src/kb/ingest.py` (checked with `shutil.which`, raises `IngestError` if absent)

## Configuration

**Environment:**
- All settings come from environment variables, with an optional `.env` at repo root loaded by a minimal custom parser `_load_dotenv()` in `src/kb/config.py` (uses `os.environ.setdefault`, so real env vars win)
- Settings are a frozen dataclass `Settings.from_env()` in `src/kb/config.py`; pass `Settings` explicitly into components (e.g. `create_app(settings)`), do not read `os.environ` elsewhere
- `.env.example` present (placeholders only); `.env` is git-ignored
- Key variables (defaults in `src/kb/config.py`):
  - `LLM_PROVIDER` (`ollama` | `anthropic` | `fake`, default `ollama`)
  - `OLLAMA_HOST` (default `http://localhost:11434`), `OLLAMA_MODEL` (default `qwen2.5:3b`)
  - `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` (default `claude-haiku-5-5`)
  - `ANTHROPIC_INPUT_USD_PER_MTOK`, `ANTHROPIC_OUTPUT_USD_PER_MTOK` (optional; cost is "not computed" if unset)
  - `LLM_TIMEOUT_S` (120), `MAX_QUESTION_CHARS` (500), `RATE_LIMIT_PER_MINUTE` (10), `DAILY_REQUEST_CAP` (200), `TOP_K` (5)
  - Paths: `CORPUS_PATH` (`data/corpus.json`), `INDEX_DIR` (`data/index`), `USAGE_PATH` (`data/usage.json`)

**Build:**
- `pyproject.toml` - dependencies, dev group, pytest config
- `uv.lock` - pinned dependency versions
- `.gitignore` - ignores `.venv/`, `.env`, `data/raw/*.pdf`, `data/index/`, `data/usage.json`, `eval/results/*.tmp`

## Platform Requirements

**Development:**
- Linux/macOS, uv, Python 3.14
- `pdftotext` (`sudo apt install poppler-utils`)
- Ollama running locally (`ollama serve`, `ollama pull qwen2.5:3b`) for the default free model
- Source PDF downloaded manually to `data/raw/wood-handbook-fpl-gtr-282.pdf` (not in git; checksum verified against `data/corpus.json`)
- Build index: `PYTHONPATH=src uv run python -m kb.cli ingest`
- Run app: `PYTHONPATH=src uv run uvicorn --factory kb.api:app_factory --port 8123` (port 8000 deliberately avoided)
- Tests: `uv run pytest -q`
- Evaluation: `PYTHONPATH=src uv run python -m kb.evalrun [--limit N] [--allow-test-double] [--yes] [--tag X]`

**Production:**
- Not deployed (README states "Concept / Prototype ... not deployed"). No Dockerfile, Procfile, or platform config present
- Single-process design: in-memory rate limiter and file-based daily cap in `src/kb/security.py` assume one Uvicorn worker

---

*Stack analysis: 2026-12-11*
