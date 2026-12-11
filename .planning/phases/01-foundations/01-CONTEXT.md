# Phase 1: Foundations - Context

**Gathered:** 2026-12-12
**Status:** Ready for planning

<domain>
## Phase Boundary

The codebase is formatted, CI-guarded and free of dead code and import-time side effects, and it ships a committed prebuilt index, so that every later behaviour diff is readable and the baseline SHA describes clean code. Requirements: FND-01 to FND-07. This phase must be behaviour-neutral: nothing in the measured modules (`answer.py`, `retrieve.py`, `index.py`) may change what the system answers.

</domain>

<decisions>
## Implementation Decisions

### Lint & format policy (FND-01)
- **D-01:** `ruff format` line length is **120**.
- **D-02:** `ruff check` rule set is **E, F, I, B, UP**.
- **D-03:** Commit sequence is three commits: (1) add ruff config, (2) `ruff format` only (pure whitespace/wrapping), (3) lint fixes (import order, unused code, etc.). The format-only commit SHA is added to `.git-blame-ignore-revs`.

### CI & committed-index gate (FND-02, FND-03)
- **D-04:** CI uses `astral-sh/setup-uv` and `uv sync --locked` (fails if `uv.lock` drifts), on `ubuntu-latest`, with `poppler-utils` installed via apt. Steps: `ruff check`, `ruff format --check`, `pytest -rs`. Runs on every push and PR; README shows a CI badge.
- **D-05:** The committed-index staleness check is a **non-skippable pytest** asserting `meta.json`'s fingerprint equals `corpus_fingerprint()`. It covers `corpus.json` edits and `CHUNKER_VERSION` bumps. No PDF download or full rebuild diff in CI.
- **D-06:** In CI, **any skipped test fails the run** (e.g. `CI=1` makes conftest convert skips to failures); `-rs` still prints reasons.
- **D-07:** `data/index/chunks.jsonl` and `meta.json` are committed: remove the `data/index/` ignore from `.gitignore` (keep `data/usage.json` and `data/raw/*.pdf` ignored).

### Env loading, AUTO_INGEST & logging (FND-04, FND-06, FND-07)
- **D-08:** Remove the import-time `_load_dotenv(...)` call in `config.py`. Expose a public `load_env()` called only from entry points: `cli.main`, `evalrun.main`, `ingest.main` and `app_factory`. `Settings.from_env()` and importing `kb` have no side effects; tests never read a developer's `.env`.
- **D-09:** `AUTO_INGEST` setting **defaults on** (local dev keeps today's auto-rebuild). With `AUTO_INGEST=0` the app never calls ingest; a missing or stale index sets `startup_error` and the existing "run `kb.cli ingest`" 503 setup message is served. Documented in `.env.example`; production sets it to 0.
- **D-10:** A `configure_logging()` helper (level from `LOG_LEVEL`, default INFO; `key=value` format) is called at entry points beside `load_env()`. Provider error `detail` is wrapped in `redact()` **at each log call site**. A test asserts a fake API key never reaches `caplog`.

### Claude's Discretion
- **Manifest validation (FND-05):** strictness of the pydantic corpus model (e.g. whether to forbid extra fields). Constraints: a missing field raises a clear `IngestError`, non-http(s) URLs are rejected, and `load_corpus` must still return the raw dict so `corpus_fingerprint()` of the real manifest is unchanged (test it).
- **Dead code (FND-06):** whether `ingest(force)`, `state["retriever"]` and the unused `best` (`retrieve.py:29`) are removed or implemented; prefer removal unless something needs them.

</decisions>

<specifics>
## Specific Ideas

- Keep every change behaviour-neutral so the later baseline SHA describes clean code; no commits to measured modules beyond what these requirements need.

</specifics>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project scope
- `.planning/ROADMAP.md` §Phase 1 — goal and 5 success criteria
- `.planning/REQUIREMENTS.md` — FND-01..FND-07
- `.planning/PROJECT.md` — constraints (honesty, uv, no heavy infra)

### Codebase maps
- `.planning/codebase/CONVENTIONS.md` — naming, style, error-handling conventions
- `.planning/codebase/CONCERNS.md` — known issues
- `.planning/codebase/TESTING.md` — test layout and fixtures
- `CLAUDE.md` — project instructions (settings passed explicitly, British spelling, no `innerHTML`)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `corpus_fingerprint()` / `index_is_current()` in `src/kb/ingest.py`: fingerprint = sha256 of the manifest JSON plus `CHUNKER_VERSION`; basis for the CI staleness test.
- `redact()` in `src/kb/security.py`: use for provider error detail in logs.
- `load_retriever(settings, auto_ingest=True)` in `src/kb/retrieve.py`: already has the switch AUTO_INGEST should drive.

### Established Patterns
- Frozen `Settings` passed explicitly; override with `dataclasses.replace`.
- Startup degrades gracefully via `startup_error` / `provider_error` in `create_app`.
- Tests call `Settings.from_env()` (`tests/conftest.py`, `tests/test_evalset.py`).

### Integration Points
- `src/kb/config.py:22` import-time `_load_dotenv`.
- `src/kb/api.py` startup (`state` dict, `state["retriever"]`, `app_factory`).
- `.gitignore` line for `data/index/`; no `.github/` exists yet.

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 01-foundations*
*Context gathered: 2026-12-12*
