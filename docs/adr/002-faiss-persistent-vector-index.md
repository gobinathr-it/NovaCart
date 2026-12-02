# ADR-002: Persistent FAISS IndexFlatIP with Normalized Embeddings

## Context
We need fast, local vector similarity search for company document chunks that persists across container restarts without requiring an external managed vector DB.

## Decision
Use **FAISS `IndexFlatIP`** (Inner Product) over L2-normalized embeddings (mathematically equivalent to **cosine similarity**), persisted atomically to a mounted volume (`faiss.index` + `id_map.json`).

## Alternatives Considered
* **pgvector:** Great for hybrid SQL filtering, but FAISS gives microsecond in-memory vector search and demonstrates explicit vector index serialization/recovery.
* **In-memory NumPy array only:** Loses the index on restart and doesn't scale as cleanly as FAISS SIMD kernels.

## Consequences
* **Positive:** Exact cosine nearest-neighbor search in sub-millisecond time; survives restarts via mounted Docker volume.
* **Negative:** Single-writer index file requires serialized updates (`asyncio.Lock`) and limits horizontal scaling of writers unless moved to a shared vector store later.

## Theory Mapping
* **LLM Concepts:** Dense embeddings, L2 normalization, inner product vs cosine similarity (`cos(a,b) = a·b` when `||a||=||b||=1`).
* **Systems Engineering:** Atomic file replacement (`os.replace`) for crash-safe persistence.
