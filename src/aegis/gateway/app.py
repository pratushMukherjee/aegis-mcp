"""
AegisMCP AI Gateway.

A single FastAPI app that composes:
    InputScanner -> (LLM provider | agent graph) -> OutputScanner

All critical paths emit tracer spans so latency and tool usage can be
audited. The MCP JSON-RPC surface is re-exposed through ``POST /mcp`` so
external callers can list/invoke tools without needing a separate process.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from fastapi import FastAPI
from pydantic import BaseModel, Field

from aegis.agents.roles import build_graph
from aegis.gateway.providers import LLMProvider, get_provider
from aegis.guardrails.input_scanner import InputScanner
from aegis.guardrails.output_scanner import OutputScanner
from aegis.mcp_server.server import MCPServer
from aegis.mcp_server.tools import build_default_server
from aegis.observability.tracer import tracer


class ChatMessage(BaseModel):
    role: str = Field(..., description="system | user | assistant")
    content: str


class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    provider: Optional[str] = Field(default="mock")
    use_agents: bool = Field(default=False)


class GuardrailReport(BaseModel):
    input_passed: bool
    output_passed: bool
    input_reasons: List[str] = Field(default_factory=list)
    output_redactions: List[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    content: str
    trace_id: str
    latency_ms: float
    guardrail: GuardrailReport
    provider: str
    tokens_used: int = 0
    agent_trace: List[str] = Field(default_factory=list)
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)


class JsonRpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: Optional[Any] = None
    method: str
    params: Optional[Dict[str, Any]] = None


def build_app(mcp: Optional[MCPServer] = None) -> FastAPI:
    """Factory -- lets tests inject their own MCPServer with a custom seed path."""

    mcp_server = mcp or build_default_server()
    input_scanner = InputScanner()
    output_scanner = OutputScanner()

    app = FastAPI(
        title="AegisMCP Gateway",
        version="0.1.0",
        description="Multi-Agent AI Gateway over Model Context Protocol.",
    )

    @app.get("/health")
    def health() -> Dict[str, Any]:
        return {"status": "ok", "service": "aegis-mcp", "version": "0.1.0"}

    @app.get("/tools")
    def tools() -> Dict[str, Any]:
        return mcp_server.list_tools()

    @app.post("/mcp")
    def mcp_passthrough(req: JsonRpcRequest) -> Dict[str, Any]:
        return mcp_server.handle(req.model_dump())

    @app.post("/chat", response_model=ChatResponse)
    def chat(req: ChatRequest) -> ChatResponse:
        trace_id = uuid.uuid4().hex
        with tracer.start_span("gateway.chat", trace_id=trace_id) as span:
            # --- 1. Input guardrail ----------------------------------
            last_user = ""
            for m in reversed(req.messages):
                if m.role == "user":
                    last_user = m.content
                    break

            with tracer.start_span("guardrail.input") as gs:
                scan_in = input_scanner.scan(last_user)
                gs.set_attribute("passed", scan_in["passed"])

            if not scan_in["passed"]:
                span.set_attribute("blocked", True)
                return ChatResponse(
                    content="Request blocked by input guardrail.",
                    trace_id=trace_id,
                    latency_ms=_span_ms(span),
                    guardrail=GuardrailReport(
                        input_passed=False,
                        output_passed=True,
                        input_reasons=list(scan_in["reasons"]),
                    ),
                    provider=req.provider or "mock",
                )

            provider: LLMProvider = get_provider(req.provider)
            agent_trace: List[str] = []
            tool_calls: List[Dict[str, Any]] = []

            # --- 2. Completion (agents or direct) --------------------
            if req.use_agents:
                with tracer.start_span("agents.run") as ags:
                    graph = build_graph(mcp_server, provider)
                    initial = {
                        "messages": [m.model_dump() for m in req.messages],
                        "question": last_user,
                    }
                    final_state = graph.run(initial)
                    content = final_state.get("answer") or ""
                    tokens_used = int(final_state.get("tokens_used", 0))
                    provider_name = final_state.get("provider_name", provider.name)
                    agent_trace = list(final_state.get("trace", []))
                    tool_calls = list(final_state.get("tool_calls", []))
                    ags.set_attribute("steps", final_state.get("steps", 0))
            else:
                with tracer.start_span("provider.complete") as ps:
                    completion = provider.complete([m.model_dump() for m in req.messages])
                    content = completion["content"]
                    tokens_used = int(completion.get("tokens_used", 0))
                    provider_name = completion.get("provider", provider.name)
                    ps.set_attribute("tokens_used", tokens_used)

            # --- 3. Output guardrail --------------------------------
            with tracer.start_span("guardrail.output") as gs:
                scan_out = output_scanner.scan(content)
                gs.set_attribute("redactions", len(scan_out["redactions"]))

            final_content = scan_out["redacted_text"]

            span.set_attribute("provider", provider_name)
            span.set_attribute("tokens_used", tokens_used)
            span.set_attribute("use_agents", req.use_agents)

            return ChatResponse(
                content=final_content,
                trace_id=trace_id,
                latency_ms=_span_ms(span),
                guardrail=GuardrailReport(
                    input_passed=True,
                    output_passed=bool(scan_out["passed"]),
                    input_reasons=[],
                    output_redactions=list(scan_out["redactions"]),
                ),
                provider=provider_name,
                tokens_used=tokens_used,
                agent_trace=agent_trace,
                tool_calls=tool_calls,
            )

    return app


def _span_ms(span: Any) -> float:
    """Return a reasonable latency value even mid-span (pre-close)."""
    if getattr(span, "duration_ms", None):
        return float(span.duration_ms)
    import time

    start = getattr(span, "start_ts", None)
    if start is None:
        return 0.0
    return max((time.perf_counter() - start) * 1000.0, 1e-4)


# Default app instance for ``uvicorn aegis.gateway.app:app``.
app = build_app()
