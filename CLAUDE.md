# CLAUDE.md

Operator notes for agents editing this repo.

## Purpose
AegisMCP is a reference "AI Gateway" for agentic workloads targeting defense
and federal environments. It shows, in one small codebase, how to sit a
supervisor-led multi-agent graph behind a provider-agnostic HTTP surface,
call tools through a Model Context Protocol (MCP) server, and clamp the
request/response with input and output guardrails plus spans-based
observability.

## Architecture at a glance
- `src/aegis/mcp_server/` - JSON-RPC 2.0 MCP server and three seeded tools.
- `src/aegis/gateway/` - FastAPI app with `/health`, `/tools`, `/mcp`, and
  `/chat` endpoints plus provider adapters (Mock/OpenAI/Anthropic).
- `src/aegis/agents/` - minimal LangGraph-shaped state-graph engine and the
  supervisor/researcher/writer roles.
- `src/aegis/guardrails/` - prompt-injection scanner and PII/secret redactor.
- `src/aegis/observability/` - in-memory tracer compatible with OTel's
  `start_span(name) as span` shape.

## Library choices
- `langgraph` and the `mcp` PyPI package were deliberately avoided. Both
  have install/wheel fragility on Python 3.14 Windows and drag heavy
  transitive trees. The in-repo implementations preserve the same
  surface-level ergonomics and make the project's contribution easier to
  reason about.
- OpenTelemetry SDK is likewise vendored as a minimal in-memory tracer so
  `pytest -q` stays hermetic. If the real SDK is installed, swap
  `aegis.observability.tracer` for
  `opentelemetry.trace.get_tracer(__name__)` - the call sites are compatible.

## Running
- Tests: `pytest -q` from the repo root. `conftest.py` wires `src/` onto
  `sys.path`; no editable install is required.
- Demo: `python scripts/demo.py` - end-to-end multi-agent walkthrough.
- Server: `uvicorn aegis.gateway.app:app --reload` then `curl
  http://localhost:8000/health`.

## Extending with real LLMs
Populate `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`, then fill in the
`complete` methods on `OpenAIProvider` / `AnthropicProvider` in
`src/aegis/gateway/providers.py`. Everything else (guardrails, tracer,
graph) works unchanged.
