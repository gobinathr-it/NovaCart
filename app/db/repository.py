"""PostgreSQL repository for documents, async ingestion jobs, chunks, and audit trail."""

import json
import uuid
from typing import Protocol

import asyncpg


class RagRepositoryProtocol(Protocol):
    async def create_document_and_job(
        self, *, filename: str, content_sha256: str, raw_text: str, uploaded_by: str
    ) -> tuple[int, str]: ...
    async def get_job(self, job_id: str) -> dict | None: ...
    async def mark_job_for_retry(self, job_id: str) -> tuple[int, str, str] | None: ...
    async def set_job_status(self, job_id: str, status: str, error_message: str = "") -> None: ...
    async def save_ingestion_results(
        self,
        *,
        document_id: int,
        job_id: str,
        pii_redactions: int,
        chunks: list[dict],
        status: str,
    ) -> list[int]: ...
    async def update_chunk_faiss_ids(self, pairs: list[tuple[int, int]]) -> None: ...
    async def fetch_chunks_by_ids(self, chunk_ids: list[int]) -> list[dict]: ...
    async def record_audit(
        self, *, event_type: str, actor: str, document_id: int | None, job_id: str | None, details: dict
    ) -> None: ...
    async def list_audit_events(self, limit: int = 50) -> list[dict]: ...
    async def list_documents(self, limit: int = 50) -> list[dict]: ...


