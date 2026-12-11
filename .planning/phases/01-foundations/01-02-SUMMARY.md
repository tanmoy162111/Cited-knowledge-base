---
phase: 01-foundations
plan: 02
subsystem: config
tags: [config, logging, env, auto-ingest, redaction]
requires: [01-01]
provides:
  - load_env() / configure_logging() / DOTENV_PATH in kb.config
  - Settings.auto_ingest (AUTO_INGEST) and Settings.log_level (LOG_LEVEL)
  - hermetic test environment (no developer .env)
affects: [api, cli, evalrun, ingest]
key-files:
  created: [tests/test_config.py]
  modified: [src/kb/config.py, src/kb/api.py, src/kb/cli.py, src/kb/evalrun.py, src/kb/ingest.py, tests/conftest.py, tests/test_api.py, .env.example]
decisions:
  - ".env is loaded only by cli.main, evalrun.main, ingest.main and api.app_factory"
  - "configure_logging touches only the kb logger (named idempotent handler, no basicConfig)"
requirements-completed: [FND-04, FND-06, FND-07]
metrics:
  completed: 2026-12-12
---

# Phase 1 Plan 02: Explicit env and logging Summary

The import-time .env side effect is gone: entry points call `load_env()` and `configure_logging()` explicitly, `AUTO_INGEST=0` provably never ingests, and provider setup errors reach logs only through `redact()`.

## Commits

- 845aa0e: config.py (load_env, configure_logging, auto_ingest, log_level), test_config.py, conftest isolation, .env.example
- 5d152a3: entry-point wiring, AUTO_INGEST in api/evalrun, redacted logging, removal of `ingest(force)` and `state["retriever"]`

## Verification

- `pytest -q`: 96 passed (77 before); `ruff check` and `ruff format --check` clean.
- `python -m kb.cli status` prints `index current`.
- answer.py, retrieve.py, index.py untouched.
- Subprocess sandbox test confirms importing all modules and `Settings.from_env()` leave a repo-root .env unread.

## Deviations from Plan

None. The plan was executed as written.

## Known Stubs

None.

## Self-Check: PASSED
