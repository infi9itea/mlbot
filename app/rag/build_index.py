"""Build the hybrid retrieval index: Gemini embeddings + FAISS + BM25.

Run once after chunking:

    python -m app.rag.build_index

The free embedding tier counts every text against a per-minute quota, so
documents are embedded 30 at a time with a pause and saved after each batch.
If the run is interrupted it resumes instead of paying for the same texts again.
Both caches are keyed on a fingerprint of the chunk texts, model and dimension,
so an edited chunk cannot reuse a stale vector. The finished index is small and
committed, so reviewers do not need to rebuild it.
"""

from __future__ import annotations

import hashlib
import json
import pickle
import re
import sys
import time

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from app.config import settings
from app.gemini import embed_texts

BATCH = 30
PAUSE_SECONDS = 20.0
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for", "from",
    "how", "in", "is", "it", "of", "on", "or", "that", "the", "this", "to", "was",
    "what", "when", "where", "which", "who", "why", "with",
}


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9_\-\.]*", text.lower())
    return [w for w in words if w not in STOPWORDS and len(w) > 1]


def fingerprint(chunks: list[dict], model: str, dim: int) -> str:
    """Hash the exact texts that produce the vectors, plus model and dimension.

    Chunk IDs encode page and position, not content. ID equality alone cannot
    detect an edited chunk, so both the full cache and the resumable partial
    cache are keyed on this fingerprint.
    """
    payload = [[chunk["id"], chunk["embed_text"]] for chunk in chunks]
    raw = json.dumps(
        {"model": model, "dim": dim, "chunks": payload},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def load_partial(index_dir, expected: str):
    vector_path = index_dir / "partial_vectors.npy"
    ids_path = index_dir / "partial_ids.json"
    fp_path = index_dir / "partial_fingerprint.json"
    if vector_path.exists() and ids_path.exists() and fp_path.exists():
        if json.loads(fp_path.read_text(encoding="utf-8")) != expected:
            return {}
        vectors = np.load(vector_path)
        ids = json.loads(ids_path.read_text(encoding="utf-8"))
        if len(ids) == len(vectors):
            return {chunk_id: vectors[i] for i, chunk_id in enumerate(ids)}
    return {}


def save_partial(index_dir, done: dict[str, np.ndarray], expected: str) -> None:
    ids = list(done)
    vectors = np.array([done[i] for i in ids], dtype="float32")
    np.save(index_dir / "partial_vectors.npy", vectors)
    (index_dir / "partial_ids.json").write_text(json.dumps(ids), encoding="utf-8")
    (index_dir / "partial_fingerprint.json").write_text(
        json.dumps(expected), encoding="utf-8"
    )


def main(force: bool = False) -> None:
    settings.index_dir.mkdir(parents=True, exist_ok=True)
    payload = json.loads((settings.data_dir / "chunks.json").read_text(encoding="utf-8"))
    chunks = payload["chunks"]
    ids = [chunk["id"] for chunk in chunks]

    expected = fingerprint(chunks, settings.gemini_embedding_model, settings.embed_dim)
    cache_path = settings.index_dir / "embeddings.npy"
    ids_path = settings.index_dir / "embedding_ids.json"
    vectors: np.ndarray | None = None
    if not force and cache_path.exists() and ids_path.exists():
        cached = json.loads(ids_path.read_text(encoding="utf-8"))
        if (
            isinstance(cached, dict)
            and cached.get("fingerprint") == expected
            and cached.get("ids") == ids
        ):
            vectors = np.load(cache_path)
            print(f"reusing {len(vectors)} cached embeddings")

    if vectors is None:
        done = {} if force else load_partial(settings.index_dir, expected)
        missing = [chunk for chunk in chunks if chunk["id"] not in done]
        print(f"embedding {len(missing)} of {len(chunks)} chunks ...")
        for start in range(0, len(missing), BATCH):
            batch = missing[start : start + BATCH]
            raw = embed_texts([chunk["embed_text"] for chunk in batch])
            for chunk, vector in zip(batch, raw):
                done[chunk["id"]] = np.array(vector, dtype="float32")
            save_partial(settings.index_dir, done, expected)
            print(f"  {len(done)}/{len(chunks)}", flush=True)
            if start + BATCH < len(missing):
                time.sleep(PAUSE_SECONDS)
        vectors = np.array([done[chunk_id] for chunk_id in ids], dtype="float32")
        np.save(cache_path, vectors)
        ids_path.write_text(
            json.dumps({"fingerprint": expected, "ids": ids}), encoding="utf-8"
        )

    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    vectors = (vectors / norms).astype("float32")

    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    faiss.write_index(index, str(settings.index_dir / "faiss.index"))

    bm25 = BM25Okapi([tokenize(chunk["embed_text"]) for chunk in chunks])
    with (settings.index_dir / "bm25.pkl").open("wb") as handle:
        pickle.dump({"bm25": bm25, "ids": ids}, handle)

    meta = {
        "chunk_version": payload.get("version"),
        "count": len(chunks),
        "dim": int(vectors.shape[1]),
        "embedding_model": settings.gemini_embedding_model,
        "types": {t: sum(1 for c in chunks if c["type"] == t) for t in {c["type"] for c in chunks}},
    }
    (settings.index_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"index built: {meta}")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