class PostgresRagRepository:
    """Async PostgreSQL data access using parameterized SQL and transactions."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def create_document_and_job(
        self,
        *,
        filename: str,
        content_sha256: str,
        raw_text: str,
        uploaded_by: str,
    ) -> tuple[int, str]:
        job_uuid = uuid.uuid4()
        async with self._pool.acquire() as conn, conn.transaction():
            doc_id = await conn.fetchval(
                """
                INSERT INTO documents (filename, content_sha256, raw_char_count, uploaded_by)
                VALUES ($1, $2, $3, $4)
                RETURNING id
                """,
                filename,
                content_sha256,
                len(raw_text),
                uploaded_by,
            )
            await conn.execute(
                """
                INSERT INTO ingestion_jobs (id, document_id, status, raw_text_backup)
                VALUES ($1, $2, 'pending', $3)
                """,
                job_uuid,
                doc_id,
                raw_text,
            )
            await conn.execute(
                """
                INSERT INTO audit_events (document_id, job_id, event_type, actor, details)
                VALUES ($1, $2, 'INGEST_QUEUED', $3, $4::jsonb)
                """,
                doc_id,
                job_uuid,
                uploaded_by,
                json.dumps({"filename": filename}),
            )
        return int(doc_id), str(job_uuid)

    async def get_job(self, job_id: str) -> dict | None:
        row = await self._pool.fetchrow(
            """
            SELECT j.id::text AS job_id, j.document_id, d.filename, j.status,
                   j.total_chunks, j.indexed_chunks, j.quarantined_chunks,
                   j.error_message, j.created_at, j.updated_at
            FROM ingestion_jobs j
            JOIN documents d ON d.id = j.document_id
            WHERE j.id = $1::uuid
            """,
            job_id,
        )
        if row is None:
            return None
        return {
            "job_id": row["job_id"],
            "document_id": row["document_id"],
            "filename": row["filename"],
            "status": row["status"],
            "total_chunks": row["total_chunks"],
            "indexed_chunks": row["indexed_chunks"],
            "quarantined_chunks": row["quarantined_chunks"],
            "error_message": row["error_message"],
            "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat(),
        }

    async def mark_job_for_retry(self, job_id: str) -> tuple[int, str, str] | None:
        async with self._pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow(
                """
                UPDATE ingestion_jobs
                SET status = 'pending', error_message = '', updated_at = NOW()
                WHERE id = $1::uuid
                RETURNING document_id, raw_text_backup
                """,
                job_id,
            )
            if row is None:
                return None
            filename = await conn.fetchval(
                "SELECT filename FROM documents WHERE id = $1",
                row["document_id"],
            )
            await conn.execute(
                """
                INSERT INTO audit_events (document_id, job_id, event_type, actor, details)
                VALUES ($1, $2::uuid, 'INGEST_RETRIED', 'api', '{}'::jsonb)
                """,
                row["document_id"],
                job_id,
            )
            return int(row["document_id"]), str(filename), str(row["raw_text_backup"])

    async def set_job_status(self, job_id: str, status: str, error_message: str = "") -> None:
        await self._pool.execute(
            """
            UPDATE ingestion_jobs
            SET status = $2, error_message = $3, updated_at = NOW()
            WHERE id = $1::uuid
            """,
            job_id,
            status,
            error_message,
        )

    async def save_ingestion_results(
        self,
        *,
        document_id: int,
        job_id: str,
        pii_redactions: int,
        chunks: list[dict],
        status: str,
    ) -> list[int]:
        """Persist redacted chunks, quarantine flags, and job counts atomically."""
        clean_chunk_ids: list[int] = []
        indexed_count = sum(1 for c in chunks if not c["quarantined"])
        quarantined_count = sum(1 for c in chunks if c["quarantined"])

        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(
                "UPDATE documents SET pii_redactions = $2 WHERE id = $1",
                document_id,
                pii_redactions,
            )
            await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", document_id)
            for idx, item in enumerate(chunks):
                chunk_id = await conn.fetchval(
                    """
                    INSERT INTO document_chunks (document_id, chunk_index, redacted_text, quarantined, injection_reason)
                    VALUES ($1, $2, $3, $4, $5)
                    RETURNING id
                    """,
                    document_id,
                    idx,
                    item["text"],
                    item["quarantined"],
                    item["reason"],
                )
                if not item["quarantined"]:
                    clean_chunk_ids.append(int(chunk_id))

            await conn.execute(
                """
                UPDATE ingestion_jobs
                SET status = $2,
                    total_chunks = $3,
                    indexed_chunks = $4,
                    quarantined_chunks = $5,
                    raw_text_backup = CASE WHEN $2 IN ('completed', 'partial_quarantined') THEN '' ELSE raw_text_backup END,
                    updated_at = NOW()
                WHERE id = $1::uuid
                """,
                job_id,
                status,
                len(chunks),
                indexed_count,
                quarantined_count,
            )
        return clean_chunk_ids

    async def update_chunk_faiss_ids(self, pairs: list[tuple[int, int]]) -> None:
        if not pairs:
            return
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.executemany(
                "UPDATE document_chunks SET faiss_vector_id = $2 WHERE id = $1",
                pairs,
            )

    async def fetch_chunks_by_ids(self, chunk_ids: list[int]) -> list[dict]:
        if not chunk_ids:
            return []
        rows = await self._pool.fetch(
            """
            SELECT c.id AS chunk_id, c.document_id, d.filename, c.redacted_text
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.id = ANY($1::bigint[]) AND c.quarantined = FALSE
            """,
            chunk_ids,
        )
        return [dict(r) for r in rows]

    async def record_audit(
        self,
        *,
        event_type: str,
        actor: str,
        document_id: int | None,
        job_id: str | None,
        details: dict,
    ) -> None:
        await self._pool.execute(
            """
            INSERT INTO audit_events (document_id, job_id, event_type, actor, details)
            VALUES ($1, $2::uuid, $3, $4, $5::jsonb)
            """,
            document_id,
            job_id,
            event_type,
            actor,
            json.dumps(details),
        )

    async def list_audit_events(self, limit: int = 50) -> list[dict]:
        rows = await self._pool.fetch(
            """
            SELECT id, document_id, job_id::text AS job_id, event_type, actor, details, created_at
            FROM audit_events
            ORDER BY created_at DESC
            LIMIT $1
            """,
            limit,
        )
        return [
            {
                "id": r["id"],
                "document_id": r["document_id"],
                "job_id": r["job_id"],
                "event_type": r["event_type"],
                "actor": r["actor"],
                "details": json.loads(r["details"]) if isinstance(r["details"], str) else r["details"],
                "created_at": r["created_at"].isoformat(),
            }
            for r in rows
        ]

    async def list_documents(self, limit: int = 50) -> list[dict]:
        rows = await self._pool.fetch(
            """
            SELECT d.id, d.filename, d.raw_char_count, d.pii_redactions, d.uploaded_by, d.created_at,
                   j.id::text AS latest_job_id, j.status AS latest_status, j.quarantined_chunks
            FROM documents d
            LEFT JOIN LATERAL (
                SELECT id, status, quarantined_chunks
                FROM ingestion_jobs
                WHERE document_id = d.id
                ORDER BY created_at DESC
                LIMIT 1
            ) j ON TRUE
            ORDER BY d.created_at DESC
            LIMIT $1
            """,
            limit,
        )
        return [
            {
                "id": r["id"],
                "filename": r["filename"],
                "raw_char_count": r["raw_char_count"],
                "pii_redactions": r["pii_redactions"],
                "uploaded_by": r["uploaded_by"],
                "latest_job_id": r["latest_job_id"],
                "latest_status": r["latest_status"],
                "quarantined_chunks": r["quarantined_chunks"] or 0,
                "created_at": r["created_at"].isoformat(),
            }
            for r in rows
        ]
