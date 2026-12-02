"""Pluggable text embedders (OpenAI, SentenceTransformers, or deterministic offline HashEmbedder).

Why this matters (LLM Concepts):
Embeddings map text meaning into dense vectors so cosine similarity finds
semantically related passages even when exact keywords differ. All outputs are
L2-normalized so FAISS IndexFlatIP computes exact cosine similarity.
"""

import hashlib
import re
from abc import ABC, abstractmethod

import httpx
import numpy as np


class Embedder(ABC):
    """Unified embedding interface returning L2-normalized float32 vectors."""

    dim: int

    @abstractmethod
    async def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Return shape (len(texts), dim) float32 L2-normalized matrix."""


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    """Normalize rows to unit L2 length safely (zero vectors stay zero)."""
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms = np.where(norms == 0.0, 1.0, norms)
    return (vectors / norms).astype(np.float32)


class HashNGramEmbedder(Embedder):
    """Deterministic zero-network character/word n-gram embedder for CI & offline tests.

    Note: Real deployments should set EMBEDDER_BACKEND=openai or sentence-transformers.
    """

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    async def embed_texts(self, texts: list[str]) -> np.ndarray:
        matrix = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            tokens = re.findall(r"[a-z0-9]+", text.lower())
            features = list(tokens)
            for i in range(len(tokens) - 1):
                features.append(f"{tokens[i]}_{tokens[i + 1]}")
            for feat in features:
                digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(digest[:4], "little") % self.dim
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                matrix[row_idx, idx] += sign
        return l2_normalize(matrix)


class OpenAIEmbedder(Embedder):
    """Async OpenAI embeddings client over httpx."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "text-embedding-3-small",
        dim: int = 1536,
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self.dim = dim

    async def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        resp = await self._client.post(
            f"{self._base_url}/embeddings",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={"model": self._model, "input": texts},
        )
        resp.raise_for_status()
        data = resp.json()["data"]
        vectors = np.array([item["embedding"] for item in data], dtype=np.float32)
        return l2_normalize(vectors)


class SentenceTransformerEmbedder(Embedder):
    """Local neural embedder using sentence-transformers when installed."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", dim: int = 384) -> None:
        from sentence_transformers import SentenceTransformer  # type: ignore

        self._model = SentenceTransformer(model_name)
        self.dim = dim

    async def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        import asyncio

        vectors = await asyncio.to_thread(
            self._model.encode,
            texts,
            normalize_embeddings=True,
        )
        return np.asarray(vectors, dtype=np.float32)
