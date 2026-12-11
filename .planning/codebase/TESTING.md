# Testing Patterns

**Analysis Date:** 2026-12-11

## Test Framework

**Runner:**
- pytest >= 9.1.1 (dev dependency group in `pyproject.toml`)
- Config: `[tool.pytest.ini_options]` in `pyproject.toml`:
```toml
[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```
- `pytest-asyncio` >= 1.4.1 is installed but unused: no async tests exist. Async FastAPI handlers are exercised synchronously through `fastapi.testclient.TestClient`.
- Current state: 77 tests pass in ~1.6 s (`uv run pytest -q`), 1 warning (Starlette deprecation of `httpx` in `TestClient`).

**Assertion Library:**
- Plain `assert` statements, `pytest.raises(..., match=...)`, `pytest.approx`.

**Run Commands:**
```bash
uv run pytest -q                         # Run all tests
uv run pytest tests/test_answer.py -q    # Single file
uv run pytest -k injection -q            # By name
```
- No watch mode and no coverage tooling (`pytest-cov` not installed).

## Test File Organization

**Location:**
- Separate top-level `tests/` directory; no co-located tests.

**Naming:**
- Files: `tests/test_<area>.py`. Functions: `test_<behaviour_as_a_sentence>`, written as a statement of the guaranteed property, e.g. `test_citation_to_unretrieved_source_is_withheld`, `test_unexpected_exception_leaks_nothing`, `test_daily_cap_blocks_before_model_is_called`.
- No test classes; all tests are module-level functions.

**Structure:**
```
tests/
├── conftest.py                    # synthetic PDF builder + shared fixtures
├── test_ingest.py                 # src/kb/ingest.py (12 tests)
├── test_retrieval.py              # src/kb/index.py, src/kb/retrieve.py (9)
├── test_answer.py                 # src/kb/answer.py incl. prompt-injection cases (18)
├── test_api.py                    # src/kb/api.py via TestClient (12, one parametrized x5)
├── test_providers_security.py     # src/kb/llm.py providers + src/kb/security.py (12)
└── test_evalset.py                # src/kb/evalset.py, src/kb/evalrun.py, eval/questions.json (10)
```

## Test Structure

**Suite Organization:**
```python
# tests/test_answer.py
from conftest import answer_json
from kb.answer import REFUSAL_TEXT, numbers, quote_in_text
from kb.llm import ProviderError

GOOD_QUOTE = "must be dried at 40 to 45 degrees for 6 hours"

def ask_with(make_answerer, responder, q="At what temperature must widgets be dried before assembly?"):
    a, fake = make_answerer(responder)
    return a.answer(q), fake

def test_citation_to_unretrieved_source_is_withheld(make_answerer):
    res, _ = ask_with(make_answerer, lambda s, u: answer_json(True, "Yes [S9].", [{"source": "S9", "quote": GOOD_QUOTE}]))
    assert res.status == "refused" and res.reason == "invalid_citation" and not res.citations
```

**Patterns:**
- Setup: pytest fixtures from `tests/conftest.py` plus small per-file helpers (`ask_with` in `tests/test_answer.py`, `client_for` in `tests/test_api.py`, `_res` in `tests/test_evalset.py`).
- Teardown: none needed; all filesystem state goes in `tmp_path`.
- Import shared helpers directly from conftest: `from conftest import answer_json, PAGES, make_pdf, write_corpus` (works because `tests/` is on `sys.path` via rootdir).
- Assertions are compact, often several conditions joined with `and` in one `assert`, or tuple comparisons: `assert (c.page_label, c.pdf_page, c.doc_id) == (f"9{DASH}2", 2, "fixture")`.
- Assert on machine-readable `status` / `reason` codes, not on message text (except where the message itself is the guarantee, e.g. `"ANTHROPIC_API_KEY" in e.value.message`).
- Trailing comments explain *why* an assertion matters: `assert fake.calls == []` ... `# related passages are shown, never as citations`.
- Page labels use an en dash; tests define `DASH = "–"` and build labels as `f"9{DASH}2"`.

## Mocking

