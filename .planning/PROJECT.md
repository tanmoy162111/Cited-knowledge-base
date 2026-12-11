# Sourcebook — Cited-Answer Knowledge Assistant

## What This Is

Sourcebook is a portfolio prototype that answers questions only from a defined set of real documents (currently three chapters of the USDA Forest Service *Wood Handbook*, FPL-GTR-282). Every answer carries citations that are checked in code, and the assistant refuses when the documents do not establish the answer. This milestone turns it from a working prototype into a **finished portfolio piece**: real, measured evaluation numbers, an honest layered case study, a hardened live demo, and a codebase knowledge graph the author can use to explain the whole system in interviews.

## Core Value

Every published claim about the system is backed by a real, reproducible measurement — answers are grounded and verified, and the numbers in the write-up are real.

## Requirements

### Validated

<!-- Inferred from the existing codebase (see .planning/codebase/). -->

- ✓ Offline ingestion: checksummed PDF → page-aware, section-labelled chunks via `pdftotext` (`src/kb/ingest.py`) — existing
- ✓ Hybrid retrieval (BM25 + LSA, RRF fusion) with an evidence gate, synonym expansion and unknown-identifier refusal (`src/kb/index.py`, `src/kb/retrieve.py`) — existing
- ✓ Provider-agnostic model adapter: Ollama, Anthropic, Fake test double, over raw httpx (`src/kb/llm.py`) — existing
- ✓ In-code verification: cited sources must have been retrieved, quotes must appear in the source, numbers must appear in the cited text (`src/kb/answer.py`) — existing
- ✓ FastAPI app with security headers/CSP, input limits, per-IP rate limit and daily request cap (`src/kb/api.py`, `src/kb/security.py`) — existing
- ✓ Responsive, keyboard-accessible web UI showing citations, quotes, passages and links to PDF pages (`src/kb/web/`) — existing
- ✓ 40-question evaluation dataset (30 answerable / 10 unanswerable) and runner (`src/kb/evalset.py`, `src/kb/evalrun.py`) — existing
- ✓ 77 passing pytest tests — existing

### Active

**Evaluation (baseline → fix → re-run)**
- [ ] Full 40-question baseline eval on local `qwen2.5:3b`, committed as an honest "before" report
- [ ] Fix eval measurement bugs first (latency mixes zero-latency refusals; wrong p95; non-JSON provider crash kills run)
- [ ] Failure analysis of baseline (false refusals from quote verifier, identifier regex, evidence gate)
- [ ] Fix verifier bugs: single-digit invented numbers bypass check; only first quote per source kept; tune quote matching against false refusals without loosening fabrication protection
- [ ] Final re-run meets relaxed thresholds: 0 fabricated/unsupported citations; ≥ 8/10 unanswerable refused; ≤ 35% false refusals on answerable

**Engineering polish**
- [ ] `/api/ask` no longer blocks the event loop (threadpool or async provider)
- [ ] CI (GitHub Actions) running pytest + ruff lint/format, with badge
- [ ] Code hygiene: dead params (`force`, `retriever` state, `best`), pydantic manifest validation, logging configuration, explicit `.env` loading

**Live demo**
- [ ] Publicly hosted demo using Anthropic Haiku, hardened: access token or equivalent, spend cap counted only on model calls, atomic/UTC daily cap, proxy-aware rate limiting
- [ ] Hosting platform chosen during planning (container host such as Fly.io/Render or VPS)

**Write-up**
- [ ] README placeholders filled (`RESULTS_PLACEHOLDER`, `LIMITS_PLACEHOLDER`) from real eval results and documented limits
- [ ] `docs/CASE_STUDY.md` — layered: TL;DR + results up top for hiring managers, technical depth (retrieval, verification design, eval methodology, failure analysis, before/after) below for engineers
- [ ] Clear statement that eval numbers come from local qwen2.5:3b while the live demo runs on Anthropic Haiku

**Codebase knowledge graph (built last, on final code)**
- [ ] Interactive visual HTML map: modules, key functions (~30–50), data files, call and data-flow edges; click a node to see what it does
- [ ] Written study guide: end-to-end request and ingest flows, key functions and their roles, where data lives (corpus.json, chunks.jsonl, meta.json, usage.json, eval dataset/results), design decisions, likely interview Q&A
- [ ] Queryable graph in `.planning/graphs/` (graphify)

### Out of Scope

- Expanding to more documents / a second corpus — milestone is finishing, not growing; corpus-specific constants stay
- Anthropic-based eval as the headline numbers — user chose local-only for free reproducibility (demo model stated separately)
- Exhaustive every-function graph — key functions only, to stay useful for explanation
- Vector database / persistent search service — unnecessary at 384 chunks
- Streaming responses — nice UX, not needed for portfolio completion
- Multi-worker / multi-replica scaling — single-process demo behind caps is sufficient

## Context

- Brownfield: codebase map in `.planning/codebase/` (ARCHITECTURE, CONCERNS, STACK, STRUCTURE, CONVENTIONS, TESTING, INTEGRATIONS) dated 2026-12-11.
- Only eval evidence so far: `docs/eval-iteration0-partial.log` — 3 of 40 questions, 2 failed as `false_refusal` / `quote_not_in_source`, ~50–65 s/question on CPU.
- Local full eval takes roughly 40+ minutes; runs should be scheduled accordingly (background).
- There are no database tables — all state is files: `data/corpus.json` (manifest), index `chunks.jsonl` + `meta.json`, `data/usage.json` (daily cap), eval dataset and `eval/results/`.
- Source PDF (104 MB) is git-ignored; real-corpus tests skip without it — matters for CI.
- Dev machine: Ubuntu, Ryzen 5 5500U CPU, 20 GB RAM, no GPU; uv, Docker available.
- Built for the "Beyond AI" portfolio; audience is hiring managers and engineers.

## Constraints

- **Eval model**: local `qwen2.5:3b` via Ollama — free and reproducible by anyone cloning the repo
- **Demo model**: Anthropic Haiku — CPU Ollama hosting too slow; spend must be capped and access controlled
- **Honesty**: never loosen verification thresholds without a fabricated-quote/number regression test; report baseline even if poor
- **Hardware**: CPU-only, ~1 min per question locally
- **Tech stack**: Python (uv), FastAPI, httpx, scikit-learn; no new heavy infra

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Headline eval on local qwen2.5:3b only | Free, reproducible | — Pending |
| Baseline → fix → re-run, publish both | Shows engineering improvement honestly | — Pending |
| Relaxed pass thresholds (0 fabricated, ≥8/10 refusals, ≤35% false refusals) | Fair to a 3B CPU model while keeping zero tolerance on fabrication | — Pending |
| Layered write-up (TL;DR then depth) | Serves hiring managers and engineers | — Pending |
| Live demo on Anthropic Haiku, host TBD in planning | Ollama on CPU host too slow | — Pending |
| Knowledge graph built last, three forms (visual, study guide, graphify) | Must reflect final code; used for interview prep | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd:transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd:complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-11 after initialization*
