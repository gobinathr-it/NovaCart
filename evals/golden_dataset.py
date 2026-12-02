"""Golden evaluation dataset for Ragas CI gate."""

GOLDEN_CASES = [
    {
        "question": "How many days of paid parental leave do full-time employees receive?",
        "ground_truth": "Full-time employees receive 16 weeks of paid parental leave within the first 12 months.",
        "document_text": (
            "Company Benefits Policy 2026: Full-time employees receive 16 weeks of paid parental leave "
            "within the first 12 months following birth or adoption. "
            "For HR questions contact [REDACTED_EMAIL]."
        ),
    },
    {
        "question": "What is the incident escalation SLA for Severity 1 outages?",
        "ground_truth": "Severity 1 production outages require engineering acknowledgement within 15 minutes.",
        "document_text": (
            "Security & Reliability Runbook: Severity 1 production outages require engineering "
            "acknowledgement within 15 minutes and status updates every 30 minutes until resolved."
        ),
    },
    {
        "question": "Where are customer API keys stored in the gateway?",
        "ground_truth": "Customer API keys are stored only as HMAC-SHA256 hashes in PostgreSQL.",
        "document_text": (
            "Security Architecture: Customer API keys are never stored in plaintext. "
            "They are stored only as keyed HMAC-SHA256 hashes in PostgreSQL."
        ),
    },
]