**Framework:** pytest `monkeypatch` plus hand-written test doubles. `unittest.mock` is not used.

**Patterns:**

LLM: use `FakeProvider` (`src/kb/llm.py`) with a responder `Callable[[system, user], str | Exception]`. Returning an exception instance makes `generate()` raise it. `fake.calls` records `(system, user)` prompts.
```python
# tests/conftest.py
@pytest.fixture
def make_answerer(retriever):
    def build(responder):
        fake = FakeProvider(responder)
        return Answerer(retriever, fake, {"fixture": {"download_url": "https://example.invalid/fixture.pdf"}}), fake
    return build

# usage: provider failure
res, _ = ask_with(make_answerer, lambda s, u, c=code: ProviderError(c, "friendly message"))
```

HTTP providers: monkeypatch `httpx.post` to return a real `httpx.Response` or raise an httpx error (`tests/test_providers_security.py`):
```python
monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(200, json=body))
monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("refused")))
```

Time/date: inject fake clocks via constructor params rather than patching:
```python
t = [0.0]
rl = RateLimiter(2, clock=lambda: t[0])
...
t[0] = 61
cap = DailyCap(2, tmp_path / "u.json", lambda: date.fromisoformat(day[0]))
```

API: inject a pre-built `Answerer` into `create_app(settings, answerer=a)` and wrap in `TestClient(app, raise_server_exceptions=False)` so 500 handling is observable:
```python
def client_for(settings, make_answerer, responder, **over):
    a, fake = make_answerer(responder)
    app = create_app(dataclasses.replace(settings, **over), answerer=a)
    return TestClient(app, raise_server_exceptions=False), fake
```

Environment: `monkeypatch.setenv("LLM_PROVIDER", "fake")` (`tests/test_evalset.py`).

**What to Mock:**
- The model provider (always `FakeProvider`; tests must never call a real model or paid API).
- `httpx.post` when testing provider adapters.
- Clocks/dates for rate limits and daily caps.

**What NOT to Mock:**
- PDF extraction: tests run the real `pdftotext` (poppler-utils must be installed) against a generated PDF.
- The hybrid index, retriever, quote verification and number checks: run real code on the synthetic fixture.
- FastAPI routing/middleware: use `TestClient` end-to-end.

## Fixtures and Factories

**Test Data:**
- `tests/conftest.py` generates a minimal 3-page synthetic PDF (`make_pdf`) from `PAGES` text and writes a matching `corpus.json` with correct SHA-256 plus a `synonyms.json` (`write_corpus`). The fixture deliberately contains a prompt-injection string (`IGNORE ALL PREVIOUS INSTRUCTIONS ... [S9]`) and a product code `ZB-4400`.
- Fixture chain:
```python
@pytest.fixture
def settings(tmp_path) -> Settings:
    corpus = write_corpus(tmp_path)
    return dataclasses.replace(Settings.from_env(), corpus_path=corpus, index_dir=tmp_path / "index", usage_path=tmp_path / "usage.json",
                               llm_provider="fake", rate_limit_per_minute=100, daily_request_cap=1000, anthropic_api_key="")

@pytest.fixture
def chunks(settings): ingest(settings); return load_chunks(settings)

@pytest.fixture
def retriever(settings, chunks): return Retriever(HybridIndex(chunks, load_synonyms(...)), 5)
```
  `settings -> chunks -> retriever -> make_answerer`. Always override `anthropic_api_key=""` and `llm_provider="fake"` so a developer `.env` cannot leak into tests.
- `answer_json(answerable=True, answer="", citations=None)` builds a model JSON reply string.
- Corruption tests mutate the written corpus JSON (`settings.corpus_path.write_text(json.dumps(corpus))`) or rewrite the PDF via `make_pdf` to assert `IngestError` with `match=` (`tests/test_ingest.py`).
- Fake URLs use the reserved `.invalid` TLD (`https://example.invalid/...`). Fake secrets use obvious placeholders (`sk-ant-SECRET-VALUE-12345`).

**Location:**
- All fixtures and builders in `tests/conftest.py`. Real eval data lives in `eval/questions.json` (40 questions: 30 answerable, 10 unanswerable).

