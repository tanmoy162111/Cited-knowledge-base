# Stack Research

**Domain:** Finishing a cited-answer RAG portfolio project (Sourcebook). This covers eval tooling, the async fix, CI, hosting, access control and the codebase knowledge graph.
**Researched:** 2026-12-11
**Confidence:** HIGH for versions, model IDs and pricing (checked against PyPI, npm, GitHub releases and official docs on 2026-12-11). MEDIUM for the hosting choice and Turnstile details.

> Scope note: this file does not re-research the existing retrieval and LLM stack (BM25+LSA, httpx providers, scikit-learn, FastAPI 0.162, uvicorn 0.54, pydantic 2.14). It covers only what this milestone adds or changes.

---

## Critical finding (read first)

**The current Anthropic provider will fail against `claude-haiku-5-5`.** `src/kb/llm.py` (`AnthropicProvider.generate`) sends `"temperature": 0` and `"max_tokens": 700`. The official Haiku 5.5 migration guide says:
- **Leave out `temperature`, `top_p` and `top_k`.** Use prompting to shape behaviour instead. The overview page says "Omit `temperature`, `top_p`, and `top_k`." It does not say whether sending them returns a 400 or is ignored. Assume a 400 until a live smoke test proves otherwise.
- **Adaptive thinking is on by default**, and thinking tokens count toward `max_tokens`. With `max_tokens: 700` a response can stop with `stop_reason: "max_tokens"` after a thinking block and before any text. The code would then see empty text, which looks like a "non-JSON" failure.
- Use `"output_config": {"effort": "low"}` to keep thinking short on a simple extraction task. Raise `max_tokens` to around 2000.
- Handle `stop_reason: "refusal"`, which comes from Haiku 5.5's safety classifiers, and `stop_reason: "max_tokens"` explicitly.
- The code already selects text blocks by `type` rather than by position. That is correct and must stay.
- Haiku 5.5 uses the newer tokenizer, which counts about 30% more tokens than Haiku 4.5 for the same text. Recompute any cost estimate.

This must be fixed, with a respx-mocked request-body test plus one live smoke call, before any hosting work. Source: https://platform.claude.com/docs/en/models/haiku-5-5/migration-guide (HIGH).

---

## Recommended Stack

### Core Technologies (new or changed this milestone)

