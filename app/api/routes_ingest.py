"""Ingestion, status, retry, document listing, and audit trail endpoints."""

import hashlib

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status

from app.ingestion.worker import IngestionQueueFullError, IngestTask
from app.schemas.rag import IngestAcceptedResponse, IngestTextRequest

router = APIRouter(prefix="/v1", tags=["ingestion"])


@router.post("/ingest", response_model=IngestAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_text(payload: IngestTextRequest, request: Request) -> IngestAcceptedResponse:
    """Queue a plain-text/markdown document for async PII redaction & semantic indexing."""
    repo = request.app.state.repo
    worker = request.app.state.worker

    digest = hashlib.sha256(payload.content.encode("utf-8")).hexdigest()
    doc_id, job_id = await repo.create_document_and_job(
        filename=payload.filename,
        content_sha256=digest,
        raw_text=payload.content,
        uploaded_by=payload.uploaded_by,
    )
    try:
        worker.enqueue_nowait(
            IngestTask(
                job_id=job_id,
                document_id=doc_id,
                filename=payload.filename,
                raw_text=payload.content,
            )
        )
    except IngestionQueueFullError as exc:
        await repo.set_job_status(job_id, "failed", str(exc))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
            headers={"Retry-After": "5"},
        ) from exc

    return IngestAcceptedResponse(job_id=job_id, document_id=doc_id, status="pending")


@router.post("/ingest/file", response_model=IngestAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_file(
    request: Request,
    file: UploadFile = File(...),
    uploaded_by: str = Form(default="api_upload"),
) -> IngestAcceptedResponse:
    """Upload a UTF-8 text/markdown file for async background ingestion."""
    raw_bytes = await file.read()
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    payload = IngestTextRequest(
        filename=file.filename or "uploaded.txt",
        content=text,
        uploaded_by=uploaded_by,
    )
    return await ingest_text(payload, request)


@router.get("/ingest/{job_id}")
async def get_ingest_status(job_id: str, request: Request) -> dict:
    job = await request.app.state.repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
    return job


@router.post("/ingest/{job_id}/retry", response_model=IngestAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
async def retry_ingest_job(job_id: str, request: Request) -> IngestAcceptedResponse:
    """Re-queue an ingestion job using its stored backup text."""
    repo = request.app.state.repo
    worker = request.app.state.worker
    info = await repo.mark_job_for_retry(job_id)
    if info is None:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
    doc_id, filename, raw_text = info
    if not raw_text:
        raise HTTPException(status_code=409, detail="Job already completed or backup purged.")
    worker.enqueue_nowait(
        IngestTask(job_id=job_id, document_id=doc_id, filename=filename, raw_text=raw_text)
    )
    return IngestAcceptedResponse(job_id=job_id, document_id=doc_id, status="pending")


@router.get("/documents")
async def list_documents(request: Request, limit: int = 50) -> dict:
    items = await request.app.state.repo.list_documents(limit=max(1, min(limit, 200)))
    return {"items": items}


@router.get("/audit")
async def list_audit(request: Request, limit: int = 50) -> dict:
    items = await request.app.state.repo.list_audit_events(limit=max(1, min(limit, 200)))
    return {"items": items}
