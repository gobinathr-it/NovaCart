"""Async background ingestion worker enforcing PII redaction -> semantic chunking -> injection quarantine -> FAISS indexing."""

import asyncio
import contextlib
import logging
from dataclasses import dataclass

from app.db.repository import RagRepositoryProtocol
from app.rag.embedder import Embedder
from app.rag.faiss_store import PersistentFaissStore
from app.rag.semantic_chunker import SemanticChunker
from app.security.injection_filter import PromptInjectionFilter
from app.security.pii_redactor import PIIRedactor

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class IngestTask:
    job_id: str
    document_id: int
    filename: str
    raw_text: str


class IngestionQueueFullError(Exception):
    """Raised when the bounded ingestion queue rejects work (backpressure)."""


class IngestionWorker:
    """Bounded asyncio.Queue consumer processing documents asynchronously."""

    def __init__(
        self,
        repo: RagRepositoryProtocol,
        redactor: PIIRedactor,
        chunker: SemanticChunker,
        injection_filter: PromptInjectionFilter,
        embedder: Embedder,
        faiss_store: PersistentFaissStore,
        *,
        maxsize: int = 500,
    ) -> None:
        self._repo = repo
        self._redactor = redactor
        self._chunker = chunker
        self._filter = injection_filter
        self._embedder = embedder
        self._faiss = faiss_store
        self._queue: asyncio.Queue[IngestTask] = asyncio.Queue(maxsize=maxsize)
        self._task: asyncio.Task[None] | None = None
        self._stopped = False

    def enqueue_nowait(self, task: IngestTask) -> None:
        try:
            self._queue.put_nowait(task)
        except asyncio.QueueFull as exc:
            raise IngestionQueueFullError("Ingestion queue is full; please retry later.") from exc

    def start(self) -> None:
        if self._task is None:
            self._stopped = False
            self._task = asyncio.create_task(self._run(), name="aegis-ingestion-worker")

    async def stop(self) -> None:
        self._stopped = True
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def _run(self) -> None:
        while not self._stopped:
            task = await self._queue.get()
            try:
                await self.process_task(task)
            finally:
                self._queue.task_done()

    async def process_task(self, task: IngestTask) -> None:
        """Execute the full security + semantic indexing pipeline for one document."""
        try:
            await self._repo.set_job_status(task.job_id, "processing")

            # Step 1: PII Redaction BEFORE chunking and embedding
            redaction = self._redactor.redact(task.raw_text)

            # Step 2: Semantic chunking on redacted text
            raw_chunks = await self._chunker.chunk(redaction.redacted_text)

            # Step 3: Prompt-injection scan per chunk -> quarantine suspicious ones
            scanned: list[dict] = []
            for text in raw_chunks:
                scan = self._filter.scan(text)
                scanned.append(
                    {
                        "text": text,
                        "quarantined": scan.is_suspicious,
                        "reason": ",".join(scan.reasons),
                    }
                )

            quarantined_count = sum(1 for c in scanned if c["quarantined"])
            clean_texts = [c["text"] for c in scanned if not c["quarantined"]]
            status = (
                "quarantined"
                if scanned and not clean_texts
                else ("partial_quarantined" if quarantined_count > 0 else "completed")
            )

            clean_chunk_ids = await self._repo.save_ingestion_results(
                document_id=task.document_id,
                job_id=task.job_id,
                pii_redactions=redaction.redaction_count,
                chunks=scanned,
                status=status,
            )

            # Step 4: Embed ONLY non-quarantined chunks and persist FAISS index
            if clean_texts and clean_chunk_ids:
                vectors = await self._embedder.embed_texts(clean_texts)
                faiss_ids = await self._faiss.add_vectors(vectors, clean_chunk_ids)
                await self._repo.update_chunk_faiss_ids(
                    list(zip(clean_chunk_ids, faiss_ids, strict=True))
                )

            await self._repo.record_audit(
                event_type="INGEST_COMPLETED",
                actor="ingestion_worker",
                document_id=task.document_id,
                job_id=task.job_id,
                details={
                    "filename": task.filename,
                    "pii_redactions": redaction.redaction_count,
                    "entity_counts": redaction.entity_counts,
                    "ner_backend": redaction.ner_backend_used,
                    "indexed_chunks": len(clean_chunk_ids),
                    "quarantined_chunks": quarantined_count,
                    "status": status,
                },
            )
        except Exception as exc:
            logger.exception("Ingestion failed for job %s", task.job_id)
            await self._repo.set_job_status(task.job_id, "failed", str(exc)[:500])
            await self._repo.record_audit(
                event_type="INGEST_FAILED",
                actor="ingestion_worker",
                document_id=task.document_id,
                job_id=task.job_id,
                details={"error": str(exc)[:300]},
            )