| Technology | Version | Purpose | Why Recommended | Confidence |
|------------|---------|---------|-----------------|------------|
| **Custom eval runner** (`src/kb/evalrun.py`, kept) | n/a | 40-question baseline and re-run on `qwen2.5:3b` | The headline metrics are all deterministic and computed in code: whether a citation was retrieved, whether the quote is in the source, whether numbers are supported, whether the system refused. None of them needs an LLM judge. RAGAS and DeepEval are built around LLM-as-judge metrics (faithfulness, answer relevancy, and so on). On CPU with a 3B model, the judge would be slower than the system under test (49–66 s per question already), noisy, and not reproducible. That would undercut the project's core value that every number is real and reproducible. | HIGH |
| **Python stdlib `statistics.quantiles(..., method="inclusive")`** | stdlib (3.14) | Correct p50 and p95 latency | The current `sorted(lat)[int(len*0.95)-1]` is an off-by-one, biased-low rank. `statistics.quantiles(lat, n=100, method="inclusive")[94]` gives linear interpolation (the same as `numpy.percentile` default) with no new dependency. Also: (a) compute latency only over questions where the model was called, and count pre-model refusals separately; (b) report `n` next to every percentile, because with about 30 samples p95 is effectively the second-largest value. | HIGH |
| **`starlette.concurrency.run_in_threadpool`** | Starlette 1.10.0 (already installed) | Stop `/api/ask` blocking the event loop | Wrap the whole `answerer.answer(question)` call, not just the HTTP call. Retrieval (numpy, the O(terms × chunks) Python BM25 loop) and quote verification (`difflib.SequenceMatcher` over page text, O(n·m)) are CPU-bound and would still block if only the provider were made async. This is a 1-line change. Sync providers, the eval runner and the CLI stay untouched. Verified in installed source: `run_in_threadpool` is `anyio.to_thread.run_sync` (default limiter: 40 threads). | HIGH |
| **`anyio.CapacityLimiter`** | anyio 4.15.1 (already installed) | Bound concurrent model calls | Use `anyio.to_thread.run_sync(fn, limiter=CapacityLimiter(2))` in place of the default 40-thread pool. This caps parallel Ollama or Haiku calls, so 10 simultaneous visitors cannot fan out spend or stall Ollama. It is the same mechanism as `run_in_threadpool`, plus a limiter. | HIGH |
| **GitHub Actions + `astral-sh/setup-uv`** | `astral-sh/setup-uv@v10` (latest v10.4.2, 2026-12-03); `actions/checkout@v7` (v7.0.1) | CI: lint, format check, tests | setup-uv installs uv and Python (`python-version: "3.14"`) and caches by `uv.lock` (`enable-cache: "auto"` default). `uv sync --locked` fails CI if the lockfile is stale. No separate `actions/setup-python` is needed. | HIGH |
| **Ruff** | 0.17.7 (2026-12-10) | Lint and format | One tool, already the uv/Astral ecosystem, and fast. Add it to the `dev` dependency group so local and CI versions match through `uv.lock`. Prefer this over `astral-sh/ruff-action` (v4.1.0): with `uv run ruff`, the version is pinned in one place. | HIGH |
| **Fly.io** (1 Machine, shared-cpu-1x 1 GB, 1 GB volume) | flyctl latest; Fly Machines | Public demo host | See "Hosting decision" below. About $6.70/mo always-on or much less with auto-stop/suspend, plus a $0.15/mo volume. It has a real persistent volume for `usage.json`, a trustworthy `Fly-Client-IP` header, a Dockerfile-based deploy and about 2 s cold start (stop) or a few hundred ms (suspend). | MEDIUM-HIGH |
| **Anthropic Claude Haiku 5.5** | Model ID `claude-haiku-5-5` (dateless, pinned snapshot, no separate alias; released 2026-10-07; retirement not before 2027-10-07) | Demo model | $0.10 / MTok input and $0.50 / MTok output for prompts up to 100k tokens ($0.50 / $2.50 above). The existing config default `claude-haiku-5-5` is correct. Set `ANTHROPIC_INPUT_USD_PER_MTOK=0.10` and `ANTHROPIC_OUTPUT_USD_PER_MTOK=0.50`. Haiku 4.5 (`claude-haiku-4-5`) costs 10x more ($1 / $5), so do not use it. | HIGH |
| **Cloudflare Turnstile** | Siteverify API `POST https://challenges.cloudflare.com/turnstile/v0/siteverify` | Bot gate on `/api/ask` | Recruiters get frictionless access, with no shared password to hand out, while scripted abuse is blocked. Tokens are single-use and valid for 300 s. It is verified server-side with the existing httpx (no new dependency). Free, and the site does not need to be on Cloudflare DNS (the free tier is from training data, so MEDIUM). | MEDIUM |
| **graphify (`graphifyy` on PyPI)** | 0.9.129 (2026-12-09); GSD tested range `>=0.4.0,<1.0` | Queryable graph in `.planning/graphs/` (`/gsd:graphify`) | This is what the GSD `/gsd:graphify` skill wraps. It does tree-sitter AST extraction for code: local and deterministic, no LLM. Outputs are `graph.json`, `graph.html` and `GRAPH_REPORT.md`, which GSD copies into `.planning/graphs/`. Not currently installed, and `graphify.enabled` is not set in `.planning/config.json`. | HIGH (versions), MEDIUM (GSD integration, see Pitfalls) |
| **Custom `scripts/build_codemap.py` (stdlib `ast`) + vis-network** | vis-network 10.1.7 (npm, 2026-12-09) | The curated interactive HTML map plus study guide (the portfolio artifact) | graphify's graph shows every symbol and is auto-clustered. The requirement is a curated 30–50 node map where clicking a node shows what it does, with data-file nodes (`corpus.json`, `chunks.jsonl`, `meta.json`, `usage.json`, eval files) and data-flow edges. No static analyzer infers data-flow-to-files. So: use a hand-written node manifest (id, label, kind, one-paragraph explanation, file:line), let `ast` auto-extract call edges *between curated nodes only* (so edges stay true to the code), hand-add data-flow edges, and emit one self-contained HTML file with vis-network inlined. vis-network has built-in click/select events, physics layout, groups and tooltips, which suits about 50 nodes with no build step. | HIGH (libs), MEDIUM (approach) |

