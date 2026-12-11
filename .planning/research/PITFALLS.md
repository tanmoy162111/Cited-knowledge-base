# Pitfalls Research

**Domain:** Finishing a cited-answer RAG portfolio piece: small local LLM evaluation, fuzzy citation verification, FastAPI non-blocking I/O, a public paid-LLM demo, an AI case study, and a codebase knowledge graph
**Researched:** 2026-12-11
**Confidence:** MEDIUM-HIGH overall. Project-specific pitfalls come from reading the code (`src/kb/answer.py`, `src/kb/evalrun.py`, `src/kb/llm.py`) and are HIGH. Platform and tool claims (Render, Anthropic spend limits, uvicorn proxy headers, graphify) were checked against vendor docs or several sources and are MEDIUM. General eval-methodology advice is well established and HIGH.

Phase names below refer to the phases this milestone is likely to have:
- **P1 Eval harness fixes**: measurement bugs, run metadata, robustness
- **P2 Baseline eval and failure analysis**
- **P3 Verifier and refusal fixes**: quote/number checks, identifier regex, evidence gate
- **P4 Final re-run**
- **P5 Engineering polish**: async `/api/ask`, CI, hygiene
- **P6 Live demo**: hosting and hardening
- **P7 Write-up**: README and CASE_STUDY
- **P8 Knowledge graph**

---

## Critical Pitfalls

### Pitfall 1: The eval grades fabrication with the same function you are about to loosen

**What goes wrong:**
`evalrun.classify` sets `citation_valid` by calling `quote_in_text(c.quote, page_text)`. That is the same fuzzy matcher (12-char minimum, 0.92 longest-match ratio) that `Answerer._verify` uses to accept quotes. If P3 loosens `quote_in_text` or `normalise` to cut `quote_not_in_source` false refusals, the eval's fabrication detector gets looser at the same moment. "0 fabricated citations" then holds automatically and proves nothing. A second gap: no eval outcome checks numbers. An answer with an invented figure counts as `correct` as long as the `required_facts` regexes match. Unanswerable questions that get an answer are labelled `unsupported_answer`, but their citations are never checked.

**Why it happens:**
Reusing production code in the grader feels like DRY. Nobody notices that the grader and the thing being graded now share one threshold.

**How to avoid:**
- In P1, give the eval its own **strict, independent** checker. It should accept only an exact substring after minimal normalisation (case, whitespace, dash/quote glyphs, hyphenated line breaks), with no fuzzy ratio. Report two columns: "accepted by verifier" and "exact-verbatim in source". Any quote that the verifier accepts but that is not verbatim is listed by hand in the report.
- Add an eval-side number audit. Every number in the final answer must appear in the text of one of the *verified quotes* (stricter than "anywhere on the page"). Flag violations as `unsupported_number`.
- Define "fabricated citation" in writing before the baseline runs: cited source not retrieved, OR quote not verbatim, OR number missing from the cited evidence.
- Keep a fixed adversarial fixture set in `tests/test_answer.py`: fabricated quotes, near-miss quotes with one changed number, quotes with a word swapped at the start or end, negation inserted, invented single-digit figures. These must keep failing after every threshold change.

**Warning signs:**
- A P3 diff touches `quote_in_text`, `normalise` or `verified_quote`, and `evalrun.py` imports one of them.
- The fabricated count is 0 in every run, including the baseline. That suggests the detector cannot fire.
- False refusals drop sharply after a matcher change and no new adversarial test was added.

**Phase to address:** P1 (independent grader), with regression fixtures before any P3 threshold change.

---

### Pitfall 2: The 0.92 longest-match rule lets the edges of a quote be rewritten

**What goes wrong:**
`quote_in_text` accepts a quote when its longest contiguous match in the page is at least 92% of the quote's length. The match must be contiguous, so inserting "not" mid-sentence is usually caught. Changing the **first or last ~8%** of a long quote is not. On a 150-character quote, about 12 characters at either end are free. That is room for "for 24 h" to become "for 12 h", or for a unit to change. The partial-sentence path in `verified_quote` keeps sentences that are at least 25 characters and match exactly, but it only needs 50% of the quote. So half of a quote can be invented text that gets dropped, and the claim the model built on that dropped half stays in the answer.

**Why it happens:**
Fuzzy matching was added for OCR and `pdftotext` noise (ligatures, hyphenation, dashes, degree signs). The tolerance was never limited to *where* the differences can occur or *what kind* they can be.

**How to avoid:**
- In P3, fix false refusals by **normalising more**, not by **matching more loosely**. Add ligatures (`ﬁ`→`fi`), soft hyphens, `°`/`º`, `×`/`x`, non-breaking and thin spaces, and Unicode NFKC to `normalise`. Then require an exact substring. Run `quote_in_text` in a notebook on the baseline's `quote_not_in_source` rows and sort each failure into a cause before changing any rule.
- If fuzz must stay, require that every digit run in the quote also appears in the matched span, and allow the mismatch only inside the span, never at the quote's ends.
- For the partial path, show only the kept sentences in the UI (already done). Also strip or refuse answer sentences whose numbers come only from dropped sentences.
- Make the UI `highlight` (exact `indexOf`) use the same normalisation. Otherwise a verified quote appears unhighlighted and looks fabricated to a visitor.

