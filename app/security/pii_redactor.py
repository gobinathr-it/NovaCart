"""Two-layer PII Redaction (Regex first -> NER second) executed BEFORE chunking/embedding.

Why this matters (Security - OWASP LLM06 Sensitive Data Disclosure):
If raw emails, SSNs, or personal names are embedded into FAISS, vectors or retrieved
snippets can leak private data to unauthorized users. Running deterministic regex
followed by NER (Microsoft Presidio when installed) before chunking ensures raw
PII never enters the vector index.
"""

import re
from dataclasses import dataclass, field
from typing import Protocol


class NERBackend(Protocol):
    """Pluggable NER detector returning (start, end, entity_type) spans."""

    def detect_entities(self, text: str) -> list[tuple[int, int, str]]: ...


class PresidioNERBackend:
    """Microsoft Presidio NER wrapper with safe lazy initialization."""

    def __init__(self) -> None:
        self._analyzer = None
        self._available = False
        try:
            from presidio_analyzer import AnalyzerEngine  # type: ignore

            self._analyzer = AnalyzerEngine()
            self._available = True
        except Exception:
            self._available = False

    @property
    def is_available(self) -> bool:
        return self._available

    def detect_entities(self, text: str) -> list[tuple[int, int, str]]:
        if not self._available or self._analyzer is None or not text.strip():
            return []
        results = self._analyzer.analyze(
            text=text,
            entities=["PERSON", "LOCATION", "ORGANIZATION", "NRP"],
            language="en",
        )
        return [(r.start, r.end, r.entity_type) for r in results]


class HeuristicNERBackend:
    """Lightweight fallback NER when Presidio/spaCy models are absent in CI."""

    _NAME_CONTEXT = re.compile(
        r"\b(?:Mr\.|Mrs\.|Ms\.|Dr\.|Employee|Patient|Customer|Contact)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b"
    )

    def detect_entities(self, text: str) -> list[tuple[int, int, str]]:
        return [(m.start(1), m.end(1), "PERSON") for m in self._NAME_CONTEXT.finditer(text)]


REGEX_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("API_KEY", re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b")),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("CREDIT_CARD", re.compile(r"\b(?:\d[ -]*?){13,16}\b")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}(?!\d)")),
    ("IP_ADDRESS", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
)


@dataclass(frozen=True, slots=True)
class RedactionResult:
    redacted_text: str
    redaction_count: int
    entity_counts: dict[str, int] = field(default_factory=dict)
    ner_backend_used: str = "none"


class PIIRedactor:
    """Applies Regex layer first, then NER layer, returning masked text and audit counts."""

    def __init__(self, ner_backend: NERBackend | None = None, *, enable_ner: bool = True) -> None:
        self._enable_ner = enable_ner
        if ner_backend is not None:
            self._ner = ner_backend
            self._ner_name = type(ner_backend).__name__
        elif enable_ner:
            presidio = PresidioNERBackend()
            if presidio.is_available:
                self._ner = presidio
                self._ner_name = "PresidioNERBackend"
            else:
                self._ner = HeuristicNERBackend()
                self._ner_name = "HeuristicNERBackend"
        else:
            self._ner = None
            self._ner_name = "disabled"

    def redact(self, text: str) -> RedactionResult:
        """Mask PII spans using Layer 1 (Regex) followed by Layer 2 (NER)."""
        counts: dict[str, int] = {}
        current = text

        # Layer 1: Deterministic Regex
        for label, pattern in REGEX_RULES:
            def _replace(match: re.Match[str], tag: str = label) -> str:
                counts[tag] = counts.get(tag, 0) + 1
                return f"[REDACTED_{tag}]"

            current = pattern.sub(_replace, current)

        # Layer 2: NER (Presidio or Heuristic fallback)
        if self._enable_ner and self._ner is not None:
            spans = self._ner.detect_entities(current)
            # Filter out spans intersecting existing [REDACTED_...] tags and apply reverse order.
            filtered: list[tuple[int, int, str]] = []
            for start, end, etype in sorted(spans, key=lambda x: x[0], reverse=True):
                segment = current[start:end]
                if "REDACTED_" in segment or start < 0 or end > len(current) or start >= end:
                    continue
                if filtered and end > filtered[-1][0]:
                    continue
                filtered.append((start, end, etype))
                current = f"{current[:start]}[REDACTED_{etype}]{current[end:]}"
                counts[etype] = counts.get(etype, 0) + 1

        total = sum(counts.values())
        return RedactionResult(
            redacted_text=current,
            redaction_count=total,
            entity_counts=counts,
            ner_backend_used=self._ner_name,
        )
