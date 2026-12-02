"""Tests for layered PII redaction (Regex + NER) before chunking/embedding."""

from app.security.pii_redactor import PIIRedactor


def test_redacts_regex_pii_and_ner_person_names() -> None:
    redactor = PIIRedactor(enable_ner=True)
    sample = (
        "Employee John Doe reported an outage. Email john.doe@acme.io, "
        "phone 415-555-0199, SSN 123-45-6789, server IP 10.20.30.40, "
        "and leaked token sk-test1234567890abcdef."
    )
    res = redactor.redact(sample)

    assert "john.doe@acme.io" not in res.redacted_text
    assert "415-555-0199" not in res.redacted_text
    assert "123-45-6789" not in res.redacted_text
    assert "10.20.30.40" not in res.redacted_text
    assert "sk-test1234567890abcdef" not in res.redacted_text
    assert "John Doe" not in res.redacted_text
    assert "[REDACTED_EMAIL]" in res.redacted_text
    assert "[REDACTED_SSN]" in res.redacted_text
    assert "[REDACTED_PERSON]" in res.redacted_text
    assert res.redaction_count >= 5