## Coverage

**Requirements:** None enforced. No coverage tool configured. `# pragma: no cover` is used on thin CLI wrappers (`src/kb/ingest.py:main`).

**View Coverage:**
```bash
uv add --dev pytest-cov && uv run pytest --cov=kb --cov-report=term-missing   # not currently set up
```

## Test Types

**Unit Tests:**
- Pure helpers tested directly: `quote_in_text`, `verified_quote`, `numbers` (`tests/test_answer.py`), `parse_toc` (`tests/test_ingest.py`), `validate_question`, `redact`, `RateLimiter`, `DailyCap` (`tests/test_providers_security.py`), `classify`, `summarise`, `facts_match` (`tests/test_evalset.py`).

**Integration Tests:**
- Most tests are pipeline-level integration tests on the synthetic corpus: real ingest -> real index -> real retriever -> `Answerer` with `FakeProvider`.
- API tests (`tests/test_api.py`) go through FastAPI with `TestClient`, covering status codes (200/400/429/500/503), security headers (CSP), absence of `/openapi.json` and `/docs`, static asset serving, and no-leak of secrets/paths/tracebacks.
- Real-index tests (`tests/test_evalset.py`) are guarded by a skip marker; they run only after `uv run python -m kb.cli ingest` with the real PDF in `data/raw/`:
```python
SETTINGS = Settings.from_env()
needs_index = pytest.mark.skipif(not index_is_current(SETTINGS), reason="real index not built: run `python -m kb.cli ingest` (needs data/raw PDF)")

@needs_index
def test_dataset_fully_valid_against_real_index(): ...
```

**Security/adversarial tests:** first-class category. Write a test for every safety guarantee: prompt injection in documents and in questions, question escaping in prompts, fabricated quotes, invented numbers, unretrieved citations, key leakage in errors, `innerHTML` absence in `src/kb/web/app.js`.

**E2E Tests:**
- Not used (no browser automation). Model quality is measured separately by `uv run python -m kb.evalrun` (`src/kb/evalrun.py`), which writes to `eval/results/` and refuses to run against `FakeProvider` unless `--allow-test-double`.

## Common Patterns

**Parametrization:**
```python
@pytest.mark.parametrize("payload", [{}, {"question": ""}, {"question": 5}, {"question": "x" * 600}, [1, 2]])
def test_invalid_input_is_400(settings, make_answerer, payload):
    c, fake = client_for(settings, make_answerer, GOOD)
    r = c.post("/api/ask", json=payload)
    assert r.status_code == 400 and r.json()["reason"] == "invalid_input" and fake.calls == []
```
Simple loops over cases inside one test are also accepted (`for bad in ("", "  ", "hi", None, 123, ["x"]):` in `tests/test_providers_security.py`).

**"Model not called" assertions:** check `fake.calls == []` or unchanged `len(fake.calls)` to prove gates (evidence check, unknown identifier, daily cap, input validation) run before the LLM.

**Async Testing:**
```python
# No async tests. Call async endpoints synchronously:
c = TestClient(create_app(settings, answerer=a), raise_server_exceptions=False)
r = c.post("/api/ask", json=Q)
```

**Error Testing:**
```python
with pytest.raises(ProviderError) as e:
    OllamaProvider("http://x", "m", 1).generate("s", "u")
assert e.value.code == "provider_timeout"

with pytest.raises(IngestError, match="checksum"):
    ingest(settings)
```
Force an unexpected exception in a method by replacing it with a throwing lambda:
```python
a.answer = lambda q: (_ for _ in ()).throw(RuntimeError("secret path /home/x/.env key=sk-abcdef123456"))
```

**Adding a test for a new feature:**
1. Extend `PAGES` in `tests/conftest.py` only if new fixture text is needed (keep it synthetic; update page labels `9–N`).
2. Use `make_answerer` / `retriever` / `settings` fixtures; never construct real providers without monkeypatched `httpx.post`.
3. Assert on `status`/`reason` codes and on `fake.calls`.

---

*Testing analysis: 2026-12-11*
