"""Semantic chunker splitting documents by meaning shifts rather than fixed char counts.

Why this matters (LLM Concepts - Chunking Tradeoffs):
Fixed-size splitting cuts sentences and ideas in half, hurting retrieval precision.
Semantic chunking embeds consecutive sentences, computes cosine similarity, and
splits wherever similarity drops below a threshold (while enforcing a max_chars cap
so chunks never exceed context/embedding limits).
"""

import re

import numpy as np

from app.rag.embedder import Embedder

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")


class SemanticChunker:
    """Groups adjacent sentences with high cosine similarity into coherent chunks."""

    def __init__(
        self,
        embedder: Embedder,
        *,
        similarity_threshold: float = 0.45,
        max_chunk_chars: int = 900,
    ) -> None:
        self._embedder = embedder
        self._threshold = similarity_threshold
        self._max_chars = max_chunk_chars

    @staticmethod
    def split_sentences(text: str) -> list[str]:
        parts = [s.strip() for s in SENTENCE_SPLIT_RE.split(text.strip()) if s.strip()]
        return parts

    async def chunk(self, text: str) -> list[str]:
        """Split text into semantically coherent chunks bounded by max_chunk_chars."""
        sentences = self.split_sentences(text)
        if not sentences:
            return []
        if len(sentences) == 1:
            return [sentences[0][: self._max_chars]]

        embeddings = await self._embedder.embed_texts(sentences)
        chunks: list[str] = []
        current_group: list[str] = [sentences[0]]
        current_len = len(sentences[0])

        for i in range(1, len(sentences)):
            sim = float(np.dot(embeddings[i - 1], embeddings[i]))
            next_sent = sentences[i]
            exceeds_cap = current_len + 1 + len(next_sent) > self._max_chars

            if sim < self._threshold or exceeds_cap:
                chunks.append(" ".join(current_group))
                current_group = [next_sent]
                current_len = len(next_sent)
            else:
                current_group.append(next_sent)
                current_len += 1 + len(next_sent)

        if current_group:
            chunks.append(" ".join(current_group))
        return chunks
