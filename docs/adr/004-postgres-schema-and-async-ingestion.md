# ADR-004: PostgreSQL Schema, Indexes & Async Background Ingestion

## Context
Document uploads involve slow operations (PII NER, semantic embedding, FAISS writes). Blocking the HTTP POST request causes timeouts and poor UX.

## Decision
Use PostgreSQL (`asyncpg` pool in FastAPI, `psycopg` in Django Admin) with normalized tables: `documents`, `ingestion_jobs`, `document_chunks`, and `audit_events`. `POST /v1/ingest` persists the job, pushes work onto a bounded `asyncio.Queue`, and immediately returns `202 Accepted` with `job_id`. Add B-tree indexes on `(status, created_at DESC)`, `(document_id, chunk_index)`, and `(quarantined)`.

## Alternatives Considered
* **Synchronous ingestion endpoint:** Times out on large PDFs/docs and blocks client apps.
* **No audit table:** Makes compliance debugging ("who uploaded what and why was it quarantined?") impossible.

## Consequences
* **Positive:** Non-blocking API with retry (`POST /v1/ingest/{job_id}/retry`), status polling, and full compliance audit trail.
* **Negative:** Bounded in-memory queue (`maxsize=500`) requires clients to retry on `503` during extreme bursts, and pending jobs in memory rely on DB `retry` if a worker crashes mid-job.

## Theory Mapping
* **DBMS:** Normalization, foreign keys, B-tree indexes on job status & foreign keys, transactions, connection pooling.
* **Python / asyncio:** Producer-consumer pattern with `asyncio.Queue`, bounded backpressure.
