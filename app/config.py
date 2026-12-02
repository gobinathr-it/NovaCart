"""Typed configuration for AegisRAG loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "aegis-rag"
    environment: str = "development"

    database_url: str = "postgresql://aegis:aegis@localhost:5432/aegis_rag"
    redis_url: str = "redis://localhost:6379/0"

    embedder_backend: str = "hash"
    embedding_dim: int = 384
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_chat_model: str = "gpt-4o-mini"

    enable_presidio_ner: bool = True
    injection_quarantine_threshold: float = 0.5

    faiss_index_dir: str = "./data/faiss"
    semantic_similarity_threshold: float = 0.45
    max_chunk_chars: int = 900
    ingest_queue_maxsize: int = 500
    query_cache_ttl_seconds: int = 120


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
