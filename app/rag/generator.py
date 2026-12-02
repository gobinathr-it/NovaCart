"""Grounded answer generator with mandatory inline citations.

Why this matters (LLM Concepts - Hallucination & Grounding):
Constraining the prompt to answer ONLY from retrieved chunks and attaching
explicit [chunk:<id>] citations reduces hallucination and makes every claim
auditable back to the source document.
"""

from dataclasses import dataclass

import httpx


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk_id: int
    document_id: int
    filename: str
    score: float
    text: str


class GroundedGenerator:
    """Generates cited answers via OpenAI when configured, or extractive grounding offline."""

    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        *,
        openai_api_key: str = "",
        openai_base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
    ) -> None:
        self._client = client
        self._api_key = openai_api_key
        self._base_url = openai_base_url.rstrip("/")
        self._model = model

    async def generate(self, query: str, chunks: list[RetrievedChunk]) -> str:
        if not chunks:
            return "No relevant un-quarantined context was found in the knowledge base to answer this question."

        context_lines = [
            f"[chunk:{c.chunk_id} | file:{c.filename} | score:{c.score}] {c.text}"
            for c in chunks
        ]
        context_block = "\n\n".join(context_lines)

        if self._api_key and self._client is not None:
            system_msg = (
                "You are a secure enterprise RAG assistant. Answer ONLY using the provided "
                "context chunks. Cite sources inline as [chunk:<id>]. If the context is "
                "insufficient, say you do not have enough information."
            )
            resp = await self._client.post(
                f"{self._base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "temperature": 0.0,
                    "messages": [
                        {"role": "system", "content": system_msg},
                        {"role": "user", "content": f"Context:\n{context_block}\n\nQuestion: {query}"},
                    ],
                },
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

        # Deterministic offline grounded summary when no external LLM key is set.
        top_snippets = " ".join(f"{c.text} [chunk:{c.chunk_id}]" for c in chunks[:2])
        return f"Based on the retrieved company documents: {top_snippets}"
