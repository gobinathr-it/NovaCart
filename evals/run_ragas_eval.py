"""Ragas evaluation and CI quality gate (faithfulness, answer_relevance, context_recall).

Why this matters (LLM Evaluation & CI/CD):
RAG regressions happen silently when chunking, thresholds, or prompts change.
This script runs the pipeline on a golden dataset, computes Ragas metrics (using
`ragas` when OPENAI_API_KEY + ragas are present, or deterministic lexical-grounding
proxies in offline CI so builds stay zero-cost and reproducible), and exits with
code 1 if any metric falls below threshold.
"""

import asyncio
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from app.rag.embedder import HashNGramEmbedder
from app.rag.faiss_store import PersistentFaissStore
from app.rag.generator import GroundedGenerator, RetrievedChunk
from app.rag.semantic_chunker import SemanticChunker
from app.security.injection_filter import PromptInjectionFilter
from app.security.pii_redactor import PIIRedactor
from evals.golden_dataset import GOLDEN_CASES


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


def _offline_ragas_proxies(
    question: str,
    answer: str,
    contexts: list[str],
    ground_truth: str,
) -> tuple[float, float, float]:
    """Deterministic zero-API fallback approximating faithfulness, relevance, and recall."""
    ans_tok = _tokens(answer)
    ctx_tok = _tokens(" ".join(contexts))
    gt_tok = _tokens(ground_truth)
    q_tok = _tokens(question)

    faithfulness = len(ans_tok & ctx_tok) / max(1, len(ans_tok - {"based", "retrieved", "company", "documents", "chunk"}))
    answer_relevance = len(ans_tok & (q_tok | gt_tok)) / max(1, len(q_tok))
    context_recall = len(ctx_tok & gt_tok) / max(1, len(gt_tok))
    return (
        min(1.0, round(faithfulness, 4)),
        min(1.0, round(answer_relevance, 4)),
        min(1.0, round(context_recall, 4)),
    )


async def evaluate() -> dict:
    min_faith = float(os.environ.get("RAGAS_MIN_FAITHFULNESS", "0.75"))
    min_rel = float(os.environ.get("RAGAS_MIN_ANSWER_RELEVANCE", "0.75"))
    min_recall = float(os.environ.get("RAGAS_MIN_CONTEXT_RECALL", "0.75"))

    embedder = HashNGramEmbedder(dim=384)
    redactor = PIIRedactor(enable_ner=False)
    chunker = SemanticChunker(embedder, similarity_threshold=0.2, max_chunk_chars=900)
    inj_filter = PromptInjectionFilter()
    generator = GroundedGenerator()

    records: list[dict] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        store = PersistentFaissStore(Path(tmpdir), dim=384)
        chunk_map: dict[int, tuple[str, str]] = {}
        next_id = 1

        for idx, case in enumerate(GOLDEN_CASES):
            red = redactor.redact(case["document_text"])
            chunks = await chunker.chunk(red.redacted_text)
            clean_chunks = [c for c in chunks if not inj_filter.scan(c).is_suspicious]
            ids = list(range(next_id, next_id + len(clean_chunks)))
            next_id += len(clean_chunks)
            for cid, text in zip(ids, clean_chunks, strict=True):
                chunk_map[cid] = (f"doc_{idx}.txt", text)
            vecs = await embedder.embed_texts(clean_chunks)
            await store.add_vectors(vecs, ids)

        for case in GOLDEN_CASES:
            q_vec = (await embedder.embed_texts([case["question"]]))[0]
            hits = await store.search(q_vec, top_k=2)
            retrieved = [
                RetrievedChunk(
                    chunk_id=h.chunk_id,
                    document_id=1,
                    filename=chunk_map[h.chunk_id][0],
                    score=h.score,
                    text=chunk_map[h.chunk_id][1],
                )
                for h in hits
            ]
            answer = await generator.generate(case["question"], retrieved)
            contexts = [r.text for r in retrieved]
            records.append(
                {
                    "question": case["question"],
                    "answer": answer,
                    "contexts": contexts,
                    "ground_truth": case["ground_truth"],
                }
            )

    mode = "offline_proxy"
    if os.environ.get("OPENAI_API_KEY"):
        try:
            from datasets import Dataset  # type: ignore
            from ragas import evaluate as ragas_evaluate  # type: ignore
            from ragas.metrics import answer_relevancy, context_recall, faithfulness  # type: ignore

            ds = Dataset.from_list(records)
            res = ragas_evaluate(ds, metrics=[faithfulness, answer_relevancy, context_recall])
            scores = {
                "faithfulness": round(float(res["faithfulness"]), 4),
                "answer_relevance": round(float(res["answer_relevancy"]), 4),
                "context_recall": round(float(res["context_recall"]), 4),
            }
            mode = "ragas_live"
        except Exception as exc:
            print(f"Live Ragas failed ({exc}); falling back to offline proxy.")
            mode = "offline_proxy"

    if mode == "offline_proxy":
        f_scores, r_scores, c_scores = [], [], []
        for rec in records:
            f, r, c = _offline_ragas_proxies(
                rec["question"], rec["answer"], rec["contexts"], rec["ground_truth"]
            )
            f_scores.append(f)
            r_scores.append(r)
            c_scores.append(c)
        scores = {
            "faithfulness": round(sum(f_scores) / len(f_scores), 4),
            "answer_relevance": round(sum(r_scores) / len(r_scores), 4),
            "context_recall": round(sum(c_scores) / len(c_scores), 4),
        }

    passed = (
        scores["faithfulness"] >= min_faith
        and scores["answer_relevance"] >= min_rel
        and scores["context_recall"] >= min_recall
    )
    report = {
        "mode": mode,
        "thresholds": {
            "faithfulness": min_faith,
            "answer_relevance": min_rel,
            "context_recall": min_recall,
        },
        "scores": scores,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    result = asyncio.run(evaluate())
    sys.exit(0 if result["passed"] else 1)
