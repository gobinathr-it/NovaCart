"""Shared fixtures for AegisRAG unit & API tests (in-memory FakeRagRepository + temp FAISS)."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI

from app.api.routes_health import router as health_router
from app.api.routes_ingest import router as ingest_router
from app.api.routes_query import router as query_router
from app.config import Settings
from app.ingestion.worker import IngestionWorker
from app.rag.embedder import HashNGramEmbedder
from app.rag.faiss_store import PersistentFaissStore
from app.rag.generator import GroundedGenerator
from app.rag.semantic_chunker import SemanticChunker
from app.security.injection_filter import PromptInjectionFilter
from app.security.pii_redactor import PIIRedactor


class FakeRagRepository:
    """In-memory repository satisfying RagRepositoryProtocol for fast tests."""

    def __init__(self) -> None:
        self.docs: dict[int, dict] = {}
        self.jobs: dict[str, dict] = {}
        self.chunks: dict[int, dict] = {}
        self.audit: list[dict] = []
        self._doc_seq = 0
        self._chunk_seq = 0

    async def create_document_and_job(
        self, *, filename: str, content_sha256: str, raw_text: str, uploaded_by: str
    ) -> tuple[int, str]:
        self._doc_seq += 1
        doc_id = self._doc_seq
        job_id = str(uuid.uuid4())
        now = datetime.now(UTC).isoformat()
        self.docs[doc_id] = {
            "id": doc_id,
            "filename": filename,
            "content_sha256": content_sha256,
            "raw_char_count": len(raw_text),
            "pii_redactions": 0,
            "uploaded_by": uploaded_by,
            "created_at": now,
        }
        self.jobs[job_id] = {
            "job_id": job_id,
            "document_id": doc_id,
            "filename": filename,
            "status": "pending",
            "total_chunks": 0,
            "indexed_chunks": 0,
            "quarantined_chunks": 0,
            "error_message": "",
            "raw_text_backup": raw_text,
            "created_at": now,
            "updated_at": now,
        }
        await self.record_audit(
            event_type="INGEST_QUEUED",
            actor=uploaded_by,
            document_id=doc_id,
            job_id=job_id,
            details={"filename": filename},
        )
        return doc_id, job_id

    async def get_job(self, job_id: str) -> dict | None:
        job = self.jobs.get(job_id)
        if not job:
            return None
        return {k: v for k, v in job.items() if k != "raw_text_backup"}

    async def mark_job_for_retry(self, job_id: str) -> tuple[int, str, str] | None:
        job = self.jobs.get(job_id)
        if not job:
            return None
        job["status"] = "pending"
        job["error_message"] = ""
        return job["document_id"], job["filename"], job["raw_text_backup"]

    async def set_job_status(self, job_id: str, status: str, error_message: str = "") -> None:
        if job_id in self.jobs:
            self.jobs[job_id]["status"] = status
            self.jobs[job_id]["error_message"] = error_message

    async def save_ingestion_results(
        self,
        *,
        document_id: int,
        job_id: str,
        pii_redactions: int,
        chunks: list[dict],
        status: str,
    ) -> list[int]:
        self.docs[document_id]["pii_redactions"] = pii_redactions
        clean_ids: list[int] = []
        for idx, item in enumerate(chunks):
            self._chunk_seq += 1
            cid = self._chunk_seq
            self.chunks[cid] = {
                "chunk_id": cid,
                "document_id": document_id,
                "chunk_index": idx,
                "redacted_text": item["text"],
                "quarantined": item["quarantined"],
                "reason": item["reason"],
                "faiss_vector_id": None,
            }
            if not item["quarantined"]:
                clean_ids.append(cid)

        job = self.jobs[job_id]
        job["status"] = status
        job["total_chunks"] = len(chunks)
        job["indexed_chunks"] = len(clean_ids)
        job["quarantined_chunks"] = len(chunks) - len(clean_ids)
        if status in ("completed", "partial_quarantined"):
            job["raw_text_backup"] = ""
        return clean_ids

    async def update_chunk_faiss_ids(self, pairs: list[tuple[int, int]]) -> None:
        for cid, fid in pairs:
            if cid in self.chunks:
                self.chunks[cid]["faiss_vector_id"] = fid

    async def fetch_chunks_by_ids(self, chunk_ids: list[int]) -> list[dict]:
        out: list[dict] = []
        for cid in chunk_ids:
            ch = self.chunks.get(cid)
            if ch and not ch["quarantined"]:
                out.append(
                    {
                        "chunk_id": cid,
                        "document_id": ch["document_id"],
                        "filename": self.docs[ch["document_id"]]["filename"],
                        "redacted_text": ch["redacted_text"],
                    }
                )
        return out

    async def record_audit(
        self, *, event_type: str, actor: str, document_id: int | None, job_id: str | None, details: dict
    ) -> None:
        self.audit.insert(
            0,
            {
                "id": len(self.audit) + 1,
                "document_id": document_id,
                "job_id": job_id,
                "event_type": event_type,
                "actor": actor,
                "details": details,
                "created_at": datetime.now(UTC).isoformat(),
            },
        )

    async def list_audit_events(self, limit: int = 50) -> list[dict]:
        return self.audit[:limit]

    async def list_documents(self, limit: int = 50) -> list[dict]:
        return list(self.docs.values())[:limit]


def build_test_app(index_dir: Path) -> tuple[FastAPI, FakeRagRepository, IngestionWorker]:
    repo = FakeRagRepository()
    embedder = HashNGramEmbedder(dim=384)
    store = PersistentFaissStore(index_dir, dim=384)
    redactor = PIIRedactor(enable_ner=True)
    chunker = SemanticChunker(embedder, similarity_threshold=0.4, max_chunk_chars=500)
    inj_filter = PromptInjectionFilter(threshold=0.5)
    generator = GroundedGenerator()
    worker = IngestionWorker(repo, redactor, chunker, inj_filter, embedder, store)

    app = FastAPI()
    app.include_router(health_router)
    app.include_router(ingest_router)
    app.include_router(query_router)
    app.state.settings = Settings()
    app.state.repo = repo
    app.state.embedder = embedder
    app.state.faiss_store = store
    app.state.generator = generator
    app.state.worker = worker
    app.state.redis = None
    app.state.db_pool = None
    return app, repo, worker
