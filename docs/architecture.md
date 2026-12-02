# AegisRAG — Architecture & System Design

## 1. System Architecture Diagram

```mermaid
flowchart LR
    User["User / React Dashboard"] --> API["FastAPI RAG Service (Port 8001)"]
    AdminUser["Compliance Admin"] --> Django["Django Admin Portal (Port 8002)"]

    subgraph IngestPipeline["Async Background Ingestion Pipeline"]
        direction TB
        Upload["POST /v1/ingest"] --> JobQ["Bounded asyncio.Queue Worker"]
        JobQ --> PII["1. PII Redactor (Regex -> Presidio NER)"]
        PII --> Chunk["2. Semantic Chunker (Embedding Cosine Drop)"]
        Chunk --> Guard["3. Prompt-Injection Filter"]
        Guard -->|"Clean Chunks"| Embed["4. Embedder + FAISS IndexFlatIP"]
        Guard -->|"Suspicious Chunks"| Quar["Quarantine + Audit Trail"]
    end

    subgraph QueryPipeline["Grounded Query Pipeline"]
        direction TB
        Q["POST /v1/query"] --> QEmb["Embed Query"]
        QEmb --> Search["FAISS Cosine Search (top_k)"]
        Search --> Ground["Grounded LLM Generator + Citations"]
    end

    API --> IngestPipeline
    API --> QueryPipeline
    Embed -->|"Persist to Disk Volume"| FAISS["FAISS Index File (.faiss)"]
    JobQ --> PG["PostgreSQL (Documents, Jobs, Chunks, Audit)"]
    Search --> PG
    Django -->|"Document & Quarantine Mgmt Only"| PG
    API <-->|"Query Cache"| Redis["Redis (Query Cache + Job Coordination)"]
```

## 2. Security & Reliability Design

* **Defense-in-Depth Before Indexing (OWASP LLM01 & PII):**
  1. **PII Redaction First:** Deterministic regex masks high-confidence patterns (emails, phones, SSNs, cards, bearer tokens) *before* an NER pass (Microsoft Presidio when available) catches names/locations/orgs. This runs *before* chunking and embedding so raw PII never enters vector space.
  2. **Prompt-Injection Quarantine:** Every chunk is scanned for instruction-override patterns (`ignore previous instructions`, system-tag spoofing, hidden HTML comments, role hijacking). Suspicious chunks are stored with `quarantined=true` in PostgreSQL for audit review and **never inserted into FAISS**.
* **Persistence & Recovery:** FAISS lives on a mounted Docker volume (`faiss.index` + `id_map.json`) saved atomically (`write temp -> os.replace`) after each ingestion job, surviving container restarts.
* **Scaling, Caching & Backpressure:**
  * Redis caches repeated query results (`SHA-256(query, top_k)`).
  * Ingestion uses a bounded `asyncio.Queue(maxsize=500)` returning `202 Accepted` immediately; if the queue is full, the API returns `503 Retry-After` (backpressure).
  * External LLM calls use explicit `httpx` timeouts and exponential backoff + full jitter.