**Warning signs:** A test like "the quote's last word changed from `hours` to `days` still verifies" passes. Highlight misses show up in the demo.

**Phase to address:** P3. Test first, then change the matcher.

---

### Pitfall 3: The numeric check is page-level and lets single digits through

**What goes wrong:**
There are three gaps.
- (a) The known bug: `missing = {m for m in missing if not re.fullmatch(r"\d", m) or f"S{m}" not in by_id}` drops invented single digits 1–5. That line is also unnecessary, because `_NUM`'s lookbehind already skips `[S1]`.
- (b) A number counts as supported if it appears **anywhere in the cited chunk text**. A 400-word Wood Handbook page holds dozens of figures, so "12" in a moisture-content answer can be matched by "12" in an unrelated table.
- (c) Number words ("three hours") and unit conversions are not checked.

A side effect to expect: fixing (a) can turn current passes into new refusals. Eval questions such as A02 ("3-hour weighing intervals") depend on small numbers. Fixing the bug may lower the "correct" count. That is the honest result, and it should be reported as such.

**How to avoid:**
- Delete the filter line. Strip `\[S\d+\]` before calling `numbers()`. Add `test_single_digit_invented_number_is_withheld`.
- Narrow the evidence scope from "page" to "verified quote spans plus a small window around them". If that causes too many false refusals on a 3B model, report the trade-off instead of quietly widening it.
- Normalise number words from zero to twenty, and digits with units (`105°C` vs `105 °C`), before comparing.
- Re-run the eval after the fix and say in the write-up that the false-refusal rate went *up* because of a safety fix, if it did.

**Warning signs:** The fix lands, the false-refusal rate goes up, and someone proposes a workaround that brings back a digit exemption.

**Phase to address:** P3. This must be fixed before P4, because the headline "0 unsupported" claim depends on it.

---

### Pitfall 4: Thresholds tuned on the same 40 questions they are judged on (Goodhart and overfitting)

**What goes wrong:**
The baseline → fix → re-run loop uses one 40-question set for diagnosis, tuning and the final score. Every fix written to a specific failing question is fitted to the test set: a synonym added to `data/synonyms.json`, a tweak to `MIN_BM25_NORM`, `MIN_SEMANTIC` or the `coverage >= 0.34` literal, a prompt instruction, an identifier-regex exemption. The re-run will improve whether or not the system generalised. With 30 answerable questions, each question is 3.3 percentage points. "≤ 35% false refusals" means "at most 10 of 30", and fixing 3 specific questions can move the headline from failing to passing. The easiest way to hit the false-refusal target is to make refusals rarer, and that weakens the safety property the project exists to show.

**Why it happens:**
The thresholds were set ahead of time, which is good. But the set is small, and the author wrote both the questions and the fixes.

**How to avoid:**
- **Hold out data before looking at the baseline (P2).** Before reading any baseline failures, write 10–15 **new** questions (about 2/3 answerable, 1/3 unanswerable, written from pages not used in the original set where possible) and commit them with a timestamp in a separate `eval/holdout.json`. Do not run them until P4. Report dev-set and hold-out results separately. If hold-out is much worse than dev, say so.
- Ban specific fixes: no synonym, regex exemption or prompt sentence may name a term that appears only in a failing eval question unless the fix is justified by a corpus-wide cause. Log every P3 change with the failure category it targets, not the question ID.
- Report counts with intervals ("22/30, 95% Wilson CI 55–86%"), not "73.3%".
- Keep the pass thresholds fixed. If P4 misses them, publish the miss. The Core Value in PROJECT.md requires this.
- Pair every false-refusal fix with an unanswerable-refusal check. If ≥ 8/10 unanswerable refused drops to 8 from 10, that is a regression even though it "passes".

**Warning signs:** P3 commits whose messages cite question IDs ("fix A07"). `synonyms.json` grows during P3. The unanswerable refusal count drops while false refusals improve.

**Phase to address:** P2 (create the hold-out first), P3 (discipline), P4 (separate reporting).

---

### Pitfall 5: Nondeterminism and unrecorded run conditions make the numbers impossible to reproduce

**What goes wrong:**
`OllamaProvider` sends `temperature: 0` and `num_ctx: 6144` but no `seed`. Several sources report that even temperature 0 with a fixed seed is not bit-identical across Ollama versions, machines or thread counts. Small models change answers at borderline decisions, and here every borderline decision flips one of 40 outcomes. Other run conditions also go unrecorded:
- The `qwen2.5:3b` **tag** can be re-pushed with different weights or quantisation.
- Ollama's version changes the prompt templates and the llama.cpp kernels.
- `pdftotext`'s version changes chunk text (already noted in CONCERNS).
- If the prompt is longer than `num_ctx`, Ollama **truncates it silently**. With `TOP_K=5` and long chunks, the system prompt or the first passages can be cut without any error. Quote failures then look like model faults.

