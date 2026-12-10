"""Hybrid retrieval: dense (Gemini embeddings + FAISS) fused with BM25.

The two retrievers fail in different ways. Dense search misses exact identifiers
("Table A.1.1", "0.45") but understands paraphrases. BM25 nails rare terms but
ignores meaning. Reciprocal rank fusion keeps the best of both without having to
calibrate two incomparable score scales.
"""

from __future__ import annotations

import json
import pickle
import re
from dataclasses import dataclass
from functools import lru_cache

import faiss
import numpy as np

from app.config import settings
from app.gemini import embed_texts
from app.rag.build_index import tokenize

RRF_K = 60
CANDIDATES = 20
MAX_ROWS_PER_TABLE = 2
ROW_CHUNK_RE = re.compile(r"-r\d+$")


def is_row_chunk(chunk: dict) -> bool:
    return bool(ROW_CHUNK_RE.search(chunk["id"]))


def diversify(
    fused: list["Retrieved"], k: int, max_rows_per_table: int = MAX_ROWS_PER_TABLE
) -> list["Retrieved"]:
    """Take the best k, but at most N row chunks from any one table.

    Five rows of Table 1.2.1 can otherwise fill the whole context for a
    house-price question. The full table is a separate chunk, so capping the
    rows loses no facts and leaves room for the prose that defines the model.
    """

    results: list[Retrieved] = []
    seen_rows: dict[str, int] = {}
    for item in fused:
        if is_row_chunk(item.chunk):
            label = item.chunk["label"].lower()
            used = seen_rows.get(label, 0)
            if used >= max_rows_per_table:
                continue
            seen_rows[label] = used + 1
        results.append(item)
        if len(results) >= k:
            break
    return results


@dataclass
class Retrieved:
    chunk: dict
    score: float
    cosine: float
    bm25: float
    rank_dense: int | None = None
    rank_sparse: int | None = None


class Retriever:
    def __init__(self) -> None:
        payload = json.loads((settings.data_dir / "chunks.json").read_text(encoding="utf-8"))
        self.chunks: list[dict] = payload["chunks"]
        self.by_id = {chunk["id"]: chunk for chunk in self.chunks}
        self.index = faiss.read_index(str(settings.index_dir / "faiss.index"))
        with (settings.index_dir / "bm25.pkl").open("rb") as handle:
            data = pickle.load(handle)
        self.bm25 = data["bm25"]
        self.ids: list[str] = data["ids"]
        self.by_label = {}
        for chunk in self.chunks:
            key = chunk["label"].lower()
            current = self.by_label.get(key)
            # Row chunks share their table's label. An explicit "Table 1.2.1"
            # must resolve to the whole table, not to whichever row happened to
            # be last in the file.
            if current is None or (is_row_chunk(current) and not is_row_chunk(chunk)):
                self.by_label[key] = chunk

    def _dense(self, question: str) -> tuple[dict[str, int], dict[str, float], bool]:
        try:
            vector = np.array(
                embed_texts([question], task_type="RETRIEVAL_QUERY")[0], dtype="float32"
            )
        except Exception as exc:  # quota, network, bad key: degrade to BM25
            print(f"  ! dense retrieval unavailable ({type(exc).__name__}), BM25 only")
            return {}, {}, False
        vector /= max(float(np.linalg.norm(vector)), 1e-8)
        scores, indices = self.index.search(vector.reshape(1, -1), CANDIDATES)
        ranks: dict[str, int] = {}
        cosines: dict[str, float] = {}
        for rank, idx in enumerate(indices[0]):
            idx = int(idx)
            if 0 <= idx < len(self.ids):
                chunk_id = self.ids[idx]
                ranks[chunk_id] = rank
                cosines[chunk_id] = float(scores[0][rank])
        return ranks, cosines, True

    def _sparse(self, question: str) -> dict[str, int]:
        tokens = tokenize(question)
        if not tokens:
            return {}
        scores = self.bm25.get_scores(tokens)
        order = np.argsort(scores)[::-1][:CANDIDATES]
        return {
            self.ids[int(idx)]: int(rank)
            for rank, idx in enumerate(order)
            if scores[int(idx)] > 0
        }

    def search(self, question: str, k: int = 6) -> tuple[list[Retrieved], str]:
        dense, dense_cos, dense_available = self._dense(question)
        sparse = self._sparse(question)
        mode = "hybrid" if dense_available else "bm25"

        bm25_scores = {}
        tokens = tokenize(question)
        if tokens:
            raw = self.bm25.get_scores(tokens)
            bm25_scores = {self.ids[i]: float(raw[i]) for i in range(len(self.ids))}

        fused: list[Retrieved] = []
        for chunk_id in set(dense) | set(sparse):
            score = 0.0
            if chunk_id in dense:
                score += 1.0 / (RRF_K + dense[chunk_id] + 1)
            if chunk_id in sparse:
                score += 1.0 / (RRF_K + sparse[chunk_id] + 1)
            fused.append(
                Retrieved(
                    chunk=self.by_id[chunk_id],
                    score=score,
                    cosine=dense_cos.get(chunk_id, 0.0),
                    bm25=bm25_scores.get(chunk_id, 0.0),
                    rank_dense=dense.get(chunk_id),
                    rank_sparse=sparse.get(chunk_id),
                )
            )
        fused.sort(key=lambda item: item.score, reverse=True)
        results = diversify(fused, k)

        # "What does Figure 3.2.1 show?" must retrieve that figure, even when a
        # prose paragraph mentions it more often. An explicit identifier wins,
        # even if fusion already placed the chunk lower: promotion makes it
        # [S1], which the model is likelier to cite.
        identifier = re.search(
            r"\b(table|figure)\s+((?:[A-Za-z]\.)?\d+(?:\.\d+)+)", question, re.I
        )
        if identifier:
            wanted = f"{identifier.group(1).title()} {identifier.group(2)}".lower()
            named = self.by_label.get(wanted)
            if named is not None:
                results = [hit for hit in results if hit.chunk["id"] != named["id"]]
                results.insert(0, Retrieved(chunk=named, score=1.0, cosine=0.0, bm25=0.0))
                results = results[:k]
        return results, mode


@lru_cache(maxsize=1)
def get_retriever() -> Retriever:
    return Retriever()
