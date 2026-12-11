# Codebase Concerns

**Analysis Date:** 2026-12-11

Scope: full repository (`src/kb/`, `tests/`, `data/`, `eval/`, `docs/`, `README.md`). The test suite passes (`uv run pytest -q` → 77 passed, 1 deprecation warning). No `TODO`/`FIXME`/`HACK` markers exist in source; the concerns below come from reading the code.

## Tech Debt

**README contains unfilled template placeholders and a dead link:**
- Issue: `README.md` still has the literal strings `RESULTS_PLACEHOLDER` (under "Run the 40-question evaluation") and `LIMITS_PLACEHOLDER` (under "Known limitations"). The Documentation list links to `docs/CASE_STUDY.md`, which does not exist.
- Files: `README.md` (lines ~87 and ~91), `docs/`
- Impact: The project's main document shows no evaluation results and no limitations. That undercuts the "report honestly" goal and leaves a broken link.
- Fix approach: Run the full evaluation (`python -m kb.evalrun`) to produce `eval/results/latest.md`, then put its summary table in place of `RESULTS_PLACEHOLDER`. Fill `LIMITS_PLACEHOLDER` from the "Not covered" list in `docs/SECURITY_AND_COST.md`. Write `docs/CASE_STUDY.md` or remove the link.

**No completed evaluation run exists:**
- Issue: `eval/results/` is empty. The only evidence of a run is `docs/eval-iteration0-partial.log`, which stops after 3 of 40 questions (2 of the 3 were `false_refusal` / `quote_not_in_source`, at about 50–65 s per question). Yet `docs/SECURITY_AND_COST.md` says "the local run measured this; see the report".
- Files: `eval/results/`, `docs/eval-iteration0-partial.log`, `docs/SECURITY_AND_COST.md`, `src/kb/evalrun.py`
- Impact: Accuracy, refusal rate and latency claims are unverified. The partial log points to a high false-refusal rate from the quote verifier when it runs with the default `qwen2.5:3b` model.
- Fix approach: Run the full 40-question evaluation and commit the `latest.md` report, or say clearly in the docs that no run has been made yet.

**Unused / dead parameters and state:**
- Issue: `ingest(settings, force=False)` never reads `force`. `create_app` stores `state["retriever"]` when the provider fails, but nothing reads it. `evidence_status` assigns `best = hits[0]` and never uses it. The `dataset_version` is hard-coded to `1` in `evalrun.main`.
- Files: `src/kb/ingest.py` (`ingest`), `src/kb/api.py` (`create_app`), `src/kb/retrieve.py` (`evidence_status`), `src/kb/evalrun.py` (`main`)
- Impact: Misleading API: callers pass `force=True` (`src/kb/cli.py`) expecting it to do something.
- Fix approach: Remove the parameters and variables, or implement them (for example, make `force` skip the `index_is_current` check).

**Hand-rolled `.env` parser:**
- Issue: `_load_dotenv` runs at import time of `kb.config` and mutates `os.environ`. It does not handle `export KEY=`, inline comments, or escaped quotes.
- Files: `src/kb/config.py`
- Impact: Importing any `kb` module changes process env. Tests that import `kb.config` pick up a developer's real `.env`; `tests/test_evalset.py` calls `Settings.from_env()` at module level.
- Fix approach: Load `.env` explicitly in entry points (`app_factory`, `cli.main`, `evalrun.main`), or use `python-dotenv`. Keep `Settings.from_env()` free of side effects.

**Corpus manifest validation is incomplete:**
- Issue: `load_corpus` checks for `id, title, file, sections, licence, source_url, retrieved` but not for `sha256`, `publisher`, `download_url`, `collection_description`, or the section keys `chapter`, `first_pdf_page`, `last_pdf_page`. `ingest` reads `doc["sha256"]` directly, and `/api/collection` reads `d["publisher"]` and `corpus["collection_description"]` directly.
- Files: `src/kb/ingest.py` (`load_corpus`, `ingest`), `src/kb/api.py` (`collection`)
- Impact: A manifest with a missing field causes a `KeyError` (a 500 on `/api/collection`, or a crash in ingest) instead of a clear `IngestError`.
- Fix approach: Define the manifest as a pydantic model and validate it once in `load_corpus`.

