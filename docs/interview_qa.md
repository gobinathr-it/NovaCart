# AegisRAG — 10 Interview Questions & Short Answers

1. **Why run PII redaction *before* chunking and embedding instead of only redacting answers?**  
   If PII is embedded first, vector representations and stored chunks still retain sensitive data (OWASP LLM06), and an injection or retrieval leak can expose it. Redacting pre-chunk ensures raw PII never touches FAISS.

2. **Why layer Regex + NER instead of using Regex alone?**  
   Regex excels at structured secrets (emails, SSNs, API keys), while NER (Presidio) catches unstructured entities like person names, locations, and organizations.

3. **How does the prompt-injection filter protect the RAG pipeline?**  
   At ingest time, suspicious chunks (e.g., `"ignore previous instructions"`, hidden HTML directives, zero-width chars) are flagged `quarantined=TRUE` in Postgres and skipped when adding vectors to FAISS, so they are never retrieved.

4. **Why semantic chunking instead of fixed 500-character splitting?**  
   Fixed-size splits cut mid-sentence or mix unrelated topics into one vector, diluting cosine similarity. Semantic chunking groups adjacent sentences with high embedding similarity and splits on topic shifts.

5. **Why L2-normalize vectors when using FAISS `IndexFlatIP`?**  
   The inner product of two unit vectors equals their cosine similarity (`cos(a, b) = a · b` when `||a|| = ||b|| = 1`), giving exact cosine nearest-neighbor search in FAISS.

6. **How does the FAISS index survive container restarts?**  
   It is saved to a mounted Docker volume using atomic file replacement (`write temp -> os.replace`) for both `aegis.faiss` and `id_map.json`, then reloaded during FastAPI startup.

7. **Why separate FastAPI (RAG) and Django Admin instead of building everything in Django?**  
   FastAPI gives native `asyncio` concurrency for background ingestion queues and LLM HTTP calls, while Django Admin provides instant compliance CRUD UI over the same PostgreSQL tables (`managed = False`).

8. **How does AegisRAG prevent ingestion bursts from crashing the server?**  
   `POST /v1/ingest` pushes jobs onto a bounded `asyncio.Queue(maxsize=500)` and returns `202 Accepted`; when full, it returns `503` with `Retry-After` (backpressure).

9. **What do the three Ragas CI metrics measure?**  
   *Faithfulness* checks whether the answer is grounded in retrieved chunks (low hallucination); *Answer Relevance* checks whether the answer addresses the question; *Context Recall* checks whether retrieval found the facts needed for the ground truth.

10. **What are the honest gaps of regex/heuristic injection detection?**  
    Heuristics catch explicit override phrases and hidden tokens with sub-millisecond latency, but can miss clever paraphrases—production systems pair them with a fine-tuned classifier or LLM guard.
