# Coding Conventions

**Analysis Date:** 2026-12-11

Python 3.14 package `kb` under `src/kb/` (FastAPI + numpy/scikit-learn + httpx), plus a dependency-free vanilla JS UI in `src/kb/web/`. No linter or formatter is configured; conventions below are inferred from the code and should be followed by hand.

## Naming Patterns

**Files:**
- Short, lowercase, single-word module names by responsibility: `src/kb/ingest.py`, `src/kb/index.py`, `src/kb/retrieve.py`, `src/kb/answer.py`, `src/kb/llm.py`, `src/kb/security.py`, `src/kb/api.py`, `src/kb/cli.py`, `src/kb/config.py`, `src/kb/evalset.py`, `src/kb/evalrun.py`.
- Web assets: `src/kb/web/index.html`, `src/kb/web/app.js`, `src/kb/web/styles.css`.
- Tests: `tests/test_<area>.py` (e.g. `tests/test_providers_security.py` groups two small areas).

**Functions:**
- `snake_case`, verb-first: `load_corpus`, `extract_page_texts`, `validate_question`, `build_user_prompt`, `make_provider`, `load_retriever`, `index_is_current`.
- Predicates read as questions: `index_is_current`, `quote_in_text`, `has_unknown_identifier`.
- Private helpers prefixed with `_`: `_load_dotenv`, `_float_or_none` (`src/kb/config.py`), `_escape`, `_related`, `_base`, `_verify` (`src/kb/answer.py`), `_bm25`, `_semantic` (`src/kb/index.py`).
- Factories named `make_*` / `create_*`: `make_provider` (`src/kb/llm.py`), `create_app` / `app_factory` (`src/kb/api.py`).
- British spelling is used in identifiers and text: `normalise`, `summarise`, `licence`. Keep it consistent.

**Variables:**
- `snake_case`; short local names are common and accepted (`s` for settings, `r` for response, `c` for chunk/citation, `h` for hit, `q` for question, `exc` for exceptions, `t0` for start time).
- Module constants in `UPPER_SNAKE_CASE`: `CHUNKER_VERSION`, `MAX_CHUNK_CHARS`, `MIN_PAGE_CHARS`, `MAX_PDF_BYTES` (`src/kb/ingest.py`); `MIN_BM25_NORM`, `MIN_SEMANTIC` (`src/kb/retrieve.py`); `REFUSAL_TEXT`, `SYSTEM_PROMPT` (`src/kb/answer.py`); `SECURITY_HEADERS`, `EXAMPLES` (`src/kb/api.py`).
- Compiled regexes are private module constants with a leading underscore: `_NOISE`, `_RUN_IN` (`src/kb/ingest.py`), `_TOKEN` (`src/kb/index.py`), `_WS`, `_NUM` (`src/kb/answer.py`), `_CONTROL`, `_SECRET_LIKE` (`src/kb/security.py`).
- Tuple-assignment of several attributes in `__init__` is the norm: `self.host, self.model, self.timeout_s = host.rstrip("/"), model, timeout_s`.

**Types:**
- `PascalCase` classes: `Settings`, `Chunk`, `IngestReport`, `Hit`, `HybridIndex`, `Retriever`, `Retrieval`, `Answerer`, `AnswerResult`, `Citation`, `LLMResult`, `OllamaProvider`, `AnthropicProvider`, `FakeProvider`.
- Exceptions end in `Error` or describe the failure: `IngestError`, `ProviderError`, `InvalidQuestion`.
- Private pydantic models for parsing untrusted model output are underscored: `_Cite`, `_ModelOut` (`src/kb/answer.py`).
- Status/reason values are lowercase snake_case string literals, documented with an inline comment on the field: `status: str  # "answered" | "refused" | "error"` (`src/kb/answer.py`), `status: str  # "ok" | "no_evidence" | "unknown_identifier"` (`src/kb/retrieve.py`).

## Code Style

