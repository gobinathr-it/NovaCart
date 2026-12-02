# ADR-003: Layered PII Redaction & Prompt-Injection Quarantine at Ingest

## Context
Enterprise RAG systems face two major risks: leaking sensitive PII into vector embeddings (OWASP LLM06) and indexing poisoned documents containing indirect prompt injections (OWASP LLM01).

## Decision
1. Run a **two-layer PII redactor** (deterministic regex first, then NER via Microsoft Presidio when installed) **before** semantic chunking and embedding.
2. Run a **prompt-injection detector** on each chunk at ingest time. Suspicious chunks are marked `quarantined = TRUE` in PostgreSQL, recorded in `audit_events`, and **excluded from FAISS**.

## Alternatives Considered
* **Filtering only at query time:** Too late—PII is already stored in embeddings, and injection payloads still consume retrieval slots.
* **Regex-only PII:** Misses contextual person/organization names; layered Regex + NER improves recall.

## Consequences
* **Positive:** Vectors never encode raw SSNs/emails/cards; poisoned instructions cannot enter top-k context.
* **Negative:** Regex/heuristic injection filters can produce false positives (mitigated by Django Admin review/quarantine visibility) and cannot catch every novel adversarial paraphrase without a trained classifier.

## Theory Mapping
* **Security:** OWASP LLM01 (Prompt Injection), OWASP LLM06 (Sensitive Information Disclosure), Defense in Depth, Audit Trails.
* **NLP / LLM Concepts:** Named Entity Recognition (NER), semantic chunking vs fixed-size splitting.
