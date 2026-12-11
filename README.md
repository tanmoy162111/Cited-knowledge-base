# Sourcebook: a cited-answer knowledge assistant

[![CI](https://github.com/tanmoy162111/Cited-knowledge-base/actions/workflows/ci.yml/badge.svg)](https://github.com/tanmoy162111/Cited-knowledge-base/actions/workflows/ci.yml)

> **Status: Concept / Prototype.** Built for the Beyond AI portfolio. Not a production system, not deployed, no customers.

**Promise:** answers grounded in real documents, with sources you can verify. If the documents do not contain the answer, the assistant says so.

![Desktop screenshot](docs/screenshot-desktop.png)

## What it does

* Searches a defined set of real documents (hybrid keyword + semantic search) and answers **only** from the passages it finds.
* Shows **citations**: document, printed page number, section, the exact quoted words, the full passage, and a link to the original PDF page.
* **Refuses** when the documents do not establish the answer (absent topic, unknown product code, request to guess, weak evidence).
* Checks the model's work **in code**: cited sources must have been retrieved, quotes must appear in the retrieved text, numbers in an answer must appear in the cited text.
* Responsive, keyboard-accessible web UI; rate limit and hard daily request cap.

**Indexed collection:** three chapters of the USDA Forest Service *Wood Handbook* (FPL-GTR-282, 2021): moisture and physical properties (ch. 4), fastenings (ch. 8), drying and moisture control (ch. 13). 71 pages, 384 passages. Source, checksum and licence reasoning: [docs/SOURCES.md](docs/SOURCES.md).

## Quick start

Requirements: Linux/macOS, [uv](https://docs.astral.sh/uv/), `pdftotext` (`sudo apt install poppler-utils`), and [Ollama](https://ollama.com) for the free local model.

```bash
# 1. Get the source document (104 MB, not stored in git) and check it
mkdir -p data/raw
curl -L -o data/raw/wood-handbook-fpl-gtr-282.pdf https://research.fs.usda.gov/download/treesearch/62200.pdf
sha256sum data/raw/wood-handbook-fpl-gtr-282.pdf    # f0b488c5...5ee6f

# 2. Install and build the index
uv sync
PYTHONPATH=src uv run python -m kb.cli ingest

# 3. Local model (free)
ollama pull qwen2.5:3b          # ~2 GB; `ollama serve` must be running

# 4. Run the app
cp .env.example .env            # optional; defaults work with Ollama
PYTHONPATH=src uv run uvicorn --factory kb.api:app_factory --port 8123
# open http://localhost:8123
```

Port 8000 is avoided on purpose because other local projects often use it.

## Configuration

Everything is read from environment variables or `.env` (see [.env.example](.env.example); placeholders only).

| Variable | Meaning | Default |
|---|---|---|
| `LLM_PROVIDER` | `ollama`, `anthropic`, or `fake` (**test double, never a real model**) | `ollama` |
| `OLLAMA_HOST`, `OLLAMA_MODEL` | Local model | `http://localhost:11434`, `qwen2.5:3b` |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | Hosted option; key stays in `.env` | empty |
| `ANTHROPIC_INPUT_USD_PER_MTOK`, `ANTHROPIC_OUTPUT_USD_PER_MTOK` | Prices, so reports can compute cost | empty (cost shown as "not computed") |
| `MAX_QUESTION_CHARS`, `RATE_LIMIT_PER_MINUTE`, `DAILY_REQUEST_CAP` | Abuse and spend controls | 500, 10, 200 |

With no model reachable, or a missing API key, the app still starts and shows a clear setup message instead of a fake answer. `LLM_PROVIDER=fake` shows a "TEST MODE" banner in the UI.

## How ingestion and indexing work

1. `corpus.json` lists each document, its checksum, licence notes and the page ranges to index.
2. `pdftotext` extracts each page. The page label (for example `13–2`) is computed from the chapter start and **verified against the number printed on the page**.
3. Running headers/footers are removed; headings come from each chapter's own contents list; text is split into chunks of up to about 900 characters that never cross a page boundary.
4. Chunks go to `data/index/chunks.jsonl` with a fingerprint of the manifest and chunker version. Re-running ingestion is repeatable (same ids, no duplicates). The prebuilt index is committed in `data/index`. With `AUTO_INGEST=1` (the default, for local development) the app rebuilds a stale index; with `AUTO_INGEST=0` (production) it never ingests and shows the "run kb.cli ingest" setup message. CI fails if the committed index is stale. a changed source file fails the checksum check instead of being silently re-indexed.
5. Failures (missing/empty/oversized/unsupported file, wrong page count, label mismatch) stop ingestion with a clear error. Skipped reference-list pages are reported as warnings.

## Citations and refusals

An answer is shown only if the model returns citations that pass all of: source id was retrieved; quote appears in that page's retrieved text; every number in the answer appears in the cited text. Otherwise the user sees "Not found in these documents" (with the closest passages searched, clearly marked as *not* an answer). Technical problems (model down, unreadable output) are shown as errors and are **never** reported as refusals. Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Tests

```bash
uv run pytest -q
uv run ruff check && uv run ruff format --check
```

`CI=1 uv run pytest -rs` turns skipped tests into failures, as CI does.

Unit tests use a synthetic fixture PDF and a mocked model; they never call a real model and cost nothing. Tests that need the real index are skipped (with a reason) if it has not been built.

## Run the 40-question evaluation

```bash
PYTHONPATH=src uv run python -m kb.evalrun            # uses LLM_PROVIDER (default: local Ollama), about 40 minutes on a laptop CPU
PYTHONPATH=src uv run python -m kb.evalrun --limit 5  # partial smoke test (reported as partial)
```

The dataset is `eval/questions.json`: 30 answerable questions with answer key, supporting page and verbatim quote, and 10 unanswerable questions with a documented reason. It was written from the source text before the assistant was tuned. Results are written to `eval/results/`.

RESULTS_PLACEHOLDER

## Known limitations

LIMITS_PLACEHOLDER

## Documentation

* [Architecture and data flow](docs/ARCHITECTURE.md)
* [Source register and licence notes](docs/SOURCES.md)
* [Security, cost and public-demo safety](docs/SECURITY_AND_COST.md)
* [Portfolio case study](docs/CASE_STUDY.md)
