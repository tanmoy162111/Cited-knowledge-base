"""Hybrid search index over chunks: BM25 keyword search + LSA semantic search.

Keyword search finds exact identifiers and technical terms. The LSA index (TF-IDF followed by a
truncated SVD) captures related vocabulary. A small hand-written synonym lexicon
bridges everyday wording to the handbook's wording. Results are fused with reciprocal-rank fusion.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer

from .ingest import Chunk

_TOKEN = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*")
STOPWORDS = frozenset(
    """a an and are as at be been by can could do does for from has have how i in is it its of on or
should so than that the their then there these they this to was we were what when where which who why will with would you your
about between into over per up out if not no any each both more most other some such only own same too very s t just also""".split()
)


def stem(tok: str) -> str:
    for suf in ("ingly", "edly", "ations", "ation", "ings", "ing", "ies", "ied", "ed", "es", "s"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 3:
            tok = tok[: -len(suf)] + ("y" if suf in ("ies", "ied") else "")
            break
    return tok


def tokenize(text: str, keep_stop: bool = False) -> list[str]:
    toks = _TOKEN.findall(text.lower().replace("–", "-").replace("—", " "))
    out: list[str] = []
    for t in toks:
        if not keep_stop and t in STOPWORDS:
            continue
        out.append(stem(t))
        if "-" in t:  # also index the parts: "oven-drying" -> oven, drying
            out.extend(stem(p) for p in t.split("-") if p and p not in STOPWORDS)
    return out


def load_synonyms(path: Path | None) -> dict[str, list[str]]:
    if path is None or not path.exists():
        return {}
    raw = json.loads(path.read_text())
    return {k: v for k, v in raw.items() if not k.startswith("_")}


@dataclass
class Hit:
    chunk: Chunk
    score: float  # fused rank score (for ordering only)
    bm25: float  # raw BM25
    bm25_norm: float  # BM25 divided by the best score this query could reach (0-1, corpus-size independent)
    coverage: float  # fraction of distinct query terms present in the chunk (0-1)
    semantic: float  # LSA cosine similarity (0-1)
    methods: list[str]  # which retrievers surfaced it


class HybridIndex:
    def __init__(
        self, chunks: list[Chunk], synonyms: dict[str, list[str]] | None = None, k1: float = 1.5, b: float = 0.75
    ):
        if not chunks:
            raise ValueError("cannot build an index from zero chunks")
        self.chunks = chunks
        self.synonyms = {stem(k): [stem(x) for x in v] for k, v in (synonyms or {}).items()}
        self.k1, self.b = k1, b
        # BM25 statistics. Heading text is indexed with the chunk so section names help recall.
        self.docs_tokens = [tokenize(f"{c.section} {c.text}") for c in chunks]
        self.tf = [Counter(t) for t in self.docs_tokens]
        self.doc_len = np.array([len(t) for t in self.docs_tokens], dtype=float)
        self.avg_len = float(self.doc_len.mean()) or 1.0
        df: Counter = Counter()
        for t in self.tf:
            df.update(t.keys())
        n = len(chunks)
        self.idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}
        self.vocab = set(df)
        # LSA
        self.vec = TfidfVectorizer(analyzer=lambda s: tokenize(s), sublinear_tf=True, min_df=1)
        X = self.vec.fit_transform([f"{c.section} {c.text}" for c in chunks])
        n_comp = max(2, min(120, X.shape[0] - 1, X.shape[1] - 1))
        self.svd = TruncatedSVD(n_components=n_comp, random_state=0)
        Z = self.svd.fit_transform(X)
        norms = np.linalg.norm(Z, axis=1, keepdims=True)
        self.Z = Z / np.where(norms == 0, 1, norms)

    # ------------------------------------------------------------------ query handling
    def query_terms(self, query: str) -> list[str]:
        base = tokenize(query)
        expanded = list(base)
        for t in base:
            expanded.extend(self.synonyms.get(t, []))
        return expanded

    def has_unknown_identifier(self, query: str) -> list[str]:
        """Identifier-like tokens (contain a digit and a letter, or look like SKU-123) absent from the corpus."""
        # code-like tokens: letters then digits ("XK-4400", "SKU123", "D4442"); plain "1-inch" or "16d" are not codes
        ids = re.findall(
            r"(?<![\w-])[A-Za-z]{1,6}-?\d{2,}[A-Za-z0-9]*(?:-[A-Za-z0-9]+)*\b|(?<![\w-])[A-Za-z]{2,6}-\d+[A-Za-z0-9-]*\b",
            query,
        )
        corpus_text = " ".join(c.text.lower() for c in self.chunks)
        return [i for i in ids if i.lower() not in corpus_text]

    def _bm25(self, terms: list[str]) -> np.ndarray:
        scores = np.zeros(len(self.chunks))
        for w in set(terms):
            idf = self.idf.get(w)
            if idf is None:
                continue
            for i, tf in enumerate(self.tf):
                f = tf.get(w, 0)
                if f:
                    denom = f + self.k1 * (1 - self.b + self.b * self.doc_len[i] / self.avg_len)
                    scores[i] += idf * f * (self.k1 + 1) / denom
        return scores

    def _semantic(self, terms: list[str]) -> np.ndarray:
        q = self.vec.transform([" ".join(terms)])
        z = self.svd.transform(q)
        n = np.linalg.norm(z)
        if n == 0:
            return np.zeros(len(self.chunks))
        return self.Z @ (z[0] / n)

    def search(self, query: str, top_k: int = 5, pool: int = 20) -> list[Hit]:
        terms = self.query_terms(query)
        if not terms:
            return []
        bm = self._bm25(terms)
        sem = self._semantic(terms)
        order_bm = [i for i in np.argsort(-bm)[:pool] if bm[i] > 0]
        order_sem = [i for i in np.argsort(-sem)[:pool] if sem[i] > 0]
        fused: dict[int, float] = {}
        methods: dict[int, list[str]] = {}
        for name, order in (("keyword", order_bm), ("semantic", order_sem)):
            for rank, i in enumerate(order):
                fused[i] = fused.get(i, 0.0) + 1.0 / (60 + rank + 1)
                methods.setdefault(i, []).append(name)
        distinct = set(tokenize(query))  # unknown words count against coverage
        max_idf = max(self.idf.values())
        ceiling = sum(self.idf.get(w, max_idf) for w in distinct) * (self.k1 + 1) or 1.0
        hits = []
        for i in sorted(fused, key=fused.get, reverse=True)[:top_k]:
            chunk_terms = self.tf[i]
            cov = (sum(1 for w in distinct if w in chunk_terms) / len(distinct)) if distinct else 0.0
            hits.append(
                Hit(
                    self.chunks[i],
                    fused[i],
                    float(bm[i]),
                    float(bm[i]) / ceiling,
                    cov,
                    float(max(sem[i], 0.0)),
                    methods[i],
                )
            )
        return hits
