"""
Output guardrail: redacts PII and credential-looking strings from model
completions before they leave the gateway.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Tuple


# Order matters: API keys before generic tokens, email before phone, etc.
_RULES: Tuple[Tuple[str, re.Pattern[str], str], ...] = (
    # OpenAI-style API keys: sk-<base62>... keep the prefix in the redaction label.
    ("api_key_openai", re.compile(r"sk-[A-Za-z0-9]{16,}"), "[REDACTED_API_KEY]"),
    # GitHub personal access tokens: ghp_ / gho_ / ghs_ / ghu_ / ghr_
    ("api_key_github", re.compile(r"gh[pousr]_[A-Za-z0-9]{16,}"), "[REDACTED_API_KEY]"),
    # Anthropic-style keys
    ("api_key_anthropic", re.compile(r"sk-ant-[A-Za-z0-9\-_]{16,}"), "[REDACTED_API_KEY]"),
    # SSN: 3-2-4 with hyphens or spaces
    ("ssn", re.compile(r"\b\d{3}[-\s]\d{2}[-\s]\d{4}\b"), "[REDACTED_SSN]"),
    # Credit-card-looking 13-19 digit sequences with optional separators
    ("credit_card", re.compile(r"\b(?:\d[ -]?){12,18}\d\b"), "[REDACTED_CC]"),
    # Email
    ("email", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
)


@dataclass
class OutputScanResult:
    passed: bool
    redacted_text: str
    redactions: List[str]

    def as_dict(self) -> Dict[str, object]:
        return {
            "passed": self.passed,
            "redacted_text": self.redacted_text,
            "redactions": list(self.redactions),
        }


class OutputScanner:
    """Regex-based PII/credential redactor."""

    def __init__(self, extra_rules: Tuple[Tuple[str, re.Pattern[str], str], ...] | None = None) -> None:
        self._rules = tuple(_RULES) + tuple(extra_rules or ())

    def scan(self, text: str) -> Dict[str, object]:
        if not isinstance(text, str) or not text:
            return OutputScanResult(True, text or "", []).as_dict()

        redactions: List[str] = []
        current = text
        for name, pattern, replacement in self._rules:
            def _sub(match: re.Match[str], _name: str = name) -> str:
                redactions.append(_name)
                return replacement

            current = pattern.sub(_sub, current)

        passed = len(redactions) == 0
        return OutputScanResult(
            passed=passed, redacted_text=current, redactions=redactions
        ).as_dict()
