"""Django Admin registrations for document, quarantine, and audit management."""

from django.contrib import admin

from documents.models import AuditEvent, Document, DocumentChunk, IngestionJob


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("id", "filename", "pii_redactions", "raw_char_count", "uploaded_by", "created_at")
    search_fields = ("filename", "uploaded_by", "content_sha256")
    readonly_fields = ("content_sha256", "created_at")


@admin.register(IngestionJob)
class IngestionJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "document",
        "status",
        "total_chunks",
        "indexed_chunks",
        "quarantined_chunks",
        "updated_at",
    )
    list_filter = ("status",)
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(DocumentChunk)
class DocumentChunkAdmin(admin.ModelAdmin):
    list_display = ("id", "document", "chunk_index", "quarantined", "injection_reason", "faiss_vector_id")
    list_filter = ("quarantined",)
    search_fields = ("redacted_text", "injection_reason")


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ("id", "event_type", "actor", "document", "job_id", "created_at")
    list_filter = ("event_type", "actor")
    readonly_fields = ("details", "created_at")