**Formatting:**
- No formatter configured (no ruff/black/isort/editorconfig in `pyproject.toml` or repo root).
- 4-space indentation, double-quoted strings, f-strings for interpolation.
- Long lines are tolerated (up to ~300 chars in `src/kb/api.py` / `src/kb/answer.py`). Prefer keeping new lines under ~150 chars, wrapping long dict/call arguments with hanging indentation aligned to the opening bracket as in `src/kb/llm.py`.
- Every module starts with a one-line docstring summarising its role, then `from __future__ import annotations`:
```python
"""Request controls: input validation, per-client rate limit, hard daily cap, log hygiene."""
from __future__ import annotations
```
- Use modern type syntax everywhere: `list[str]`, `dict[str, dict]`, `float | None`, `tuple[str, str]`.
- Section separators inside a class are allowed: `# ------------------------------------------------------------------ query handling` (`src/kb/index.py`).

**Linting:**
- Not configured. No type checker (mypy/pyright) is configured. Type hints are still expected on all public function signatures and dataclass fields.

## Import Organization

**Order:**
1. `from __future__ import annotations`
2. Standard library (`import x` lines, then `from x import y`), alphabetical
3. Third-party (`fastapi`, `httpx`, `numpy as np`, `pydantic`, `sklearn`)
4. Local package imports using relative form: `from .config import Settings`, `from .ingest import IngestError, load_corpus`

Groups separated by a blank line. Example from `src/kb/api.py`:
```python
import hashlib
import json
import logging
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from .answer import Answerer
from .config import Settings
```

**Path Aliases:**
- None. Inside `src/kb/` always use relative imports (`from .llm import ...`). Tests import the package absolutely (`from kb.answer import ...`) because `pyproject.toml` sets `pythonpath = ["src"]`.
- Dependency direction: `config` <- `ingest` <- `index` <- `retrieve` <- `answer` <- `api`/`evalrun`. `llm` depends only on `config`. Retrieval code must never import a provider SDK (stated in `src/kb/llm.py` docstring).

## Error Handling

**Patterns:**
- One domain exception per layer, raised with a human-readable message:
  - `IngestError` (`src/kb/ingest.py`) for corpus/PDF/index problems.
  - `ProviderError(code, message, detail)` (`src/kb/llm.py`): `code` is a machine-readable reason safe to return to clients, `message` is user-friendly, `detail` is for logs only and must never contain secrets.
  - `InvalidQuestion(ValueError)` (`src/kb/security.py`) for user input.
- Always chain wrapped exceptions with `from exc`:
```python
except httpx.TimeoutException as exc:
    raise ProviderError("provider_timeout", "The language model took too long to respond.", type(exc).__name__) from exc
```
- Map third-party errors to domain errors at the boundary (httpx -> `ProviderError` in `src/kb/llm.py`; `subprocess.TimeoutExpired` -> `IngestError` in `src/kb/ingest.py`).
- Business outcomes are values, not exceptions: `Answerer.answer` returns an `AnswerResult` with `status` in `answered | refused | error` and a `reason` code (`missing_citation`, `invalid_citation`, `quote_not_in_source`, `unsupported_numbers`, `model_declined`, `model_output_invalid`, `no_evidence`, `unknown_identifier`, provider codes). Add new failure modes as new `reason` strings, not new exception types.
- Accumulate-then-fail: `ingest()` collects `report.errors` / `report.warnings` in `IngestReport` and raises a single `IngestError("; ".join(report.errors))` at the end rather than half-succeeding (`src/kb/ingest.py`).
- Lenient parsing returns `None` instead of raising: `parse_model_json`, `verified_quote` (`src/kb/answer.py`), `_float_or_none` (`src/kb/config.py`), `DailyCap._load` returns `{}` on `(OSError, ValueError)`.
- API layer (`src/kb/api.py`): return `JSONResponse({"status": "error", "reason": <code>, "message": <friendly text>}, status_code=...)`. Codes used: 400 invalid input, 429 rate limit/daily cap, 503 index/provider unavailable, 500 internal. Catch-all `except Exception` blocks log only `type(exc).__name__` (or `redact(str(exc))`) and never echo internals to the client.
- Startup degrades gracefully: `create_app` stores `startup_error` / `provider_error` in a `state` dict and serves a setup message instead of crashing.
- CLIs return integer exit codes from `main(argv) -> int` and print errors to `sys.stderr`; invoked via `raise SystemExit(main())` (`src/kb/cli.py`, `src/kb/evalrun.py`).

## Logging