**How to avoid:**
- Add `seed` to the Ollama options. Record in each results file: git SHA, dirty flag, Ollama version, model digest (from `/api/tags` or `ollama show`), quantisation, `num_ctx`, `TOP_K`, `MAX_CHUNK_CHARS`, dataset version and hash, poppler version, index fingerprint, CPU and thread count, start and end time.
- Log `prompt_eval_count` from each Ollama response. Assert it is below `num_ctx`, or flag the row `context_truncated`.
- Measure flip rate once: run the final config twice (about 80 minutes, in the background) or re-run only the borderline rows. Report "N of 40 outcomes changed between identical runs". This is cheap and earns credibility.
- Write the reproduction command into the report header.

**Warning signs:** Re-running one question gives a different status. `prompt_eval_count` sits at exactly `num_ctx`. A row's results change after `ollama pull`.

**Phase to address:** P1 (metadata, seed, truncation check). P4 (flip-rate measurement).

---

### Pitfall 6: A 40-minute run dies at question 37, or quietly reports technical failures as results

**What goes wrong:**
A non-JSON body from the provider raises `JSONDecodeError` and kills the whole run (known). Nothing is written incrementally, so a crash, laptop sleep, Ollama OOM or a closed terminal throws away 40 minutes. The partial log is the only evidence so far, and it covers 3 of 40 questions. In the other direction, a run in which Ollama was unreachable for 10 questions produces a report full of `technical_failure` rows. Those rows are excluded or diluted, and the totals look plausible.

**How to avoid:**
- Write each row to `eval/results/<run>.jsonl` as soon as it finishes. Support `--resume` and `--only A07,A12`.
- Catch every provider exception per question and record it as `technical_failure`. Refuse to write `latest.md` if any technical failures exist, unless `--allow-failures` is passed, and print them in the report header.
- Warm up the model before question 1 (one throwaway generate call, `keep_alive`) so model load time does not land on A01. A01 in the partial log took 65.9 s against 49–59 s for the others, consistent with a cold load.
- Run under `nohup` or `systemd-run --user` with the screen lock not suspending the machine. Check `ollama ps` first.
- Add an end-to-end test of `evalrun.main` with `FakeProvider` (a gap listed in CONCERNS) before the first real run.

**Phase to address:** P1.

---

### Pitfall 7: Misleading latency numbers

**What goes wrong:**
The current `summarise` filter (`r["status"] != "error" or r["latency_s"]`) keeps refusals made before the model was called, which have `latency_s == 0`. Ten unanswerable refusals pull the mean and median down. p95 is taken by index `int(n*0.95)-1`, which gives the 38th of 40 values. Retrieval time is never measured. Ollama reports `load_duration`, `prompt_eval_duration` and `eval_duration`, and they are ignored, so "~55 s/question" mixes model load, prompt processing (the main cost on CPU at about 6K tokens) and generation. Publishing CPU-laptop latency next to a Haiku demo invites readers to assume the demo is that slow, or that the eval was that fast.

**How to avoid:**
- Report three series: end-to-end (wall clock around `Answerer.answer`), model-only (rows that reached the model), and retrieval-only. Give n for each.
- Use `statistics.quantiles(..., method="inclusive")`. With n < 40, report median and max, not p95. A p95 from 30 samples is basically the second-largest value.
- Split model time into prompt eval and generation using Ollama's duration fields. This also shows that shrinking `TOP_K` or `MAX_CHUNK_CHARS` is the real latency lever.
- State the hardware (Ryzen 5 5500U, CPU-only) next to every latency number. Keep demo (Haiku) latency in a separate, clearly labelled line.

**Phase to address:** P1 (fixes), P7 (presentation).

---

### Pitfall 8: Contaminated or leaky test set

**What goes wrong:**
- Questions written by reading the page often copy its vocabulary ("oven-drying method", "appreciable weight change"). BM25 then retrieves almost perfectly, and the score overstates retrieval on real paraphrased questions.
- Qwen2.5 was very likely trained on the public Wood Handbook. The model can give a correct answer from memory and attach a citation that happens to verify. `answer_correct` then reflects memory, not grounding.
- For unanswerable questions, memory pushes the model to answer, which is the hard and interesting case. But unanswerable questions that are obviously off-topic ("What is the capital of France?") are refused by the evidence gate before the model is ever called, which inflates the refusal rate.
- Expected answers and `support` quotes taken from the current `chunks.jsonl` break silently if chunking changes. `test_dataset_fully_valid_against_real_index` is skipped in CI because the PDF is git-ignored.

**How to avoid:**
- Tag each question by type: `lexical` (shares key terms with source), `paraphrase`, `multi-hop/multi-passage`, `numeric`. Report the score per type. Make sure the hold-out (Pitfall 4) has paraphrased questions.
- Tag unanswerable questions as `off-topic` (refused by the gate), `in-domain-absent` (plausible wood question the chapters do not answer) and `false-premise`. Report which layer refused each one: gate, identifier regex, model or verifier. "8/10 refused" means more when most refusals are model or verifier refusals on in-domain questions.
- Report `retrieval_hit` (already computed) as its own line: recall@k on the support page.
- Re-validate the dataset against the real index locally before P2 and P4, and record the index fingerprint in the report.

**Phase to address:** P2 (tagging and refusal-layer attribution), P4 (hold-out with paraphrases).

---

### Pitfall 9: "Non-blocking" `/api/ask` that still blocks, or leaks work