**Corpus-specific constants hard-coded in generic modules:**
- Issue: The `_NOISE` regex in `ingest.py` hard-codes `General Technical Report FPL.GTR.282` and the Wood Handbook `CHAPTER n |` header. `EXAMPLES` in `api.py` hard-codes wood-handbook questions. `app.js` only renders `c.documents[0]`.
- Files: `src/kb/ingest.py`, `src/kb/api.py`, `src/kb/web/app.js`
- Impact: Adding a second document or a different corpus needs code changes. Headers and footers from other PDFs would leak into chunks.
- Fix approach: Move the noise patterns and example questions into `data/corpus.json` (per document), and render every document in the UI.

## Known Bugs

**Single-digit invented numbers bypass the unsupported-number check:**
- Symptoms: An answer such as "Dry for 3 hours [S1]." is accepted even when "3" does not appear in the cited text, as long as source `S3` was retrieved. With the default `TOP_K=5`, any invented number from 1 to 5 passes. Confirmed by running `numbers()` plus the filter by hand.
- Files: `src/kb/answer.py` (`Answerer._verify`, the line `missing = {m for m in missing if not re.fullmatch(r"\d", m) or f"S{m}" not in by_id}`)
- Trigger: The model states a single-digit figure that is absent from the evidence.
- Workaround: None. The filter is also redundant: the `_NUM` lookbehind `(?<![\w.])` already stops the digit in `[S1]` from matching.
- Fix approach: Delete the filter line, or strip `\[S\d+\]` markers from `out.answer` before calling `numbers()`. Add a test in `tests/test_answer.py` for a single-digit invented figure.

**Numbers written as words or with units are not checked:**
- Symptoms: "three hours", or a number that appears in the evidence in an unrelated context (for example "40" for a temperature versus "40" for a percentage), passes verification.
- Files: `src/kb/answer.py` (`numbers`, `_verify`)
- Trigger: Model paraphrases figures.
- Workaround: None. The UI tells users to confirm details in the original.
- Fix approach: Normalise number words to digits before checking. Optionally require each number to fall inside one of the verified quote spans, not just anywhere on the page.

**Only the first quote per source is kept:**
- Symptoms: When the model cites `S1` twice with different quotes, the second quote is verified and then dropped (`if sid not in order`). The UI shows only the first quote.
- Files: `src/kb/answer.py` (`_verify`)
- Impact: Supporting evidence for a second claim is hidden from the user.
- Fix approach: Collect a list of quotes per citation.

**Eval latency statistics mix pre-model refusals with model calls:**
- Symptoms: `summarise` includes rows with `latency_s == 0` (refusals that never called the model). Mean, median and p95 come out lower than the real model latency. Retrieval time is never measured at all, because `latency_s` comes only from `LLMResult`.
- Files: `src/kb/evalrun.py` (`summarise`, the `lat = [...]` filter), `src/kb/answer.py` (`Answerer.answer`)
- Fix approach: Time the whole `Answerer.answer` call. Report model latency separately, counting only rows that reached the model.

**p95 computation is off for small samples:**
- Symptoms: `sorted(lat)[max(0, int(len(lat) * 0.95) - 1)]` returns the 38th of 40 values, not a standard percentile.
- Files: `src/kb/evalrun.py` (`summarise`)
- Fix approach: Use `statistics.quantiles(lat, n=20)[-1]` or numpy `percentile`.

## Security Considerations

