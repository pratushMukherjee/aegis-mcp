"""
Minimal tracer that mirrors the OpenTelemetry span shape without requiring
the full SDK. Spans are recorded in-memory and can be inspected or exported
by tests and the demo CLI.

If you later install the real OTel SDK, replace ``tracer`` with an
``opentelemetry.trace.get_tracer(__name__)`` call -- the API surface used by
the rest of the codebase (``start_span`` as a context manager) is compatible.
"""

from __future__ import annotations

import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional


@dataclass
class Span:
    """Recorded span entry."""

    name: str
    span_id: str
    parent_id: Optional[str]
    start_ts: float
    end_ts: Optional[float] = None
    duration_ms: Optional[float] = None
    attributes: Dict[str, Any] = field(default_factory=dict)

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value


class Tracer:
    """In-memory tracer supporting nested spans via a stack."""

    def __init__(self) -> None:
        self.spans: List[Span] = []
        self._stack: List[Span] = []

    def reset(self) -> None:
        self.spans.clear()
        self._stack.clear()

    @contextmanager
    def start_span(self, name: str, **attributes: Any) -> Iterator[Span]:
        parent_id = self._stack[-1].span_id if self._stack else None
        span = Span(
            name=name,
            span_id=uuid.uuid4().hex,
            parent_id=parent_id,
            start_ts=time.perf_counter(),
            attributes=dict(attributes),
        )
        self._stack.append(span)
        try:
            yield span
        finally:
            span.end_ts = time.perf_counter()
            # Guarantee a strictly positive duration even on very fast paths
            # on Windows where perf_counter resolution can collapse repeated
            # reads into the same tick.
            raw = (span.end_ts - span.start_ts) * 1000.0
            span.duration_ms = max(raw, 1e-4)
            self._stack.pop()
            self.spans.append(span)

    def current(self) -> Optional[Span]:
        return self._stack[-1] if self._stack else None

    def to_list(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": s.name,
                "span_id": s.span_id,
                "parent_id": s.parent_id,
                "duration_ms": s.duration_ms,
                "attributes": dict(s.attributes),
            }
            for s in self.spans
        ]


# Module-level singleton used across the codebase.
tracer = Tracer()
