---
phase: 01-foundations
plan: 01
subsystem: tooling
tags: [ruff, lint, format, git-blame]
requires: []
provides:
  - ruff lint + format config (line-length 120, select E,F,I,B,UP)
  - clean lint/format baseline for later behaviour diffs
affects: [all later phases]
tech-stack:
  added: [ruff 0.17.7 (dev)]
  patterns: [three-commit config / format-only / lint-fix sequence]
key-files:
  created: [.git-blame-ignore-revs]
  modified: [pyproject.toml, uv.lock, src/kb/*.py, tests/*.py]
decisions:
  - "E501 ignored: formatter owns line length; remaining long lines are string literals in measured modules"
metrics:
  completed: 2026-12-12
---

# Phase 1 Plan 01: Ruff lint and format Summary

Ruff 0.17.7 added as a dev dependency and applied to the whole repo in three ordered commits, with retrieval results and built prompts for all 40 eval questions identical before and after.

## Commits

| Commit | SHA | Content |
| --- | --- | --- |
| 1 | 751282f | `chore(01-01): add ruff lint and format config` (pyproject.toml, uv.lock) |
| 2 | 952672ac05a4bfaec3a943174097a4aa557979e3 | `style(01-01): apply ruff format (formatting only)` (18 files, AST-equivalent) |
| 3 | 4538fe8 | `refactor(01-01): fix ruff lint findings (behaviour-neutral)` + `.git-blame-ignore-revs` |

## Package legitimacy checkpoint (Task 1)

User replied "approved". PyPI facts shown: name `ruff`, latest 0.17.7 (uploaded 2026-12-10), publisher Astral Software Inc., repo github.com/astral-sh/ruff. The metadata also lists "OpenAI" among maintainers; the user was told and still approved. Pinned `ruff>=0.17.7`.

## Verification

- `uv sync --locked`, `ruff check`, `ruff format --check` exit 0; `pytest -q`: 77 passed.
- AST comparison of every file in the format commit against its pre-format version: 0 differences.
- Behaviour snapshot (retrieval hits with all scores, status, unknown ids, sha256 of each built prompt, sha256 of SYSTEM_PROMPT) identical before / after format / after lint, when run with `PYTHONHASHSEED=0`.
- Thresholds untouched (`MIN_BM25_NORM = 0.2`, `MIN_SEMANTIC = 0.30`, 0.34 coverage). answer.py and index.py have no lint-fix diff. Removed: unused `best`, `ROOT` (retrieve.py), `json` (api.py).
- Snapshot scratch dir (not committed): `/tmp/tmp.vVUYIAsr0K` (`snap.py`, `before.json`, `after_format.json`, `after_lint.json`).
- Local, uncommitted setting applied: `git config blame.ignoreRevsFile .git-blame-ignore-revs`.

## Deviations from Plan

**1. [Rule 3 - Blocking] Snapshot nondeterminism.** Running the snapshot twice on identical code gave different last-digit floats in `bm25` / `bm25_norm` (set iteration order under hash randomization). The first `before.json` vs `after_format.json` comparison therefore differed even though the format was AST-identical. Fix: pinned `PYTHONHASHSEED=0` and regenerated `before.json` from the pre-format commit (`git archive 751282f src` into the scratch dir). All three snapshots then matched byte for byte. This is a pre-existing property of `index.py` (unordered set summation) and could matter for eval reproducibility. Logged here and not fixed, since index.py is a measured module.

**2. Test-only: `GOOD` in tests/test_api.py** converted from a lambda to a `def GOOD(s, u)` (kept uppercase name so call sites are unchanged).

**3. FakeProvider UP031** fixed with string concatenation (not f-string, because of literal braces); output is byte-identical.

Minor: `grep -c 'name = "ruff"' uv.lock` returns 3 rather than 1 (package entry plus dev-dependency metadata); `uv sync --locked` passes.

## Known Stubs

None.

## Self-Check: PASSED

Commits 751282f, 952672a, 4538fe8 present in `git log`; `.git-blame-ignore-revs` contains the format SHA.