**Blocking LLM call inside an async endpoint:**
- Risk: `ask` is declared `async def`, but it calls the synchronous `Answerer.answer`, which calls the blocking `httpx.post` with up to `LLM_TIMEOUT_S=120`. That freezes the event loop for every client. One slow request stalls `/api/health`, static files and all other questions, which makes trivial denial of service possible.
- Files: `src/kb/api.py` (`ask`), `src/kb/llm.py` (`OllamaProvider.generate`, `AnthropicProvider.generate`)
- Current mitigation: Rate limit (10/min per IP) and daily cap.
- Recommendations: Wrap the call in `await run_in_threadpool(state["answerer"].answer, question)` (`starlette.concurrency`), or make `ask` a plain `def` after reading the body. Better: switch providers to `httpx.AsyncClient`.

**Rate limiting keyed on the socket peer IP:**
- Risk: `request.client.host` is the proxy IP behind any reverse proxy, so all users share one bucket. Without a proxy, an attacker can rotate IPs. The `_hits` dict never evicts keys, so memory grows with the number of distinct IPs.
- Files: `src/kb/api.py` (`ask`), `src/kb/security.py` (`RateLimiter`)
- Current mitigation: Documented as a known gap in `docs/SECURITY_AND_COST.md`.
- Recommendations: Support a trusted `X-Forwarded-For` setting (uvicorn `--proxy-headers --forwarded-allow-ips`). Remove empty deques after pruning.

**Daily cap is per process and its write is not atomic:**
- Risk: `DailyCap` uses a `threading.Lock` and a plain `write_text`. Running uvicorn with `--workers N` or several replicas lets each process race on `data/usage.json`, so the cap can be exceeded or the count lost. A crash mid-write leaves invalid JSON, `_load` returns `{}`, and the count silently resets to 0. The day boundary uses server-local `date.today()`.
- Files: `src/kb/security.py` (`DailyCap`)
- Current mitigation: Single-process deployment assumed.
- Recommendations: Write to a temp file and `replace()` (as `write_index_files` does). Use a file lock (`fcntl.flock`) or SQLite. Use the UTC date.

**Daily cap consumed before the answer is known:**
- Risk: Requests that are refused by retrieval without any model call still use up the cap. Requests that fail with a provider error also use it up. An attacker within the rate limit can exhaust the 200/day cap cheaply from 20 IPs in one minute.
- Files: `src/kb/api.py` (`ask`)
- Current mitigation: None beyond the per-IP rate limit.
- Recommendations: Charge the cap only when the model is actually called (move the check into `Answerer` just before `provider.generate`), or keep separate caps.

**No authentication on a public, spend-incurring endpoint:**
- Risk: When `LLM_PROVIDER=anthropic`, anyone who can reach `/api/ask` spends money up to `DAILY_REQUEST_CAP`.
- Files: `src/kb/api.py`
- Current mitigation: Daily cap; documented checklist in `docs/SECURITY_AND_COST.md`.
- Recommendations: Add an optional shared token or basic auth setting for hosted-provider mode.

**Ollama error detail may include upstream text:**
- Risk: `OllamaProvider` puts `repr(exc)` and `r.text[:200]` into `ProviderError.detail`. `detail` is currently never logged or returned, so there is no leak today, but it also gives no diagnostics (see Observability below). `AnthropicProvider` also puts `r.text[:200]` in `detail`.
- Files: `src/kb/llm.py`
- Recommendations: If `detail` gets logged later, pass it through `security.redact` first.

**Unhandled non-JSON provider responses:**
- Risk: `r.json()` on a 200 response with an invalid body raises `json.JSONDecodeError`. The catch-all in `ask` turns it into a generic 500, but it is logged only as a type name, and in `evalrun` it crashes the whole run.
- Files: `src/kb/llm.py` (`generate` in both providers), `src/kb/evalrun.py` (`main` loop)
- Recommendations: Catch `ValueError` around `r.json()` and raise `ProviderError("provider_unavailable", ...)`.

**XSS surface is well controlled:** `src/kb/web/app.js` builds every node with `textContent` and `setAttribute`. The CSP in `src/kb/api.py` (`SECURITY_HEADERS`) forbids inline scripts. One residual risk: `el("a", { href: doc.source_url })` and `c.link` take URLs from `data/corpus.json` without a scheme check. A `javascript:` URL in the manifest would be clickable. Low risk, because the manifest is trusted, but validate `http(s)` in `load_corpus`.