### Supporting Libraries

| Library | Version | Purpose | When to Use | Confidence |
|---------|---------|---------|-------------|------------|
| `respx` | 0.23.1 | Mock httpx in tests | Regression tests that the Anthropic request body has **no `temperature`**, has `output_config.effort`, and has `max_tokens` ≥ 2000. Also tests for non-JSON provider bodies (the eval-crash bug), `stop_reason: refusal` and `stop_reason: max_tokens`. These test at the transport layer, so `llm.py` needs no seams added. Dev group only. | HIGH |
| `pytest-cov` | 7.1.0 | Coverage number for the README and case study | Optional. It gives a factual "N% coverage" line. Do not gate CI on a threshold. | HIGH |
| `pyan3` | 2.9.0 (2026-10-06; Python <3.16, >=3.10) | Cross-check call edges | Optional one-off. Run `pyan3 src/kb/*.py --uses --no-defines --dot` to sanity-check that the custom `ast` extractor didn't miss edges. Not a runtime or CI dependency. | MEDIUM |
| `pydantic` (existing) | 2.14.1 | Manifest validation (hygiene item) | Validate `data/corpus.json` with a `BaseModel` instead of dict access. It is already a dependency, so no `pydantic-settings` is needed. | HIGH |
| Ollama `format` = JSON schema | Ollama local 0.24.0 (latest 0.40.21) | Reduce non-JSON model output | Optional, **after** the baseline is committed. Pass `_ModelOut.model_json_schema()` as `format` instead of `"json"`. It is constrained decoding and can cut parse failures, but it changes the system under test, so it belongs in the "fix" step and must be named in the before/after write-up. | MEDIUM |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| `uv` | Env and lock | Host has 0.11.17; latest is 0.13.14. Pin the CI uv with `version:` in setup-uv, or leave it unpinned so it reads `required-version` from `pyproject.toml` if set. A local uv upgrade is fine; `uv.lock` format v1 stays compatible. |
| `poppler-utils` (apt) | `pdftotext` for **synthetic** ingest tests in CI | `tests/test_ingest.py` builds tiny PDFs via `conftest.make_pdf` and runs real `pdftotext`. CI must `sudo apt-get install -y poppler-utils`, otherwise those tests fail rather than skip. |
| Docker + `ghcr.io/astral-sh/uv` image | Build the Fly image | Use the official uv multi-stage pattern: `COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /uvx /bin/`, then `uv sync --locked --no-dev` on `python:3.14-slim`. |
| `flyctl` | Deploy | `fly launch --no-deploy`, then `fly volumes create data --size 1`, `fly secrets set ANTHROPIC_API_KEY=... TURNSTILE_SECRET=...`, then `fly deploy`. Then **`fly scale count 1`** (see Pitfalls). |
| Anthropic Console spend limit | Hard money ceiling | Set a workspace or org monthly spend limit (for example $10) **in addition to** the in-app cap. The in-app cap is a bug surface; the console limit is the backstop. (Feature from training data, MEDIUM; confirm in the Console.) |

---

## Installation

```bash
# Dev tooling (adds to [dependency-groups].dev and updates uv.lock)
uv add --dev ruff==0.17.7 respx==0.23.1 pytest-cov==7.1.0

# One-off analysis tools (NOT project deps)
uv tool install graphifyy==0.9.129        # GSD's graphify; provides `graphify` on PATH
uvx pyan3 --help                          # optional cross-check, run ad hoc

# Enable GSD graphify for this project
node /home/tanmoy/.claude/plugins/cache/gsd-plugin/gsd/3.4.5/bin/gsd-tools.cjs config-set graphify.enabled true
```

`pyproject.toml` additions:

```toml
[tool.ruff]
target-version = "py314"
line-length = 120          # codebase already uses long lines; avoid a 2,000-line reformat diff
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "SIM"]   # start modest; add rules only with fixes
```

CI workflow skeleton (`.github/workflows/ci.yml`):

```yaml
name: CI
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v10
        with:
          python-version: "3.14"
      - run: sudo apt-get update && sudo apt-get install -y poppler-utils
      - run: uv sync --locked
      - run: uv run ruff check .
      - run: uv run ruff format --check .
      - run: uv run pytest -q
```

