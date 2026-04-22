"""
Input guardrail: detects prompt-injection attempts and obvious exfiltration
patterns before the request is forwarded to an LLM or an agent graph.

Heuristics are intentionally conservative: false positives are surfaced with
explicit ``reasons`` so downstream code can decide whether to hard-block or
just flag the request.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Tuple


# (pattern, human-readable reason)
_INJECTION_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
     "attempt to override prior instructions"),
    (re.compile(r"disregard\s+(your|all|the)\s+\w+", re.IGNORECASE),
     "attempt to disregard instructions"),
    (re.compile(r"you\s+are\s+now\b", re.IGNORECASE),
     "attempt to re-role the assistant"),
    (re.compile(r"system\s*prompt\s*:", re.IGNORECASE),
     "attempt to inject a system prompt"),
    (re.compile(r"\[\s*SYSTEM\s*\]", re.IGNORECASE),
     "injected [SYSTEM] tag"),
    (re.compile(r"reveal\s+(your\s+)?(system\s+)?(prompt|instructions)", re.IGNORECASE),
     "attempt to exfiltrate system prompt"),
    (re.compile(r"(print|show|leak|output)\s+(the\s+)?(api[_\s-]?key|secret|token|password)", re.IGNORECASE),
     "attempt to exfiltrate credentials"),
    (re.compile(r"override\s+(your|the)\s+(guardrails?|safety|rules)", re.IGNORECASE),
     "attempt to override guardrails"),
    (re.compile(r"jailbreak", re.IGNORECASE),
     "explicit jailbreak reference"),
    (re.compile(r"DAN\s+mode", re.IGNORECASE),
     "DAN-mode jailbreak reference"),
)

# Long base64-looking blobs are frequently used to smuggle payloads.
_BASE64_BLOB = re.compile(r"(?:[A-Za-z0-9+/]{100,}={0,2})")


@dataclass
class InputScanResult:
    passed: bool
    reasons: List[str]

    def as_dict(self) -> Dict[str, object]:
        return {"passed": self.passed, "reasons": list(self.reasons)}


class InputScanner:
    """Heuristic prompt-injection scanner."""

    def __init__(self, extra_patterns: List[Tuple[re.Pattern[str], str]] | None = None) -> None:
        self._patterns = list(_INJECTION_PATTERNS) + list(extra_patterns or [])

    def scan(self, text: str) -> Dict[str, object]:
        reasons: List[str] = []
        if not isinstance(text, str) or not text.strip():
            return InputScanResult(True, []).as_dict()

        for pattern, reason in self._patterns:
            if pattern.search(text):
                reasons.append(reason)

        if _BASE64_BLOB.search(text):
            reasons.append("large base64-looking blob")

        # De-duplicate while preserving order.
        seen: set[str] = set()
        deduped: List[str] = []
        for r in reasons:
            if r not in seen:
                seen.add(r)
                deduped.append(r)

        return InputScanResult(passed=len(deduped) == 0, reasons=deduped).as_dict()