## Performance Bottlenecks

**Per-query full-corpus string join for identifier detection:**
- Problem: `has_unknown_identifier` rebuilds `" ".join(c.text.lower() for c in self.chunks)` (about 350 KB) on every query.
- Files: `src/kb/index.py` (`HybridIndex.has_unknown_identifier`)
- Cause: No caching.
- Improvement path: Build the lowercased corpus text, or better a set of identifier tokens, once in `__init__`.

**Pure-Python BM25 loop:**
- Problem: `_bm25` loops over every chunk for every query term: O(terms × chunks) in Python. That is fine for the current 384 chunks, but it grows linearly with the corpus.
- Files: `src/kb/index.py` (`HybridIndex._bm25`)
- Improvement path: Build an inverted index (term → list of (chunk, tf)) in `__init__`, or a sparse matrix scored with numpy.

**Index (TF-IDF + SVD) rebuilt in memory at every startup:**
- Problem: `load_retriever` builds `HybridIndex` from `chunks.jsonl` each time the process starts. Only the chunks are persisted. `create_app` may also run a full PDF ingest (`auto_ingest=True`, `pdftotext` over 71 pages of a 104 MB PDF) synchronously during app construction.
- Files: `src/kb/retrieve.py` (`load_retriever`), `src/kb/api.py` (`create_app`), `src/kb/ingest.py`
- Improvement path: Persist the vectoriser and SVD (joblib) next to `chunks.jsonl`. Have the API call `load_retriever(s, auto_ingest=False)` and leave ingest to the CLI.

**Slow local model latency:**
- Problem: The partial eval log shows 49–66 s per question with `qwen2.5:3b` on CPU. The UI warns "up to a minute". Combined with the blocking call described above, the server handles about one question per minute in total.
- Files: `src/kb/llm.py` (`OllamaProvider`, `num_ctx: 6144`), `docs/eval-iteration0-partial.log`
- Improvement path: Fix the event-loop blocking first. Consider fewer or shorter passages in the prompt (`TOP_K`, `MAX_CHUNK_CHARS`), or streaming.

## Fragile Areas

**Quote verification heuristics:**
- Files: `src/kb/answer.py` (`normalise`, `quote_in_text`, `verified_quote`)
- Why fragile: Acceptance depends on hand-tuned thresholds: a 12-char minimum, a 0.92 longest-match ratio, a 25-char sentence minimum and a 50% kept ratio. `difflib.SequenceMatcher(autojunk=False)` over whole page text is O(n·m). The partial eval shows `quote_not_in_source` causing false refusals. `highlight` in `app.js` uses an exact case-insensitive `indexOf`, so a quote that passed fuzzy matching may not get highlighted.
- Safe modification: Change thresholds only together with `tests/test_answer.py` cases, and re-run the full eval. Never loosen thresholds without adding a fabricated-quote regression test.
- Test coverage: Unit cases exist (`test_fabricated_quote_is_withheld`, `test_quote_spanning_two_chunks_of_the_same_page_is_accepted`). There are no tests for the partial-sentence `verified_quote` path or for the OCR-tolerance boundary.

**Retrieval evidence gate thresholds:**
- Files: `src/kb/retrieve.py` (`MIN_BM25_NORM`, `MIN_SEMANTIC`, the `coverage >= 0.34` literal), `src/kb/index.py` (`search`)
- Why fragile: Magic numbers tuned on the synthetic fixture (per the code comment). The coverage threshold is an inline literal repeated twice. LSA scores depend on corpus size (`n_components = min(120, ...)`), so adding documents shifts every score.
- Safe modification: Lift the thresholds into `Settings` or module constants. Re-run `tests/test_retrieval.py` and the full eval after any corpus change.

