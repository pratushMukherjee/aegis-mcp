"""Lightweight in-process tracer used as an OpenTelemetry stand-in."""

from aegis.observability.tracer import Tracer, Span, tracer

__all__ = ["Tracer", "Span", "tracer"]
