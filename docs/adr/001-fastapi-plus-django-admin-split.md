# ADR-001: FastAPI Core RAG + Django Admin Separation

## Context
AegisRAG needs both a high-concurrency async API for ingestion/vector search/LLM calls and a rich internal admin UI for compliance officers to inspect documents, quarantined chunks, and audit trails.

## Decision
Keep all core RAG, PII redaction, injection filtering, and FAISS search inside **FastAPI**, and run **Django + Django Admin** as a separate lightweight service strictly for document, job, quarantine, and audit management over the shared PostgreSQL database.

## Alternatives Considered
* **Django-only with DRF:** Sync ORM and admin-heavy middleware add friction to async background ingestion and streaming/LLM I/O.
* **Custom React admin from scratch:** Reinventing CRUD tables, filtering, and RBAC takes weeks when Django Admin provides it out of the box.

## Consequences
* **Positive:** Clean separation of concerns (CQRS-like split); FastAPI stays lean and async; Django Admin gives instant auditability.
* **Negative:** Two Python services to deploy in Docker Compose, sharing one PostgreSQL schema (`managed = False` models in Django).

## Theory Mapping
* **Software Architecture:** Separation of Concerns, Microservice / Control-Plane vs Data-Plane split.
* **Python / asyncio:** Async event loop for I/O-bound ingestion and LLM calls in FastAPI.