**Framework:** stdlib `logging`, single logger `log = logging.getLogger("kb")` in `src/kb/api.py`. No logging configuration is set in code (uvicorn's defaults apply).

**Patterns:**
- `key=value` style with `%`-format args (not f-strings):
```python
log.info("ask status=%s reason=%s q_len=%d q_hash=%s ms=%d", result.status, result.reason, len(question),
         hashlib.sha256(question.encode()).hexdigest()[:10], (time.perf_counter() - t0) * 1000)
```
- Never log raw question text, API keys or exception messages unredacted. Log a truncated SHA-256 hash of user text and pass any free text through `redact()` from `src/kb/security.py`.
- CLI tools (`src/kb/cli.py`, `src/kb/evalrun.py`, `src/kb/ingest.py:main`) use `print()` to stdout for results/progress and `print(..., file=sys.stderr)` for errors.

## Comments

**When to Comment:**
- Explain *why* or a security/correctness invariant, usually as a trailing inline comment:
  - `except Exception as exc:  # never leak internals to the client` (`src/kb/api.py`)
  - `if label not in text:  # the printed page number must match the label we will cite` (`src/kb/ingest.py`)
  - `return 0.0  # local inference: no per-token charge (electricity not counted)` (`src/kb/llm.py`)
- Tuning constants get a block comment describing rationale and what they were tuned on (`MIN_BM25_NORM` in `src/kb/retrieve.py`).
- Dataclass fields get inline comments describing units/ranges (`Hit` in `src/kb/index.py`).

**Docstrings:**
- Module docstring required on every module (one line, or a short paragraph for complex modules like `src/kb/index.py`, `src/kb/ingest.py`).
- Function/class docstrings are short, one-line, plain prose, used where behaviour is non-obvious: `"""Return one text string per PDF page in [first, last] (1-based, inclusive)."""`. No Google/NumPy-style param sections.
- Mark test doubles loudly in docstrings: `"""TEST DOUBLE. Never a real model. ..."""` (`FakeProvider`).

## Function Design

**Size:** Most functions are 5-40 lines. Orchestrators (`ingest` in `src/kb/ingest.py`, `Answerer._verify` in `src/kb/answer.py`, `create_app` in `src/kb/api.py`) run 50-70 lines; avoid growing them further and extract helpers instead.

**Parameters:**
- Pass the frozen `Settings` dataclass (`src/kb/config.py`) rather than reading `os.environ` in business code. Only `Settings.from_env()` reads env vars.
- Inject dependencies through constructors/params to keep code testable: `RateLimiter(per_minute, clock=time.monotonic)`, `DailyCap(cap, path, today=date.today)`, `Answerer(retriever, provider, corpus_docs)`, `create_app(settings=None, answerer=None)`, `main(argv=None)`.
- Override settings with `dataclasses.replace(settings, field=value)`, never by mutation.

**Return Values:**
- Return dataclasses for structured results (`AnswerResult`, `Retrieval`, `Hit`, `LLMResult`, `IngestReport`, `Chunk`).
- Use `X | None` for "not available"; never guess a value (e.g. `AnthropicProvider.cost_usd` returns `None` when price is unknown).
- Expose a sanitised public view explicitly: `AnswerResult.public()` strips `raw_model_text` before serialisation.

## Module Design

**Exports:** No `__all__`. Everything at module top level is importable; underscore prefix marks private names.

**Barrel Files:** Not used. `src/kb/__init__.py` contains only the package docstring. Import from the defining module (`from kb.llm import ProviderError`).

**Interfaces:** Use `typing.Protocol` for pluggable components (`LLMProvider` in `src/kb/llm.py`) with class-level `name`, `model`, `is_test_double` attributes and methods `generate(system, user) -> LLMResult`, `cost_usd(r) -> float | None`. Register new providers in `make_provider()`.

## Frontend (src/kb/web/)

- Plain ES2020+, `"use strict";`, no framework, no build step.
- Never use `innerHTML`; build DOM with the `el(tag, attrs, ...kids)` helper and `textContent` (`src/kb/web/app.js`). `tests/test_api.py` asserts `innerHTML` is absent from `app.js`.
- No inline scripts/styles: the CSP in `SECURITY_HEADERS` (`src/kb/api.py`) is `script-src 'self'; style-src 'self'`.
- `camelCase` for JS functions/variables (`loadCollection`, `updateCount`, `maxChars`); kebab-case element ids/classes (`ask-form`, `coll-meta`).

---

*Convention analysis: 2026-12-11*