**What goes wrong:**
- Wrapping only the provider call in `run_in_threadpool` leaves retrieval running on the event loop. BM25 is a pure-Python loop and `has_unknown_identifier` rebuilds a 350 KB string per query, both CPU-bound. The fix is to run **all of `Answerer.answer`** in the threadpool, or make the endpoint a plain `def`.
- Switching to `httpx.AsyncClient` while retrieval stays synchronous inside `async def` has the same problem.
- Threads cannot be cancelled. If a visitor closes the tab, the thread keeps running until the 120 s timeout and the Anthropic call is **still billed**. Twenty abandoned requests use twenty worker threads (AnyIO's default limiter is 40 tokens) and twenty paid calls.
- `DailyCap` uses a `threading.Lock`. That is correct for threads, but it becomes wrong if someone later moves the cap into async code and adds an `await` inside the critical section. `RateLimiter` state must also be thread-safe once requests run truly in parallel. It currently relies on the event loop running everything in series.
- Making Ollama "concurrent" on a CPU host does not raise throughput. Ollama queues requests (default `OLLAMA_NUM_PARALLEL`), so parallel requests time out together.

**How to avoid:**
- Use `await run_in_threadpool(answerer.answer, q)` around the whole pipeline, or a `def` endpoint. Set a small explicit concurrency limit (an `asyncio.Semaphore` or AnyIO `CapacityLimiter` of 2–4) and return 503 "busy" when it is full, instead of queuing for minutes.
- Add a test: a `FakeProvider` that sleeps 2 s, and while one `/api/ask` is in flight, `/api/health` must answer in under 200 ms. This is a High-priority gap in CONCERNS.
- Make the limiter structures thread-safe (a lock around the deque operations) and evict empty keys.
- Keep the provider timeout at or below about 30 s for Haiku in demo mode. 120 s only makes sense for local CPU.

**Warning signs:** Health checks fail on the host during a slow answer. Requests and the thread count pile up in logs.

**Phase to address:** P5. This must be finished before P6, because a public demo with a blocking loop can be taken down by one request.

---

### Pitfall 10: The public demo's spend cap resets, double-counts or is bypassed

**What goes wrong:**
- **Ephemeral disk resets the cap.** `data/usage.json` lives on the container filesystem. On Render (free and paid without a disk) the filesystem is wiped on every redeploy, restart and spin-down. Free services spin down after 15 minutes idle. Fly Machines also lose everything outside a mounted volume. The "200/day" cap is really "200 per container lifetime", and an idle-then-wake cycle restarts the count. The existing crash-on-corrupt-JSON behaviour (`_load` returns `{}`) also resets it.
- **Wrong unit.** The cap counts requests, including gate refusals that cost nothing. One attacker can burn the whole daily quota with cheap off-topic questions and lock out real visitors, which is denial of service against the demo itself.
- **Per-process.** Any move to `--workers 2` or two machines doubles the effective cap.
- **Local-midnight boundary.** `date.today()` in the container is usually UTC anyway, but code and docs should say so.
- **No backstop outside the app.** Any bug in the app cap means unlimited spend.

**How to avoid:**
- Set an **Anthropic workspace spend limit** on a dedicated workspace with a dedicated key (for example $5–10/month). That is the real hard cap. Workspace limits must be below the org limit, and the default workspace cannot have one, so create a separate workspace. Treat the in-app cap as a politeness layer, not the security boundary.
- Count the cap **only when `provider.generate` is actually called** (move the check into `Answerer`), and charge by estimated cost or tokens, not requests. Keep a separate, larger cap for total requests.
- Persist usage on a mounted volume (Fly volume or Render disk), or accept the ephemeral reset and rely on the Anthropic limit. Write atomically (temp file plus `os.replace`) and use the UTC date.
- Pin single-process deployment in the Dockerfile CMD (no `--workers`) and document why.
- Bound per-call cost: `max_tokens` (already 700), a question length limit (exists), and fixed `TOP_K`. Compute worst-case cost per call and the worst-case daily cost, and put both in `SECURITY_AND_COST.md`.

**Warning signs:** `usage.json` shows a low count after a deploy. The Anthropic console shows more calls than `usage.json`.

**Phase to address:** P6. The cap-only-on-model-calls change can land in P5.

---

### Pitfall 11: Wrong client IP behind the host's proxy

**What goes wrong:**
On Render, Fly, Railway and similar platforms, `request.client.host` is the edge proxy. All visitors share one 10/min bucket, so one active user rate-limits everyone. The naive fix, `--proxy-headers --forwarded-allow-ips='*'`, trusts any `X-Forwarded-For` from any peer. That is only safe if the app port can be reached **solely** through the platform proxy. Otherwise an attacker sends a fake XFF per request and gets unlimited buckets. Uvicorn also consumes and rewrites XFF, so app code that parses the header again gets confusing results.

**How to avoid:**
- Read the chosen host's documented client-IP header (Fly sets `Fly-Client-IP`; Render documents the XFF it appends) and use only that, through one `client_ip(request)` helper with a `TRUSTED_PROXY_HEADER` setting. Fall back to the peer IP when it is unset (local dev).
- Use the **rightmost** untrusted XFF entry, not the leftmost, if you parse XFF yourself.
- Test with a spoofed header: two requests with different fake XFF values from one client must share a bucket.
- Assume per-IP limits will be beaten (IPv6 ranges, proxies). The access token and the Anthropic spend limit are the real defences.

**Phase to address:** P6.

---

### Pitfall 12: The access token is not secret, or the API key leaks

**What goes wrong:**
- A "demo token" baked into `app.js` or the HTML is public. A token in a query string (`?token=`) leaks through Referer headers, browser history, server and proxy logs, and screenshots in the case study.
- The `ANTHROPIC_API_KEY` ends up in a Docker image layer (`COPY . .` with `.env` present and no `.dockerignore`), in a CI log, in `fly.toml`/`render.yaml` committed as plain env, or in `ProviderError.detail` (`r.text[:200]`) once logging is turned on in P5.
- The demo sits behind a gate that recruiters cannot get past, so it never gets used.

**How to avoid:**
- Use a `.dockerignore` that excludes `.env*`, `data/raw/`, `eval/results/` and `.planning/`. Check with `docker history` and `docker run --rm img env`, and grep the image filesystem for `sk-ant`.
- Inject the key only as a platform secret (`fly secrets set` / Render secret env). Never put it in committed config.
- Choose the access model on purpose. One common pattern that works: the demo is open, but paid calls need either a cookie set from a shareable link (`/demo?invite=...` sets an HttpOnly cookie and redirects, so the token does not stay in the URL) or a lightweight challenge. The link goes on the CV and portfolio page. When the token is missing, the app serves **cached example answers** (pre-generated, clearly labelled) so visitors without the link still see the product.
- Run all logged provider detail through `security.redact`. Add a test that a fake key string never appears in log output.
- Enable GitHub secret scanning and push protection on the repo.

**Phase to address:** P6 (and P5 for logging redaction).

---

### Pitfall 13: Cold starts and missing artefacts make the demo look broken

**What goes wrong:**
- A free-tier spin-down (Render: about 1 minute to wake after 15 minutes idle) followed by app startup (rebuild TF-IDF and SVD from `chunks.jsonl`, and `auto_ingest=True` may try to run `pdftotext` over a 104 MB PDF that is **not in the image** because it is git-ignored) means the first visitor waits a long time or gets a 500. Recruiters usually click once.
- The startup path fails when `data/raw/*.pdf` is missing. Depending on how `create_app` handles that, the app comes up with no answerer (`state["retriever"]` only) and every question errors.
- The hard-coded Anthropic model ID and `anthropic-version` will be retired eventually. Months later the demo returns 404s and nobody notices. Portfolio demos decay.

**How to avoid:**
- Ship the built index (`chunks.jsonl` and `meta.json`, ideally the pickled vectoriser and SVD too) in the image. Call `load_retriever(auto_ingest=False)` in the API. Fail fast at startup with a clear log line if the index is missing or stale.
- Choose a host or tier that does not sleep (Fly with `min_machines_running = 1`, or a paid Render instance), or say plainly on the page: "may take ~1 min to wake".
- Make `ANTHROPIC_MODEL` and the API version environment settings. Map 404 or 400 model errors to a clear "demo model unavailable" message. Add a free scheduled uptime check (GitHub Actions cron hitting `/api/health`, which should report provider-configured status without spending tokens).

**Phase to address:** P6.

---

### Pitfall 14: The case study overclaims, hides the baseline or mixes up models

**What goes wrong:**
- Turning "0 fabricated citations detected by our checker on 40 questions" into "no hallucinations" or "100% grounded". Turning "≤35% false refusals" into "accurate".
- Showing only the final numbers. The baseline-then-fix story is the strongest engineering signal, and it disappears.
- Readers try the **Haiku** demo, see better answers than the **qwen2.5:3b** numbers suggest (or worse ones), and decide the numbers are made up.
- README numbers typed by hand go stale after any later commit (P5 hygiene and P8 refactors happen after P4). Then the published numbers do not match `HEAD`.
- Existing docs already overclaim. `docs/SECURITY_AND_COST.md` says "the local run measured this; see the report", and no report exists.
- Percentages to one decimal place on n=30 imply precision that is not there.
- Unflattering failure categories (for example, the identifier regex refusing "ASTM D4442") are left out.

**How to avoid:**
- Adopt a claim-to-evidence rule. Every number in README and CASE_STUDY links to a committed results file and a git tag (for example `eval-final`). Generate the README results table from `latest.md` with a script, not by hand. CI can check that the README table matches the committed results.
- Put the headline claim in a precise form: "On a 40-question set (30 answerable, 10 unanswerable) plus a 12-question hold-out, using qwen2.5:3b on CPU, the in-code verifier withheld every citation it could not match verbatim; X/30 answered correctly; Y/10 unanswerable refused." Then give limitations in the same section, not at the bottom.
- Add a "Before vs after" table with the baseline, each fix category and its effect, including fixes that **raised** false refusals (Pitfall 3).
- Add a visible model box: "Evaluation: qwen2.5:3b (local, free, reproducible). Live demo: Claude Haiku (hosted). Demo behaviour was not part of the scored eval." Optionally add a small labelled Haiku spot-check (for example 10 questions, run once, cost stated) as a non-headline note. This is permitted by the Out of Scope wording, which only excludes Haiku as the *headline*.
- Grep README and docs for "measured", "see the report", "accurate", "no hallucination", "guarantee" before publishing.
- Include one or two real failure transcripts (question, model output, which check rejected it and why).

**Warning signs:** Any number without a file path next to it in the draft. README changed after the `eval-final` tag without a re-run.

**Phase to address:** P7, with the result-generation script and tag introduced in P4.

---

### Pitfall 15: A knowledge graph that is stale, too dense or partly invented

**What goes wrong:**
- **Stale:** P8 is planned last, but small fixes from review often follow. The graph and study guide then describe functions that were renamed or removed. In an interview, a wrong study guide is worse than none.
- **Too dense:** A full call graph of `src/kb` plus tests plus stdlib calls is a hairball. Force-directed layouts with more than ~60 nodes cannot be read, and interviewers will not watch someone pan around.
- **Hallucinated edges:** Edges written by an LLM ("`retrieve` calls `verify`") are plausible but wrong. graphify tags edges `EXTRACTED` (found in the source, through tree-sitter for code) or `INFERRED`. Treating `INFERRED` edges as fact, or hand-writing the HTML map from memory, brings in errors.
- **Tool side effects:** graphify sends docs, PDFs and images to an LLM for a semantic pass. Pointed at the repo root, it could try to process `data/raw/*.pdf` (git-ignored, but check), `.planning/` and `docs/`, which costs tokens and adds non-code nodes. `graphify claude install` / `hook install` change agent config and git hooks, which may not be wanted. It writes to `graphify-out/` by default, not `.planning/graphs/`.

**How to avoid:**
- Build the visual map's edges from **static analysis** (Python `ast` or graphify's `EXTRACTED` code edges, `--code-only` / `GRAPHIFY_BACKEND=none`). Add human-written descriptions for nodes only. Each edge records `file:line` as evidence. Drop or visibly mark any inferred edge.
- Curate: about 30–50 nodes in fixed layers (ingest → index → retrieve → answer/verify → api → web; eval on the side; data files as a distinct shape). Offer two views, the request flow and the ingest flow, rather than one graph with everything.
- Generate it from a script in the repo (for example `scripts/build_graph.py`) so it can be regenerated. Add a CI or `pytest` check that every node's `module.function` still exists (`importlib` plus `hasattr`). Stamp the git SHA on the HTML and the study guide.
- Run graphify with explicit `--exclude data/raw` and code-only mode. Copy or move the output to `.planning/graphs/`. Skip the `install`/hook commands unless chosen on purpose.
- Check the study guide against the code: each "X calls Y" claim was confirmed by grep or the AST, and each data-file claim was confirmed by opening the file.

