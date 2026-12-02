"""Tests for semantic chunking and persistent FAISS index survival across restarts."""

from app.rag.embedder import HashNGramEmbedder
from app.rag.faiss_store import PersistentFaissStore
from app.rag.semantic_chunker import SemanticChunker


async def test_semantic_chunker_splits_unrelated_topics() -> None:
    embedder = HashNGramEmbedder(dim=384)
    chunker = SemanticChunker(embedder, similarity_threshold=0.35, max_chunk_chars=900)
    doc = (
        "Kubernetes pods schedule containers across worker nodes. "
        "Kubernetes deployments manage replica sets and rolling updates. "
        "Banana bread requires ripe bananas, flour, sugar, and baking soda."
    )
    chunks = await chunker.chunk(doc)
    assert len(chunks) >= 2
    assert "Kubernetes" in chunks[0]
    assert "Banana bread" in chunks[-1]


async def test_faiss_persists_vectors_across_restarts(tmp_path) -> None:
    embedder = HashNGramEmbedder(dim=384)
    store1 = PersistentFaissStore(tmp_path, dim=384)
    vecs = await embedder.embed_texts(["PostgreSQL composite B-tree index optimization"])
    await store1.add_vectors(vecs, [42])
    assert store1.total_vectors == 1

    # Simulate container restart by creating a new PersistentFaissStore pointing to same dir.
    store2 = PersistentFaissStore(tmp_path, dim=384)
    assert store2.total_vectors == 1
    q_vec = (await embedder.embed_texts(["PostgreSQL B-tree index"]))[0]
    hits = await store2.search(q_vec, top_k=1)
    assert len(hits) == 1
    assert hits[0].chunk_id == 42
