"""Persistent FAISS vector store surviving container restarts.

Why this matters (LLM Concepts + Systems Engineering):
FAISS IndexFlatIP computes exact inner products; paired with L2-normalized vectors,
inner product equals cosine similarity. Saving the index and vector->chunk_id map
atomically to disk (write temp -> os.replace) ensures restarts never corrupt or
lose indexed company knowledge.
"""

import asyncio
import json
import os
from dataclasses import dataclass
from pathlib import Path

import faiss
import numpy as np


@dataclass(frozen=True, slots=True)
class VectorHit:
    chunk_id: int
    score: float


class PersistentFaissStore:
    """Thread/async-safe wrapper around FAISS IndexFlatIP + disk persistence."""

    def __init__(self, index_dir: str | Path, *, dim: int = 384) -> None:
        self._dir = Path(index_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._index_path = self._dir / "aegis.faiss"
        self._map_path = self._dir / "id_map.json"
        self._dim = dim
        self._lock = asyncio.Lock()
        self._chunk_ids: list[int] = []
        self._index = self._load_or_init()

    def _load_or_init(self) -> faiss.IndexFlatIP:
        if self._index_path.exists() and self._map_path.exists():
            index = faiss.read_index(str(self._index_path))
            self._chunk_ids = json.loads(self._map_path.read_text(encoding="utf-8"))
            if index.d != self._dim:
                raise ValueError(f"FAISS dim mismatch: disk={index.d}, config={self._dim}")
            return index
        self._chunk_ids = []
        return faiss.IndexFlatIP(self._dim)

    @property
    def total_vectors(self) -> int:
        return int(self._index.ntotal)

    async def add_vectors(self, vectors: np.ndarray, chunk_ids: list[int]) -> list[int]:
        """Add normalized embeddings and persist index + ID mapping atomically."""
        if len(chunk_ids) == 0:
            return []
        if vectors.shape != (len(chunk_ids), self._dim):
            raise ValueError(f"Expected shape ({len(chunk_ids)}, {self._dim}), got {vectors.shape}")

        async with self._lock:
            start_pos = int(self._index.ntotal)
            self._index.add(np.ascontiguousarray(vectors, dtype=np.float32))
            self._chunk_ids.extend(chunk_ids)
            await asyncio.to_thread(self._persist_sync)
            return list(range(start_pos, start_pos + len(chunk_ids)))

    def _persist_sync(self) -> None:
        tmp_index = self._dir / "aegis.faiss.tmp"
        tmp_map = self._dir / "id_map.json.tmp"
        faiss.write_index(self._index, str(tmp_index))
        tmp_map.write_text(json.dumps(self._chunk_ids), encoding="utf-8")
        os.replace(tmp_index, self._index_path)
        os.replace(tmp_map, self._map_path)

    async def search(self, query_vector: np.ndarray, *, top_k: int = 4) -> list[VectorHit]:
        """Return top-k chunk IDs ordered by descending cosine similarity."""
        if self._index.ntotal == 0:
            return []
        q = np.ascontiguousarray(query_vector.reshape(1, self._dim), dtype=np.float32)
        k = min(top_k, int(self._index.ntotal))
        async with self._lock:
            scores, indices = self._index.search(q, k)

        hits: list[VectorHit] = []
        for score, vec_idx in zip(scores[0], indices[0], strict=True):
            if vec_idx < 0 or vec_idx >= len(self._chunk_ids):
                continue
            hits.append(VectorHit(chunk_id=self._chunk_ids[vec_idx], score=round(float(score), 4)))
        return hits
