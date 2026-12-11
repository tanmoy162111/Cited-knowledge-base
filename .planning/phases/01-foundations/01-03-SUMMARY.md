---
phase: 01-foundations
plan: 03
subsystem: ingest
tags: [pydantic, manifest, validation, fingerprint]
requires: [01-02]
provides:
  - load_corpus validates the manifest via private pydantic models and returns the raw dict
affects: [ingest, api]
key-files:
  modified: [src/kb/ingest.py, tests/test_ingest.py]
decisions:
  - "Extra manifest fields are allowed (pydantic default ignore): the real manifest carries short_title and future descriptive metadata must not break ingestion"
  - "load_corpus returns the original dict, never model_dump, so corpus_fingerprint is unchanged"
requirements-completed: [FND-05]
metrics:
  completed: 2026-12-12
---

# Phase 1 Plan 03: Manifest validation Summary

`load_corpus` now validates the corpus manifest with pydantic (`_Section`, `_Document`, `_Manifest`) and raises `IngestError` naming the field path (e.g. `documents.0.title: missing field`). Only http(s) URLs with a host pass, page numbers are `StrictInt`, and the raw dict is returned so the fingerprint of the real manifest stays `ace8aed1...151bd` (pinned by a regression test).

## Commits

- test RED: failing manifest validation tests
- b5a23d7: pydantic validation in load_corpus
- test: pinned real-manifest fingerprint regression

## Verification

- `pytest -q`: 118 passed (96 before); ruff check and format clean.
- `python -m kb.cli status` prints `index current`.
- answer.py, retrieve.py, index.py untouched.

## Deviations from Plan

None. The plan was executed as written.

## Known Stubs

None.

## Self-Check: PASSED
