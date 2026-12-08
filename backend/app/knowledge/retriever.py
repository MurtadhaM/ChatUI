"""BM25 keyword retrieval over indexed chunks (pure Python, no dependencies)."""
from __future__ import annotations

import math
import re
import threading

from .store import all_chunks

_K1 = 1.5
_B = 0.75
_token_re = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    tokens = _token_re.findall(text.lower())
    # light stemming: plural 's' off (keeps 'ss' words intact)
    return [t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t for t in tokens]


class BM25Index:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._docs: list[dict] = []
        self._tf: list[dict[str, int]] = []
        self._df: dict[str, int] = {}
        self._avgdl = 1.0
        self._dirty = True

    def invalidate(self) -> None:
        self._dirty = True

    def _rebuild(self) -> None:
        rows = all_chunks()
        docs: list[dict] = []
        tf_list: list[dict[str, int]] = []
        df: dict[str, int] = {}
        total_len = 0
        for row in rows:
            tokens = _tokenize(row["text"])
            tf: dict[str, int] = {}
            for t in tokens:
                tf[t] = tf.get(t, 0) + 1
            for t in tf:
                df[t] = df.get(t, 0) + 1
            total_len += len(tokens)
            tf_list.append(tf)
            docs.append(dict(row))
        n = max(len(docs), 1)
        self._docs = docs
        self._tf = tf_list
        self._df = df
        self._avgdl = max(total_len / n, 1.0)
        self._dirty = False

    def search(self, query: str, top_k: int = 6, source_type: str | None = None) -> list[dict]:
        with self._lock:
            if self._dirty:
                self._rebuild()
        if not self._docs:
            return []
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []
        n = len(self._docs)
        scored: list[tuple[float, int]] = []
        for i, tf in enumerate(self._tf):
            if source_type and self._docs[i].get("source_type") != source_type:
                continue
            dl = max(sum(tf.values()), 1)
            score = 0.0
            for t in q_tokens:
                f = tf.get(t, 0)
                if not f:
                    continue
                df_t = self._df.get(t, 0)
                idf = math.log(1.0 + (n - df_t + 0.5) / (df_t + 0.5))
                score += idf * (f * (_K1 + 1)) / (f + _K1 * (1 - _B + _B * dl / self._avgdl))
            if score > 0:
                scored.append((score, i))
        scored.sort(reverse=True)
        results = []
        for score, i in scored[: max(top_k, 1)]:
            d = self._docs[i]
            results.append({
                "score": round(score, 3),
                "text": d["text"],
                "section": d.get("section"),
                "file_id": d["file_id"],
                "name": d["name"],
                "path": d["path"],
                "source_type": d.get("source_type"),
            })
        return results


index = BM25Index()