**Warning signs:** A node name that `grep -rn "def <name>" src/` cannot find. The graph built on a SHA older than `HEAD`. More than 80 nodes.

**Phase to address:** P8, and P8 must really be last. Freeze code (tag) before it starts.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Grader reuses the production `quote_in_text` | No duplicate code | Grader drifts with verifier, so "0 fabricated" cannot be falsified | Never for the headline metric |
| Hand-typing eval numbers into README | Fast | Numbers drift from `HEAD` and look fake | Never; generate them |
| In-app daily cap as the only spend control | No console setup | Ephemeral disk, multi-process or a bug leads to unbounded spend | Never on a public demo; add a workspace spend limit |
| Fixing failures one question at a time | Quick wins on the score | Overfit, hold-out collapses | Only when the fix is justified by a corpus-wide cause and logged by category |
| `--forwarded-allow-ips='*'` | Rate limit "works" behind proxy | XFF spoofing if the port is reachable directly | Only when the platform guarantees port isolation, and documented |
| `run_in_threadpool` without a concurrency cap | One-line fix | Abandoned paid calls keep running; thread starvation | MVP only if the spend limit exists |
| Shipping the index built on the dev machine | Avoids poppler in the image | Index depends on local poppler version | Acceptable; record poppler version and fingerprint in `meta.json` |
| LLM-written graph edges | Fast, pretty | Wrong edges recited in interviews | Never; static edges only |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Ollama | Assuming temperature 0 is deterministic; no seed; ignoring silent `num_ctx` truncation; floating `:3b` tag | Set `seed`, log `prompt_eval_count`, record model digest and Ollama version, warm up before timing |
| Ollama | Counting cold model load in question 1 latency | Warm-up call plus `keep_alive`; report `load_duration` separately |
| Anthropic API | Using the default workspace (no limit possible); hard-coded model ID | Dedicated workspace with monthly spend limit and dedicated key; model ID as env; handle 404 or 400 retirement |
| Anthropic API | Billing continues after client disconnects | Short timeout; concurrency cap; count spend at call time |
| Render free | Treating container disk as persistent; 15-min sleep | Disk or volume for `usage.json`, or accept reset with an external spend limit; non-sleeping tier for the demo |
| Fly.io | Writing state outside a mounted volume; machines auto-stopping | Mount a volume at `/data`; `min_machines_running = 1` for the demo app |
| uvicorn behind proxy | Reading `request.client.host`; trusting any XFF | Platform client-IP header via a single helper; spoof test |
| GitHub Actions CI | Tests that need the 104 MB PDF fail or get skipped silently | Mark real-corpus tests clearly as skipped. Optionally commit a small fixture index; never commit the PDF |
| graphify | Running on the repo root with the LLM semantic pass and installing hooks | `--code-only`, `--exclude data/raw`, move output to `.planning/graphs/`, skip hook install |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Blocking `httpx.post` in `async def ask` | `/api/health` stalls for up to 120 s | Whole pipeline in threadpool, concurrency cap | With 2 or more simultaneous visitors |
| CPU-bound retrieval on event loop | Static files slow during queries | Threadpool, cache lowercased corpus and identifier set once | Any concurrent load |
| ~6K-token prompts on CPU | ~50–65 s/question, mostly prompt eval | Report prompt and generation split; consider smaller `TOP_K` or `MAX_CHUNK_CHARS` (re-run eval if changed) | Always on CPU |
| Startup SVD rebuild plus possible auto-ingest | Cold start well beyond platform wake time; health-check failures on deploy | Prebuilt artefacts, `auto_ingest=False` | Every cold start on free tiers |
| `difflib.SequenceMatcher` over whole page per quote | Verification time grows with quote count | Exact substring after normalisation first, fuzzy only as fallback | Many quotes per answer |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| No hard external spend limit | Unbounded bill from a cap bug or reset | Anthropic workspace monthly limit plus dedicated key |
| Cap charged per request, not per model call | Cheap gate-refused spam exhausts the quota (DoS on the demo) | Charge only on `generate`; separate request cap |
| Token in JS bundle or query string | Token is public; leaks via Referer and logs | Invite link sets HttpOnly cookie and redirects; cached examples for visitors without it |
| `.env` copied into Docker image | Key extractable from public image or registry | `.dockerignore`; secrets via platform; scan image |
| Logging `ProviderError.detail` raw | Upstream text or headers in logs | `security.redact` on all detail; log only codes publicly |
| Demo used as a free general LLM proxy | Spend on off-topic tasks | Already reduced: evidence gate plus verification refuses ungrounded output. Keep the system prompt corpus-locked and do not return raw model text when verification fails |
| Prompt injection via question to "ignore citations" | Unverified text shown | Verification is in code, so unverified text is withheld. Add a test with an injection-style question and a FakeProvider returning uncited text |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Silent 60 s spinner on cold start | Recruiter leaves | "Waking up the demo (~1 min)" state; or a non-sleeping host |
| Fuzzy-verified quote not highlighted | Looks like a fabricated quote | Share normalisation between verifier and `highlight` |
| Refusal with no explanation | Looks broken | Show which layer refused (no relevant passages / unknown identifier / quote not verifiable) and suggest example questions |
| Gate blocks visitors without token completely | No one sees the product | Cached, labelled example answers for anonymous visitors |
| Cap exhausted with a generic error | Demo looks dead | Clear "daily demo budget used, resets 00:00 UTC" message plus cached examples |

