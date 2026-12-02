"""Unmanaged Django models mapping to FastAPI's PostgreSQL tables for document/ingestion admin."""

from django.db import models


class Document(models.Model):
    filename = models.CharField(max_length=255)
    content_sha256 = models.CharField(max_length=64)
    raw_char_count = models.IntegerField()
    pii_redactions = models.IntegerField()
    uploaded_by = models.CharField(max_length=120)
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "documents"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.filename} ({self.pii_redactions} PII redacted)"


class IngestionJob(models.Model):
    id = models.UUIDField(primary_key=True)
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
    status = models.CharField(max_length=32)
    total_chunks = models.IntegerField()
    indexed_chunks = models.IntegerField()
    quarantined_chunks = models.IntegerField()
    error_message = models.TextField()
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "ingestion_jobs"
        ordering = ["-created_at"]


class DocumentChunk(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
    chunk_index = models.IntegerField()
    redacted_text = models.TextField()
    quarantined = models.BooleanField()
    injection_reason = models.CharField(max_length=255)
    faiss_vector_id = models.BigIntegerField(null=True)
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "document_chunks"
        ordering = ["document", "chunk_index"]


class AuditEvent(models.Model):
    document = models.ForeignKey(Document, on_delete=models.SET_NULL, null=True)
    job_id = models.UUIDField(null=True)
    event_type = models.CharField(max_length=64)
    actor = models.CharField(max_length=120)
    details = models.JSONField()
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "audit_events"
        ordering = ["-created_at"]
