"""FastAPI entrypoint and lifespan wiring for AegisRAG."""

from contextlib import asynccontextmanager

import httpx
import redis.asyncio as aioredis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_health import router as health_router
from app.api.routes_ingest import router as ingest_router
from app.api.routes_query import router as query_router
from app.config import Settings, get_settings
from app.db.pool import create_db_pool
from app.db.repository import PostgresRagRepository
from app.ingestion.worker import IngestionWorker
from app.rag.embedder import (
    Embedder,
    HashNGramEmbedder,
    OpenAIEmbedder,
    SentenceTransformerEmbedder,
)
from app.rag.faiss_store import PersistentFaissStore
from app.rag.generator import GroundedGenerator
from app.rag.semantic_chunker import SemanticChunker
from app.security.injection_filter import PromptInjectionFilter
from app.security.pii_redactor import PIIRedactor


def _build_embedder(cfg: Settings, client: httpx.AsyncClient) -> Embedder:
    if cfg.embedder_backend == "openai" and cfg.openai_api_key:
        return OpenAIEmbedder(
            client,
            api_key=cfg.openai_api_key,
            base_url=cfg.openai_base_url,
            model=cfg.openai_embedding_model,
            dim=cfg.embedding_dim,
        )
    if cfg.embedder_backend == "sentence-transformers":
        return SentenceTransformerEmbedder(dim=cfg.embedding_dim)
    return HashNGramEmbedder(dim=cfg.embedding_dim)


def build_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        http_client = httpx.AsyncClient(
            http2=True,
            timeout=httpx.Timeout(connect=2.0, read=30.0, write=10.0, pool=5.0),
        )
        redis_client = aioredis.from_url(cfg.redis_url, decode_responses=False)
        db_pool = await create_db_pool(cfg.database_url)
        repo = PostgresRagRepository(db_pool)

        embedder = _build_embedder(cfg, http_client)
        faiss_store = PersistentFaissStore(cfg.faiss_index_dir, dim=embedder.dim)
        redactor = PIIRedactor(enable_ner=cfg.enable_presidio_ner)
        chunker = SemanticChunker(
            embedder,
            similarity_threshold=cfg.semantic_similarity_threshold,
            max_chunk_chars=cfg.max_chunk_chars,
        )
        inj_filter = PromptInjectionFilter(threshold=cfg.injection_quarantine_threshold)
        generator = GroundedGenerator(
            http_client,
            openai_api_key=cfg.openai_api_key,
            openai_base_url=cfg.openai_base_url,
            model=cfg.openai_chat_model,
        )
        worker = IngestionWorker(
            repo,
            redactor,
            chunker,
            inj_filter,
            embedder,
            faiss_store,
            maxsize=cfg.ingest_queue_maxsize,
        )
        worker.start()

        app.state.settings = cfg
        app.state.redis = redis_client
        app.state.db_pool = db_pool
        app.state.repo = repo
        app.state.embedder = embedder
        app.state.faiss_store = faiss_store
        app.state.generator = generator
        app.state.worker = worker

        try:
            yield
        finally:
            await worker.stop()
            await http_client.aclose()
            await redis_client.aclose()
            await db_pool.close()

    app = FastAPI(title=cfg.app_name, version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health_router)
    app.include_router(ingest_router)
    app.include_router(query_router)
    return app


app = build_app()
