"""RAG query endpoint returning grounded answers with mandatory source citations."""

import hashlib
import json

from fastapi import APIRouter, Request

from app.rag.generator import RetrievedChunk
from app.schemas.rag import Citation, QueryRequest, QueryResponse

router = APIRouter(prefix="/v1", tags=["query"])


@router.post("/query", response_model=QueryResponse)
async def query_knowledge_base(payload: QueryRequest, request: Request) -> QueryResponse:
    """Embed query, search FAISS, load un-quarantined chunks, and answer with citations."""
    redis_client = getattr(request.app.state, "redis", None)
    cache_key = "aegis:q:" + hashlib.sha256(
        f"{payload.top_k}:{payload.query.strip().lower()}".encode()
    ).hexdigest()

    if redis_client is not None:
        try:
            cached_raw = await redis_client.get(cache_key)
            if cached_raw is not None:
                data = json.loads(
                    cached_raw.decode("utf-8") if isinstance(cached_raw, bytes) else cached_raw
                )
                return QueryResponse(**data, cached=True)
        except Exception:
            pass

    embedder = request.app.state.embedder
    faiss_store = request.app.state.faiss_store
    repo = request.app.state.repo
    generator = request.app.state.generator

    q_vec = (await embedder.embed_texts([payload.query]))[0]
    hits = await faiss_store.search(q_vec, top_k=payload.top_k)

    rows = await repo.fetch_chunks_by_ids([h.chunk_id for h in hits])
    by_id = {r["chunk_id"]: r for r in rows}

    retrieved: list[RetrievedChunk] = []
    citations: list[Citation] = []
    for hit in hits:
        row = by_id.get(hit.chunk_id)
        if row is None:
            continue
        retrieved.append(
            RetrievedChunk(
                chunk_id=hit.chunk_id,
                document_id=row["document_id"],
                filename=row["filename"],
                score=hit.score,
                text=row["redacted_text"],
            )
        )
        citations.append(
            Citation(
                chunk_id=hit.chunk_id,
                document_id=row["document_id"],
                filename=row["filename"],
                score=hit.score,
                snippet=row["redacted_text"][:240],
            )
        )

    answer = await generator.generate(payload.query, retrieved)
    response = QueryResponse(answer=answer, citations=citations, cached=False)

    if redis_client is not None and citations:
        try:
            await redis_client.set(
                cache_key,
                json.dumps({"answer": answer, "citations": [c.model_dump() for c in citations]}),
                ex=request.app.state.settings.query_cache_ttl_seconds,
            )
        except Exception:
            pass

    return response
