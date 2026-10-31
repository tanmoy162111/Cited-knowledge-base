# Architecture

```
 Source PDF (checksummed)                               User question
        |                                                     |
        v                                                     v
 [1] Extract text per page (pdftotext)             [5] Validate input, rate limit, daily cap
        |  page label checked against the                    |
        |  number printed on the page                        v
        v                                          [6] Retrieve: BM25 keyword  +  LSA semantic
 [2] Clean + split into chunks                          (+ small synonym lexicon), fuse ranks
        |  doc, page label, PDF page,                        |
        |  section heading kept on every chunk               v
        v                                          [7] Evidence gate (no model call if weak,
 [3] Write data/index/chunks.jsonl + meta.json          or if the question has a code that is
        |  (fingerprint -> auto-rebuild when                 not in the documents)
        |   manifest or chunker changes)                     |
        v                                                    v
 [4] Load into in-memory hybrid index  ------------> [8] Model adapter (Ollama | Anthropic | test double)
                                                             |  JSON: answerable, answer, citations+quotes
                                                             v
                                                   [9] Verify IN CODE: cited source was retrieved,
                                                       quote appears in that page's retrieved text,
                                                       every number in the answer appears in the cited text
                                                             |
                                          answered with citations  <---->  refused (with reason) / error
```

## Modules (`src/kb/`)

| Module | Responsibility |
|---|---|
| `config.py` | Settings from environment / `.env`. |
| `ingest.py` | PDF extraction, page-label verification, chunking, index files, staleness check, failure reporting. |
| `index.py` | BM25 + TF-IDF/LSA index, query expansion, identifier detection, rank fusion. |
| `retrieve.py` | Retrieval plus the pre-model evidence gate. |
| `llm.py` | Provider interface; `OllamaProvider`, `AnthropicProvider`, `FakeProvider` (test double). |
| `answer.py` | Prompt, structured output parsing, citation / quote / number validation, refusal logic. |
| `security.py` | Input validation, rate limiter, persisted daily cap, secret redaction. |
| `api.py` | FastAPI app and static UI (`web/`). |
| `evalset.py`, `evalrun.py` | Dataset validation and the evaluation runner. |

## Key decisions (plain language)

* **No vector database.** The collection is 384 passages, so everything is held in memory. Simpler, free, and easy to reproduce.
* **"Semantic" search here is LSA**, a classic technique that learns which words appear together in these documents, plus a short hand-written synonym list (for example "rusting" also searches "corrosion"). It is weaker than a neural embedding model. The retrieval layer is isolated in `index.py`, so a neural embedder can be added later.
* **The model never has the last word.** It only proposes an answer and the exact words it relied on. Application code rejects anything whose quote cannot be found in the retrieved text, whose source was not retrieved, or whose numbers are not in the cited text. A rejected answer is shown as "not found", never as an answer.
* **Refusal is a first-class outcome**, distinct from a technical error (provider down, unreadable output). The evaluation counts them separately.
* **Local model by default** (Ollama, free). Hosted providers sit behind the same interface.
* **Page labels are verified, not assumed.** The citation "13-2" is the number printed on the page; ingestion fails if a page does not print the label it would be cited under.

## What an ingestion failure looks like

Missing or oversized file, non-PDF file, checksum mismatch, `pdftotext` failure, wrong number of pages, or a page whose printed label differs from the computed one all raise `IngestError` and no index is written. Pages with no usable text produce a visible warning in the report; they are never silently counted as success.