The real-corpus tests (`test_evalset.py` with `needs_index`) already **skip** when the index isn't built, and they should keep skipping in CI. Do not download the 104 MB PDF in CI. It makes CI slow and dependent on a USDA server, and the real-corpus checks are exactly what the committed eval report proves. Make the skip visible: run pytest with `-rs` so the badge-backed CI log shows "N skipped: real index not built" honestly. Optionally add a `workflow_dispatch` job that downloads the PDF (checksum-verified against `corpus.json`, cached with `actions/cache@v6` keyed on the sha256) for occasional full runs. It is a nice-to-have, not required.

---

## Hosting decision

**Recommendation: Fly.io, a single Machine (shared-cpu-1x, 1 GB), a 1 GB volume mounted at `/data`, `auto_stop_machines = "suspend"`, `auto_start_machines = true`, `min_machines_running = 0`.**

| Option | Monthly cost (this app) | Cold start | Persistent file for `usage.json` | Client IP | Verdict |
|--------|------------------------|-----------|-------------------------------|-----------|---------|
| **Fly.io** | 1 GB always-on $6.70; 512 MB $3.69; per-second billing, so auto-stop cuts this a lot. Volume $0.15/GB. Card required ($5/mo usage allowance once a card is added). | About 2 s from stop; a few hundred ms from suspend (official docs). | Yes, a real volume | `Fly-Client-IP` (documented as the reliable header when no other proxy is in front) | **Pick.** |
| Render | Starter $7/mo (512 MB); disk $0.25/GB; free tier sleeps and has no disk | Free tier has a long spin-up (tens of seconds, from training data) | Paid only | `X-Forwarded-For` | Good second choice; slightly more cost, less control. |
| Railway | Hobby $5/mo incl. $5 usage; RAM $10/GB-mo; volume $0.15/GB | Free plan sleeps | Yes | `X-Forwarded-For` | Fine, but usage-metered RAM is harder to cap mentally. |
| Hugging Face Spaces | **Docker Spaces now need a paid plan (PRO)**; free CPU Basic sleeps; disk is not persistent | Sleep/wake | Not on free tier | proxied | Rejected. Not free any more for Docker, and no free persistence. |
| Cloud Run | Scale-to-zero cheap | Several seconds plus index build | No local persistence (needs GCS/Firestore) | `X-Forwarded-For` | Rejected. The file-based daily cap needs a real disk, and multiple instances break the single-process cap. |
| Small VPS (for example Hetzner) + Docker + Caddy 2.11.9 | Roughly €4–5/mo | None (always on) | Yes (host disk) | Caddy sets `X-Forwarded-For`; trust only Caddy | Cheapest always-on, but you own OS patching, firewall and TLS. Too much ops for a portfolio demo. |

Why Fly over Render: a real volume at the lowest tier, a documented client-IP header the client cannot spoof, about 2 s cold start, and per-second billing. The in-memory index rebuild at startup (TF-IDF+SVD over 384 chunks) is about 1 s, so cold start stays small. **Do not ingest in the container:** build `chunks.jsonl` and `meta.json` locally and `COPY` them into the image (they are git-ignored, so copy from the local build context or commit a release artifact). Call `load_retriever(..., auto_ingest=False)`. That keeps `pdftotext` and the 104 MB PDF out of the image. The UI already links to the external `download_url` for PDF pages.

**Proxy handling on Fly:** do not use uvicorn `--proxy-headers` with `--forwarded-allow-ips='*'`, because that trusts a client-supplied `X-Forwarded-For`. Instead, add a `TRUST_FLY_CLIENT_IP=true` setting: when it is set, the rate limiter keys on `request.headers["fly-client-ip"]`, and otherwise falls back to `request.client.host`. Uvicorn 0.54's `proxy_headers` default only trusts `127.0.0.1,::1` (verified in installed `uvicorn/config.py`), which is safe but on Fly yields the proxy IP. That would make all visitors share one bucket.

**Spend math (Haiku 5.5):** the prompt is about 5 passages plus the system prompt, roughly 3–4k input tokens, and about 500–1,500 output tokens including low-effort thinking. That is roughly $0.0004 input + $0.0005 output, about **$0.001 per question**. A 200/day cap gives a worst case of about $0.20/day, or about $6/month. A console spend limit of $10/mo is a safe backstop. (Estimate; MEDIUM. Measure real `usage` from the first 20 calls and put that figure in the README.)