## "Looks Done But Isn't" Checklist

- [ ] **Baseline eval:** has 40/40 rows, zero `technical_failure`, results file includes git SHA, model digest, Ollama version, seed, `num_ctx`, index fingerprint.
- [ ] **"0 fabricated":** checked by an eval-side exact-verbatim checker, not `quote_in_text`. Adversarial fixtures still fail after P3 changes.
- [ ] **Number check:** single-digit invented figure test exists and passes. Numbers checked against quote spans or windows, not only the whole page.
- [ ] **Latency:** zero-latency refusals excluded from model latency. n stated. Warm-up done. Hardware stated.
- [ ] **Hold-out:** created and committed (timestamped) before baseline failure analysis. Reported separately.
- [ ] **Refusal attribution:** each refusal labelled with the layer that refused it (gate, identifier, model, verifier).
- [ ] **Non-blocking:** test proves `/api/health` responds during a slow `/api/ask`.
- [ ] **Spend:** Anthropic workspace spend limit set (screenshot or note in SECURITY_AND_COST). Cap counts only model calls. Survives restart, or reset is documented.
- [ ] **Proxy IP:** spoofed-XFF test shares a bucket. Real client IP visible in logs on the host.
- [ ] **Secrets:** `docker history` / image grep shows no key. `.dockerignore` present.
- [ ] **Cold start:** fresh deploy answers its first question without the PDF present.
- [ ] **Write-up:** every number links to a committed results file at a tag. Model box (qwen eval vs Haiku demo) present. Baseline shown. "see the report" claims resolve.
- [ ] **README:** `RESULTS_PLACEHOLDER`/`LIMITS_PLACEHOLDER` gone. `docs/CASE_STUDY.md` link resolves.
- [ ] **Graph:** built from the final tagged SHA. Every node resolves to a real symbol. Edges carry `file:line` evidence. At most about 50 nodes per view.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Grader shared the verifier's matcher | MEDIUM | Add strict checker; re-grade stored `jsonl` rows offline (no model re-run needed if raw answers and quotes were saved) |
| Overfit to the 40 | MEDIUM | Write a fresh hold-out now, run it once on the final config, report both honestly |
| Eval run crashed mid-way | LOW (if incremental) / HIGH (if not) | `--resume` from jsonl; otherwise add incremental writes first, then re-run |
| README numbers drifted from code | LOW | Re-run P4 on `HEAD` or revert to the tag. Regenerate tables by script |
| Cap reset or overspend on demo | LOW (with workspace limit) | Workspace limit caps the loss; rotate key; move usage to volume; count per model call |
| Key leaked | MEDIUM | Revoke in console right away; rotate; scrub image and registry; check git history with a secret scanner |
| Graph stale or wrong | LOW | Regenerate from script at current SHA; the symbol-existence test catches drift |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| 1 Shared grader/verifier | P1 | Eval imports no matcher from `answer.py`; adversarial fixtures pass |
| 2 Fuzzy-edge tolerance | P3 | Edge-rewrite tests fail verification; false refusals fixed through normalisation |
| 3 Numeric check gaps | P3 | Single-digit and wrong-context number tests; P4 report notes any rise in refusals |
| 4 Overfitting / Goodhart | P2 (hold-out), P3, P4 | Hold-out committed before failure analysis; dev and hold-out reported separately; unanswerable refusals not reduced |
| 5 Nondeterminism / provenance | P1, P4 | Results header metadata; flip-rate figure; no `context_truncated` rows |
| 6 Fragile long runs | P1 | Incremental jsonl; `--resume`; FakeProvider end-to-end test |
| 7 Latency stats | P1, P7 | Three latency series with n; correct quantiles |
| 8 Test-set leakage | P2, P4 | Question-type and refusal-layer breakdown; `retrieval_hit` reported |
| 9 Event-loop blocking | P5 | Concurrency test; concurrency cap returns 503 |
| 10 Cap reset/bypass | P5 (count on model call), P6 | Workspace limit set; restart test; atomic UTC writes |
| 11 Proxy IP | P6 | Spoofed-XFF test; real IPs in host logs |
| 12 Token/key leakage | P5 (redaction), P6 | Image scan; cookie-based invite; no token in URLs after redirect |
| 13 Cold start / rot | P6 | Fresh-deploy smoke test without PDF; uptime cron; model ID in env |
| 14 Case-study overclaim | P4 (tag + generator), P7 | Claim-to-file links; model box; grep for overclaim words |
| 15 Graph stale/dense/hallucinated | P8 (after code freeze) | Symbol-existence test; SHA stamp; static-only edges |

