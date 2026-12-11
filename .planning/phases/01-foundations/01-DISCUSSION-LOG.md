# Phase 1: Foundations - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-12
**Phase:** 1-Foundations
**Areas discussed:** Lint & format policy, CI & committed-index gate, Env loading / AUTO_INGEST / logging

---

## Lint & format policy

| Question | Options | Selected |
|----------|---------|----------|
| Line length | 120 / 100 / 150 / You decide | 120 |
| Lint rules | E,F,I,B,UP / defaults only / broad +SIM,C4,PTH,RUF | E,F,I,B,UP |
| Commit order | Three commits / Two commits / You decide | Three commits |

## CI & committed-index gate

| Question | Options | Selected |
|----------|---------|----------|
| Index gate strictness | Fingerprint test / fingerprint + full rebuild diff / fingerprint + manual script | Fingerprint test |
| CI setup | setup-uv + `uv sync --locked` / setup-python + uv / matrix | setup-uv + `--locked` |
| Skips in CI | Fail on any skip / allow, report -rs / fail only staleness test | Fail on any skip |

## Env loading, AUTO_INGEST & logging

| Question | Options | Selected |
|----------|---------|----------|
| .env loading | `load_env()` at entry points / `from_env(load_dotenv=...)` flag / uv `--env-file` | `load_env()` at entry points |
| AUTO_INGEST | default on, off = setup message / default off / default on, off = crash | default on, off = setup message |
| Logging | `configure_logging()` + redact at call site / redact in ProviderError / global filter | `configure_logging()` + redact at call site |

---

## Claude's Discretion

- Manifest validation strictness (FND-05) and dead-code removal vs implementation (FND-06) — area not selected for discussion.

## Deferred Ideas

None.