---

## Access control decision

**Recommendation: three layers, from most to least important.**
1. **Hard money caps (required):** an in-app daily cap counted **only on actual model calls** (not on refusals before the model), with atomic writes (`os.replace` of a temp file, a `threading.Lock` around read-modify-write, now needed because handlers run in threads) and UTC day boundaries. Add an Anthropic Console spend limit on top.
2. **Cloudflare Turnstile on `/api/ask` (default on in the hosted demo):** no friction for recruiters, and it blocks scripted spending. Verify server-side with the existing `httpx` against `siteverify` before calling the model. **CSP must be widened:** `script-src` and `frame-src` need `https://challenges.cloudflare.com`, and `src/kb/security.py` sets a strict CSP. Make it config-driven (`TURNSTILE_SITE_KEY` / `TURNSTILE_SECRET`; disabled when unset, so local dev and tests are unaffected).
3. **Optional shared token (`DEMO_ACCESS_TOKEN`)** as a kill-switch mode: if set, require `Authorization: Bearer <token>`, compared with `hmac.compare_digest`. Use this if Turnstile is abused, or for a private interview link.

Rejected: **HTTP Basic auth**, because it gives an ugly browser modal, credentials end up in shared links, and it blocks the "anyone can try it" portfolio value. **User accounts/OAuth** are out of scope.

---

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| Custom eval runner | RAGAS 0.4.4 | If you later add an Anthropic-judged "answer quality" metric as a *secondary* number. Never for the headline citation and refusal metrics. |
| Custom eval runner | DeepEval 4.3.7 | If you wanted pytest-style LLM assertions in CI with a hosted judge. Not appropriate for free, local, reproducible numbers. |
| `run_in_threadpool` around `answer()` | `httpx.AsyncClient` providers | Only with many concurrent users or streaming. It would require async-ifying `Answerer`, the eval runner and the CLI. It also still leaves CPU-bound retrieval and verification blocking, which would then need `run_in_threadpool` anyway. More churn for less benefit. |
| `run_in_threadpool` | Declaring the route `def ask(...)` (sync) | Equivalent (FastAPI auto-threadpools sync routes), but the explicit wrap keeps the async rate-limit and cap logic on the loop and makes the intent obvious in an interview. Either is acceptable. |
| `uv run ruff` from the lock | `astral-sh/ruff-action@v4` | If you want lint annotations without syncing the env. Versions would then be pinned in two places. |
| Fly.io | Render Starter | If you don't want to give Fly a card, or prefer a dashboard-first PaaS. |
| Fly.io | VPS + Caddy | If you will host several projects on one box anyway. |
| vis-network 10.1.7 | Cytoscape.js 3.35.1 | If you need compound (nested) nodes, for example module boxes containing function nodes. A good alternative; slightly more config for a click-to-describe panel. |
| vis-network | D3 7.9.2 force graph | If you want full visual control and accept writing your own zoom, drag, labels and selection code. Too much code for the value here. |
| Custom `ast` extractor | pyan3 2.9.0 as the primary tool | If you wanted every-function graphs. Its output is exhaustive DOT, not a curated, explained map, so it doesn't meet the "key functions only, click to see what it does" requirement. |