## Sources

- Project code read directly (HIGH): `src/kb/evalrun.py` (`classify` reuses `quote_in_text`; `summarise` latency filter and p95), `src/kb/answer.py` (`quote_in_text` 0.92 longest-match, `verified_quote` 50% rule, `_NUM`, single-digit filter), `src/kb/llm.py` (Ollama options `temperature: 0, num_ctx: 6144`, no seed; Anthropic `max_tokens: 700`), `eval/questions.json` (A02 depends on "3-hour"), `.planning/codebase/CONCERNS.md`, `docs/eval-iteration0-partial.log`.
- Ollama determinism (MEDIUM, blogs, forums and preprints agree; no official guarantee found): [makandra: Ollama reproducible results](https://makandracards.com/makandra/626358-ollama-generate-reproducible-results), [Zenn: SLM non-determinism across machines](https://zenn.dev/nonamecode/articles/d98ad5f738995d?locale=en), [arXiv 2408.04667: Non-Determinism of "Deterministic" LLM Settings](https://arxiv.org/html/2408.04667v5).
- Anthropic workspace spend limits (MEDIUM-HIGH, official help and docs): [Creating and managing workspaces](https://support.claude.com/en/articles/9796807-creating-and-managing-workspaces), [Workspaces docs](https://platform.claude.com/docs/en/manage-claude/workspaces.md), [Workspaces announcement](https://anthropic.com/news/workspaces).
- Render spin-down and ephemeral filesystem (HIGH, official): [Deploy for Free](https://render.com/docs/free), [Do Render apps sleep or have cold starts?](https://render.com/articles/do-render-apps-sleep-or-have-cold-starts), [Persistent Disks](https://render.com/docs/disks).
- Uvicorn proxy headers and XFF spoofing (MEDIUM): [FastAPI: Behind a Proxy](https://fastapi.tiangolo.com/advanced/behind-a-proxy/), [uvicorn proxy_headers.py source](https://sources.debian.org/src/python-uvicorn/0.38.0-1/uvicorn/middleware/proxy_headers.py), [Railway thread on trusted proxy config](https://station.railway.com/questions/fastapi-uvicorn-trusted-proxy-configura-9c06fa12), [timetagger issue on XFF being consumed](https://github-redirect.dependabot.com/almarklein/timetagger/issues/344).
- graphify behaviour (MEDIUM, project README): [safishamsi/graphify](https://github.com/safishamsi/graphify). EXTRACTED vs INFERRED edges, `graphify-out/` output, `.graphifyignore`/`--exclude`, docs and PDFs sent to the LLM, `--code-only`, hook installation.
- Fly.io volumes and `min_machines_running`, AnyIO default thread limiter (40), Wilson intervals for small n: training knowledge, LOW-MEDIUM. Check against current Fly and AnyIO docs during P5/P6 planning.

---
*Pitfalls research for: cited-answer RAG portfolio completion (Sourcebook)*
*Researched: 2026-12-11*
