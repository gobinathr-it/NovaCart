-- Why this matters (DBMS):
-- Normalized schema for AegisRAG shared between FastAPI (data plane) and Django Admin (control plane).
-- Indexes target job polling (status, created_at), chunk lookups (document_id, chunk_index),
-- and quarantine compliance reviews (quarantined).

CREATE TABLE IF NOT EXISTS documents (
    id              BIGSERIAL PRIMARY KEY,
    filename        VARCHAR(255) NOT NULL,
    content_sha256  CHAR(64)     NOT NULL,
    raw_char_count  INTEGER      NOT NULL DEFAULT 0,
    pii_redactions  INTEGER      NOT NULL DEFAULT 0,
    uploaded_by     VARCHAR(120) NOT NULL DEFAULT 'api',
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id              UUID         PRIMARY KEY,
    document_id     BIGINT       NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    status          VARCHAR(32)  NOT NULL,
    total_chunks    INTEGER      NOT NULL DEFAULT 0,
    indexed_chunks  INTEGER      NOT NULL DEFAULT 0,
    quarantined_chunks INTEGER   NOT NULL DEFAULT 0,
    error_message   TEXT         NOT NULL DEFAULT '',
    raw_text_backup TEXT         NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id                BIGSERIAL PRIMARY KEY,
    document_id       BIGINT       NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index       INTEGER      NOT NULL,
    redacted_text     TEXT         NOT NULL,
    quarantined       BOOLEAN      NOT NULL DEFAULT FALSE,
    injection_reason  VARCHAR(255) NOT NULL DEFAULT '',
    faiss_vector_id   BIGINT       NULL,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_events (
    id              BIGSERIAL PRIMARY KEY,
    document_id     BIGINT       NULL REFERENCES documents(id) ON DELETE SET NULL,
    job_id          UUID         NULL,
    event_type      VARCHAR(64)  NOT NULL,
    actor           VARCHAR(120) NOT NULL DEFAULT 'system',
    details         JSONB        NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_jobs_status_created ON ingestion_jobs (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_chunks_doc_idx ON document_chunks (document_id, chunk_index);
CREATE INDEX IF NOT EXISTS idx_chunks_quarantined ON document_chunks (quarantined);
CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_events (created_at DESC);
