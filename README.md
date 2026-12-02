# AegisRAG

Security-first Retrieval-Augmented Generation (RAG) platform built with **FastAPI**, **PostgreSQL**, **Redis**, **FAISS**, **Django Admin**, **Ragas CI**, and a **React (Vite)** dashboard.

## Features
- **PII Redaction Before Embedding:** Two-layer redactor (`app/security/pii_redactor.py`) runs deterministic regex first, then NER (Microsoft Presidio when installed, with a lightweight heuristic fallback for zero-model CI) *before* chunking and embedding.
- **Prompt-Injection Quarantine at Ingest:** Scans every chunk (`app/security/injection_filter.py`) for instruction overrides, system prompt exfiltration, hidden HTML directives, and zero-width characters. Suspicious chunks are quarantined in PostgreSQL and **never indexed in FAISS**.
- **Semantic Chunking & Persistent FAISS:** Splits documents at semantic cosine-similarity drops (`app/rag/semantic_chunker.py`) and stores normalized embeddings in `faiss.IndexFlatIP` persisted atomically to disk (`app/rag/faiss_store.py`).
- **Async Ingestion REST API + Audit Trail:** `POST /v1/ingest`, `POST /v1/ingest/file`, `GET /v1/ingest/{job_id}`, `POST /v1/ingest/{job_id}/retry`, `GET /v1/documents`, `GET /v1/audit`.
- **Django Admin Control Plane:** Dedicated Django Admin portal (`admin_portal/`) for inspecting documents, quarantined chunks, job statuses, and audit trails while keeping RAG logic strictly in FastAPI.
- **Cited Answers:** `POST /v1/query` returns grounded answers with explicit `[chunk:<id>]` source citations.
- **Ragas CI Quality Gate:** `evals/run_ragas_eval.py` evaluates faithfulness, answer relevance, and context recall and fails CI if scores drop below thresholds.

## Architecture & ADRs
- [Architecture Diagram & Security Notes](docs/architecture.md)
- [ADR-001: FastAPI + Django Admin Separation](docs/adr/001-fastapi-plus-django-admin-split.md)
- [ADR-002: Persistent FAISS IndexFlatIP](docs/adr/002-faiss-persistent-vector-index.md)
- [ADR-003: PII Redaction & Injection Quarantine](docs/adr/003-pii-redaction-and-injection-quarantine.md)
- [ADR-004: PostgreSQL Schema & Async Ingestion](docs/adr/004-postgres-schema-and-async-ingestion.md)
- [10 Interview Q&As](docs/interview_qa.md)

## Quick Start (Docker Compose)
```bash
cp .env.example .env
docker compose up --build
```
- FastAPI RAG API: `http://localhost:8001`
- Django Admin Portal: `http://localhost:8002/admin/`
- React Dashboard: `http://localhost:5174`

## Running Tests & Ragas CI Gate Locally
```bash
python -m venv .venv
.venv\Scripts\activate  # Windows
pip install -e ".[dev]"
pytest -v
python -m evals.run_ragas_eval
```

## Benchmarks
Run `locust -f tests/load/locustfile.py --host http://localhost:8001` against Docker Compose to measure query latency and throughput on your hardware:

| Metric | Measured Value | Notes |
| --- | --- | --- |
| Query p50 latency | `<run locust>` | Warm FAISS + Redis cache |
| Ragas Gate (offline proxy / live) | `<run run_ragas_eval.py>` | Fails build if < 0.75 |

## Known Limitations / Honest Tradeoffs
1. **Default Offline Embedder:** Defaults to `HashNGramEmbedder` (`EMBEDDER_BACKEND=hash`) so Docker and CI work with zero external API keys or multi-GB model downloads. Switch `EMBEDDER_BACKEND=openai` or `sentence-transformers` for true semantic paraphrase recall.
2. **Heuristic NER Fallback:** If `presidio-analyzer` + spaCy models are not installed, `PIIRedactor` falls back to regex + title-cased name context heuristics, which will miss untagged names.
3. **Heuristic Injection Filter:** Regex + zero-width detection catches known prompt-injection patterns fast, but determined adversarial paraphrases require a dedicated ML classifier or LLM guard model.

## 60-Second Interview Explanation
> "I built AegisRAG, an enterprise-style RAG system designed around OWASP LLM security. Before any document is chunked or embedded, a two-layer PII redactor masks emails, SSNs, keys, and person names so private data never enters vector space. Next, a semantic chunker splits text by meaning shifts rather than fixed character windows, and an injection filter quarantines any chunk containing instruction overrides—keeping poisoned chunks out of the persistent FAISS `IndexFlatIP` index while logging everything to PostgreSQL. Ingestion runs asynchronously on a bounded `asyncio.Queue` with retry and audit endpoints, compliance teams review quarantined chunks in Django Admin, every query answer includes chunk-level citations, and a Ragas CI gate blocks merges if faithfulness, relevance, or recall fall below threshold."