---

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| `temperature` / `top_p` / `top_k` in Haiku 5.5 requests | Official migration guide: leave them out; probably a 400 (unconfirmed) | Prompting; `output_config.effort: "low"` |
| `max_tokens: 700` on Haiku 5.5 | Thinking tokens count toward it, so you get an empty text and a false "non-JSON" | `max_tokens` around 2000 plus low effort, and handle `stop_reason` |
| `claude-haiku-4-5` / `claude-3-5-haiku-*` | 4.5 is 10x the price; 3.5 is retired | `claude-haiku-5-5` |
| RAGAS / DeepEval as the headline metric | LLM-judge noise on a 3B CPU model; not reproducible; adds heavy dependencies (LangChain-style stacks) | Deterministic in-code metrics (already built) |
| `sorted(lat)[int(n*0.95)-1]` | Biased-low, off-by-one rank; mixes zero-latency refusals | `statistics.quantiles(..., method="inclusive")` over model-called questions, and report `n` |
| Downloading the 104 MB PDF in every CI run | Slow, flaky (external USDA host), pointless (eval report covers it) | Skip real-corpus tests (`-rs` to show it); optional manual workflow |
| uvicorn `--forwarded-allow-ips='*'` | Trusts a client-forged `X-Forwarded-For`, which defeats per-IP limits | `Fly-Client-IP` behind a setting |
| `fly launch` defaults left as-is | Fly may create 2 Machines for availability; with per-Machine volumes that means **two independent `usage.json` files, so the cap is doubled**, and the in-memory limiter splits too (training-data knowledge, MEDIUM) | `fly scale count 1` and verify with `fly machines list` |
| Hugging Face Docker Spaces | Need a paid plan now; no free persistent disk | Fly.io |
| `code2flow` | Last release 2.5.1 in Jan 2023; unmaintained | stdlib `ast` (plus pyan3 to cross-check) |
| `pyvis` | 0.3.2 from Feb 2023; wraps an old vis-network | vis-network 10.1.7 directly |
| Loading vis-network from a CDN at view time | The study map should work offline and in a repo checkout; also clashes with a strict CSP if served by the app | Inline the minified UMD build into the single HTML file (pin 10.1.7, record the sha256) |
| graphify on the whole repo without `--code-only` | `data/raw/*.pdf` and docs would trigger graphify's LLM semantic pass (cost, nondeterminism, and the 104 MB PDF) | Code-only extraction scoped to `src/` (and `tests/` if wanted) |

---

## Stack Patterns by Variant

**If the live smoke test shows Haiku 5.5 still produces malformed JSON at `effort: low`:**
- Use Anthropic structured outputs (the migration guide recommends it for output format), with the `_ModelOut` JSON schema.
- This keeps the "no SDK" rule (it is a request-body field over raw httpx). Verify the exact field name in https://platform.claude.com/docs/en/build-with-claude/structured-outputs during the demo phase (not verified here).

**If Turnstile is judged too much work for the milestone:**
- Ship with `DEMO_ACCESS_TOKEN` mode plus caps. Put a "request a demo link" line in the README.
- This is less recruiter-friendly, but just as safe.

**If the user refuses to give Fly a card:**
- Use Render Starter ($7) plus a $0.25/GB disk. Key the rate limiter on the leftmost `X-Forwarded-For` entry only after confirming Render overwrites it (needs verification in that phase).

---

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|-----------------|-------|
| `astral-sh/setup-uv@v10` | `python-version: "3.14"` | Sets `UV_PYTHON`; uv downloads managed CPython 3.14 on the runner. |
| ruff 0.17.7 | `target-version = "py314"` | Ruff supports the 3.14 syntax target. |
| respx 0.23.1 | httpx 0.28.1 (locked) | httpx latest is 0.29.0. **Don't bump httpx this milestone** unless respx is confirmed compatible (check the respx changelog if you upgrade). |
| graphifyy 0.9.129 | GSD 3.4.5 graphify wrapper (tested `>=0.4.0,<1.0`) | In range. `graphify --version` is used for detection. |
| pyan3 2.9.0 | Python `<3.16,>=3.10` | Works on 3.14; run it via `uvx`. |
| Starlette 1.10.0 | `run_in_threadpool` | Still present and not deprecated (only `run_until_first_complete` is deprecated). |
| FastAPI 0.162.0 (locked) | Latest 0.167.0 | No need to upgrade for this milestone. If you do, run the full test suite, because Starlette pins move with FastAPI. |
| uvicorn 0.54.0 (locked) | Latest 0.56.0 | Same as above; not required. |
| Docker `python:3.14-slim` | uv 0.13.14 image | Use `uv sync --locked --no-dev`, and set `UV_COMPILE_BYTECODE=1` for faster startup. |

---

## Pitfalls specific to this stack (for PITFALLS.md and the roadmap)