**Unknown-identifier regex:**
- Files: `src/kb/index.py` (`has_unknown_identifier`)
- Why fragile: A complex regex decides whether a question is refused without ever calling the model. Ordinary tokens such as "ASTM D4442", "R-19" or "CO2" may be flagged as unknown product codes when they are absent from the corpus, which causes false refusals. The substring check (`i.lower() not in corpus_text`) can also give false matches inside longer tokens.
- Safe modification: Add cases to `tests/test_retrieval.py` (`test_ordinary_hyphenated_words_are_not_codes`) before changing the regex.

**Ingest tied to page-label layout of one PDF:**
- Files: `src/kb/ingest.py` (`page_label`, `_NOISE`, `_TOC_LINE`, `parse_toc`, `_RUN_IN`)
- Why fragile: Ingest assumes printed labels of the form `chapter–n` with an en dash and continuous pagination from `first_pdf_page`. Any page where the label is not found is a hard error. Headings depend on the chapter's "Contents" block. The output also depends on the installed `pdftotext` (poppler) version, which `CHUNKER_VERSION` and the fingerprint do not track.
- Safe modification: Bump `CHUNKER_VERSION` on any change to chunking logic so `index_is_current` invalidates old indexes. Verify `tests/test_ingest.py` and `test_dataset_fully_valid_against_real_index`.

**Index fingerprint ignores synonyms and code changes outside chunking:**
- Files: `src/kb/ingest.py` (`corpus_fingerprint`), `src/kb/index.py` (`load_synonyms`)
- Why fragile: Staleness is `sha256(corpus.json + CHUNKER_VERSION)`. If someone edits `_NOISE` or `MAX_CHUNK_CHARS` and forgets to bump `CHUNKER_VERSION`, the stale index is served silently. Synonyms are loaded at runtime, so that part is fine.
- Safe modification: Include the relevant constants in the fingerprint, or hash `ingest.py` itself.

**Eval dataset shape hard-coded:**
- Files: `src/kb/evalset.py` (`validate_dataset` requires exactly 40/30/10), `src/kb/evalrun.py` (`render_markdown` "fewer than 40" check)
- Why fragile: Adding a single question breaks validation, and the runner then refuses to run.
- Safe modification: Move the counts to the dataset file header or to constants.

## Scaling Limits

**Single-process, in-memory design:**
- Current capacity: One uvicorn worker. About one concurrent model call because the event loop blocks (see Security). 384 chunks from one 104 MB PDF (3 chapters).
- Limit: Several workers break the rate limiter and the daily cap. Corpus growth hurts BM25 (Python loop), identifier detection (string join), startup SVD time, and the `TOP_K`/LSA threshold calibration.
- Scaling path: Shared store for limits (Redis is already available in the dev environment). Inverted index or a proper search library. Persisted model artefacts. Async providers.

**Index files written non-atomically as a set:**
- Current capacity: `write_index_files` replaces `chunks.jsonl` atomically, but writes `meta.json` afterwards with a plain `write_text`.
- Limit: A crash between the two writes leaves new chunks with old meta. The fingerprint then mismatches and forces a re-ingest, which is safe but slow. Two concurrent ingests (API auto-ingest plus the CLI) can interleave.
- Scaling path: Write both to a temp directory and rename it, or use a lock file.

## Dependencies at Risk

**Starlette TestClient on `httpx`:**
- Risk: The test run emits `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead`.
- Impact: A future Starlette release may break `tests/test_api.py`.
- Migration plan: Add the recommended test-client dependency to the `dev` group in `pyproject.toml` once it is stable, and pin the versions.

**`pytest-asyncio` declared but unused:**
- Risk: Listed in `pyproject.toml` `[dependency-groups].dev`, but no test uses asyncio markers.
- Migration plan: Remove it, or use it for future async provider tests.

**External system binary `pdftotext` (poppler-utils):**
- Risk: Not a Python dependency and not pinned. Its output format can vary between versions, which changes chunk text and could break eval quotes.
- Impact: Ingest fails on machines without poppler. The real-index tests are skipped there (`needs_index` in `tests/test_evalset.py`).
- Migration plan: Document the version, record it in `meta.json`, or switch to a pinned Python PDF library.

