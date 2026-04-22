# AegisMCP Project Plan

## Goals
- Demonstrate an end-to-end agentic AI platform relevant to defense-IT work:
  Model Context Protocol, multi-agent orchestration, AI Gateway,
  guardrails, and observability, all exercisable offline.
- Keep the repo installable and testable on any supported Python (3.11+)
  with no external LLM dependency, so reviewers can run `pytest` in 30s.
- Make the resume story defensible: every headline capability (MCP server,
  graph engine, tracer, guardrails) was implemented in this repo rather
  than wired to a third-party black box.

## Milestones
- M1 - MCP server and tools (done)
  - JSON-RPC 2.0 envelope, `initialize` / `list_tools` / `call_tool`.
  - `search_incidents`, `fetch_policy`, `summarize_report` over seed data.
- M2 - AI Gateway (done)
  - FastAPI app with `/health`, `/tools`, `/mcp`, `/chat`.
  - Provider-agnostic adapter with Mock default and OpenAI/Anthropic stubs.
- M3 - Multi-agent graph (done)
  - Supervisor -> Researcher -> Writer handoff.
  - Minimal in-repo state-graph engine with max-step guard.
- M4 - Guardrails (done)
  - Input scanner for prompt injection / exfiltration.
  - Output scanner with PII and credential redaction.
- M5 - Observability (done)
  - In-memory tracer with nested spans, latency, and attributes.
  - Tracer spans emitted across gateway, guardrails, and every agent node.
- M6 - Packaging and CI (done)
  - `pyproject.toml`, pinned `requirements.txt`, Dockerfile, compose file.
  - GitHub Actions matrix (Ubuntu, Py 3.11 / 3.12).

## Future work
- Real MCP handshake over stdio/WebSocket with a Claude Desktop client.
- Kubernetes manifests and a Helm chart for cluster deployment.
- Streaming chat responses (server-sent events) and async provider calls.
- Eval harness: fixture-driven golden transcripts for regression testing.
- Pluggable vector store and retrieval-augmented researcher node.
- OpenTelemetry OTLP exporter wired behind the in-memory tracer.
- Role-based allowlists per tool and per tenant.

## Non-goals
- Re-implementing a general-purpose LLM provider - the Mock is sufficient
  for CI and the real adapters are intentionally left as a few-line stub.
- Full MCP spec coverage - only the subset used by the gateway is built.
