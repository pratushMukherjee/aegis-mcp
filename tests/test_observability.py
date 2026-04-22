"""Tests for the in-repo tracer."""

from __future__ import annotations

import time

from aegis.observability.tracer import Tracer


def test_tracer_records_single_span() -> None:
    tr = Tracer()
    with tr.start_span("outer", component="test") as span:
        time.sleep(0.001)
        span.set_attribute("ok", True)
    assert len(tr.spans) == 1
    s = tr.spans[0]
    assert s.name == "outer"
    assert s.duration_ms is not None and s.duration_ms > 0
    assert s.attributes["component"] == "test"
    assert s.attributes["ok"] is True


def test_tracer_records_nested_spans_with_parent() -> None:
    tr = Tracer()
    with tr.start_span("outer") as outer:
        with tr.start_span("inner") as inner:
            time.sleep(0.001)
            assert inner.parent_id == outer.span_id

    assert len(tr.spans) == 2
    names = [s.name for s in tr.spans]
    # Inner closes first, then outer.
    assert names == ["inner", "outer"]
    inner_span = tr.spans[0]
    outer_span = tr.spans[1]
    assert inner_span.parent_id == outer_span.span_id
    assert outer_span.duration_ms >= inner_span.duration_ms
    assert inner_span.duration_ms > 0


def test_tracer_reset_clears_spans() -> None:
    tr = Tracer()
    with tr.start_span("a"):
        pass
    assert tr.spans
    tr.reset()
    assert tr.spans == []


def test_tracer_to_list_shape() -> None:
    tr = Tracer()
    with tr.start_span("a", foo=1):
        with tr.start_span("b", bar=2):
            pass
    exported = tr.to_list()
    assert len(exported) == 2
    for item in exported:
        assert set(item.keys()) == {"name", "span_id", "parent_id", "duration_ms", "attributes"}