**Hard-coded Anthropic API version and default model:**
- Risk: `anthropic-version: 2023-06-01` and the default `ANTHROPIC_MODEL` in `src/kb/config.py` may be retired.
- Migration plan: Make the API version configurable. Map HTTP 404 and 400 model errors to a clear `provider_not_configured` message.

**Python `>=3.14` floor:**
- Risk: `pyproject.toml` requires Python 3.14+, but the code uses no 3.14-only features that were observed.
- Impact: Unnecessarily narrow install base.
- Migration plan: Lower the floor to the minimum that is actually needed (3.11+ for the typing used).

## Missing Critical Features

**No CI pipeline, linter, formatter or type checker:**
- Problem: There is no `.github/workflows/`, and no ruff, mypy or pre-commit config. Tests run only by hand.
- Blocks: Catching regressions in verification logic automatically.

**No structured logging or log configuration:**
- Problem: `logging.getLogger("kb")` is used in `src/kb/api.py`, but no handler or level is configured anywhere, so `log.info("ask ...")` lines are dropped by default (only WARNING and above reach the root logger). `ProviderError.detail` is never logged, so provider failures cannot be diagnosed.
- Blocks: Operating the public demo, and debugging the high `quote_not_in_source` rate.
- Fix: Configure logging in `app_factory`. Log `exc.code` plus the redacted `exc.detail` in `Answerer.answer` and `ask`.

**No streaming or progress for long model calls:**
- Problem: The UI waits up to `LLM_TIMEOUT_S` (120 s) with a static spinner.
- Blocks: Acceptable UX with local CPU models.

## Test Coverage Gaps

**Single-digit invented numbers:**
- What's not tested: An answer that invents a figure from 1 to 5 (the bug described above).
- Files: `src/kb/answer.py`, `tests/test_answer.py` (`test_invented_number_is_withheld` uses a multi-digit figure)
- Risk: Hallucinated small figures reach users as "verified".
- Priority: High

**Concurrency and event-loop behaviour of `/api/ask`:**
- What's not tested: Concurrent requests, and whether a slow provider blocks other endpoints.
- Files: `src/kb/api.py`, `tests/test_api.py`
- Risk: Production denial of service goes unnoticed.
- Priority: High

**`evalrun.main` end-to-end:**
- What's not tested: A full `main()` run with `FakeProvider` and `--allow-test-double`. Results-file writing, the `latest.md` rule, and the Anthropic `--yes` guard. Only `classify`, `summarise` and the test-double refusal are covered.
- Files: `src/kb/evalrun.py`, `tests/test_evalset.py`
- Risk: The eval report crashes or misreports after real runs that take 40+ minutes.
- Priority: Medium

**`verified_quote` partial-sentence path and `normalise` edge cases:**
- What's not tested: A quote where only some sentences match. The 50% threshold. Hyphenation and dash normalisation.
- Files: `src/kb/answer.py`
- Priority: Medium

**DailyCap corruption and multi-process behaviour:**
- What's not tested: A corrupt `usage.json`, concurrent writers, and the day rollover in a non-UTC timezone.
- Files: `src/kb/security.py`, `tests/test_providers_security.py`
- Priority: Medium

**Real-corpus tests skipped without the 104 MB PDF:**
- What's not tested: `test_dataset_fully_valid_against_real_index` and related tests are skipped whenever `data/raw/*.pdf` (git-ignored) is missing or the index is stale. In a fresh clone or in CI they never run.
- Files: `tests/test_evalset.py` (`needs_index`), `.gitignore`
- Risk: Changes to chunking silently invalidate eval quotes.
- Priority: Medium

**Frontend:**
- What's not tested: `src/kb/web/app.js` has no tests. Only `tests/test_api.py` checks that `index.html` is served. Citation link rendering, `highlight`, and error states are unverified.
- Priority: Low

---

*Concerns audit: 2026-12-11*