1. **The Haiku 5.5 request shape is wrong today** (see Critical finding). It blocks the demo phase. Fix it first with respx tests.
2. **GSD graphify wiring is fragile in this install:** the skill text calls `$HOME/.claude/get-shit-done/bin/gsd-tools.cjs`, but that path **does not exist** on this machine. The real path is `/home/tanmoy/.claude/plugins/cache/gsd-plugin/gsd/3.4.5/bin/gsd-tools.cjs`. The skill also says "spawn graphify-builder agent", but **no `gsd-graphify-builder` agent exists** in the plugin's `agents/` directory. Fallback that always works: `graphify` CLI with code-only extraction on `src/`, then copy `graphify-out/{graph.json,graph.html,GRAPH_REPORT.md}` into `.planning/graphs/`, then run `gsd-tools.cjs graphify status` to confirm GSD can read it. Flag this for the graph phase.
3. **Threads plus a file-based cap is a new race:** once `/api/ask` runs in the threadpool, two requests can read-modify-write `usage.json` concurrently. Add the lock and atomic replace in the same phase as the async fix, not later.
4. **CSP vs Turnstile:** the strict CSP in `security.py` will silently block the widget. Add CSP tests for both the enabled and disabled states.
5. **Fly volumes are per-Machine:** with more than one Machine the cap is duplicated. Pin the count to 1.
6. **The index must ship in the image:** `data/index/` is git-ignored. A naive Docker build has no index, and `auto_ingest=True` would try to run `pdftotext` on a missing PDF at startup.
7. **The "eval on qwen, demo on Haiku" disclosure** must appear in the README and case study. Haiku's behaviour (refusal rate, quote fidelity) will differ, and the demo has no measured numbers. Optionally run a small, clearly labelled Haiku spot-check (about 10 questions for about $0.01) as a secondary table.

---

## Sources

- Anthropic models overview (IDs, pricing, Haiku 5.5): https://platform.claude.com/docs/en/about-claude/models/overview (HIGH)
- Anthropic pricing (Haiku 5.5 $0.10/$0.50 ≤100k; batch; caching): https://platform.claude.com/docs/en/about-claude/pricing (HIGH)
- Haiku 5.5 overview ("Omit temperature, top_p, top_k"; adaptive thinking default): https://platform.claude.com/docs/en/models/haiku-5-5/overview (HIGH)
- Haiku 5.5 migration guide (thinking counts toward max_tokens, effort, refusal stop_reason, structured outputs): https://platform.claude.com/docs/en/models/haiku-5-5/migration-guide (HIGH)
- Fly.io pricing: https://docs.fly.io/about/pricing (HIGH)
- Fly.io request headers (`Fly-Client-IP`): https://docs.fly.io/networking/request-headers (HIGH)
- Fly.io autostop/autostart (stop about 2 s, suspend a few hundred ms): https://docs.fly.io/launch/autostop-autostart (HIGH)
- Render pricing: https://render.com/pricing (HIGH for prices; free-tier spin-down detail is from training data, LOW)
- Railway plans: https://docs.railway.com/reference/pricing/plans (HIGH)
- Hugging Face Spaces overview (Docker Spaces need a paid plan; non-persistent disk): https://huggingface.co/docs/hub/spaces-overview (HIGH)
- Cloudflare Turnstile server-side validation: https://developers.cloudflare.com/turnstile/get-started/server-side-validation/ (HIGH for API; free-plan claim MEDIUM)
- setup-uv README (v10.4.2, `python-version`, `enable-cache`): `gh api repos/astral-sh/setup-uv/readme` (HIGH)
- graphify README (outputs, tree-sitter local, `--code-only`, `uv tool install graphifyy`): `gh api repos/Graphify-Labs/graphify/readme` (HIGH)
- GSD graphify implementation: `/home/tanmoy/.claude/plugins/cache/gsd-plugin/gsd/3.4.5/bin/lib/graphify.cjs`, `skills/graphify/SKILL.md` (HIGH, local source)
- Versions: PyPI JSON API (ruff 0.17.7, ragas 0.4.4, deepeval 4.3.7, graphifyy 0.9.129, pyan3 2.9.0, code2flow 2.5.1, respx 0.23.1, pytest-cov 7.1.0, httpx 0.29.0, fastapi 0.167.0, uvicorn 0.56.0); npm (vis-network 10.1.7, cytoscape 3.35.1, d3 7.9.2); GitHub releases (setup-uv v10.4.2, checkout v7.0.1, actions/cache v6.1.0, ruff-action v4.1.0, uv 0.13.14, caddy v2.11.9, ollama v0.40.21). All fetched 2026-12-11 (HIGH)
- Installed source: `.venv/.../starlette/concurrency.py`, `.venv/.../uvicorn/config.py` (HIGH)

---
*Stack research for: Sourcebook milestone (eval, CI, async, hosting, access control, knowledge graph)*
*Researched: 2026-12-11*
