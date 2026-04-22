# AegisMCP

**Multi-Agent AI Gateway over Model Context Protocol** - a reference
agentic-AI platform built for defense-IT workloads, with every headline
capability implemented in-repo so reviewers can run and reason about it
in minutes.

## Features

- **Model Context Protocol (MCP) server** with a JSON-RPC 2.0 envelope
  and three seeded tools (`search_incidents`, `fetch_policy`,
  `summarize_report`).
- **AI Gateway** in FastAPI exposing `/health`, `/tools`, `/mcp`, and
  `/chat`, with a provider-agnostic LLM adapter (Mock by default;
  OpenAI / Anthropic ready-to-wire).
- **Multi-Agent (A2A) orchestration** via a supervisor -> researcher ->
  writer handoff running on an in-repo LangGraph-shaped state machine.
- **Guardrails**: prompt-injection detection on input and PII / API-key /
  credential redaction on output.
- **Observability**: in-memory tracer with OTel-compatible
  `start_span(name) as span` ergonomics; latency and tool-call telemetry
  bubble up through the `/chat` response.
- **Offline-first**: no API keys required; `pytest -q` runs green on a
  clean clone, and `python scripts/demo.py` walks the full pipeline.
- **Container-ready**: `Dockerfile` + `docker-compose.yml` + GitHub
  Actions CI matrix on Python 3.11 and 3.12.

## Architecture

```
          +----------------------+
 client ->|  FastAPI AI Gateway  |
          | /chat  /tools  /mcp  |
          +----------+-----------+
                     |
           +---------+---------+
           |                   |
  +--------v-------+   +-------v--------+
  | Input guardrail|   | Output guardrail|
  | (prompt-inj.)  |   | (PII / secrets) |
  +--------+-------+   +-------+--------+
           |                   ^
           v                   |
     +-----+-----+        +----+-----+
     | LLM       |<-----> | Agent    |
     | provider  |        | graph    |
     | (mock/... )|        | supervisor
     +-----+-----+        | researcher
           |              | writer   |
           v              +----+-----+
     +-----+-----+             |
     | Observ.   |             v
     | tracer    |      +------+-------+
     +-----------+      | MCP server   |
                        | JSON-RPC 2.0 |
                        | tools: search_
                        | incidents,   |
                        | fetch_policy,|
                        | summarize... |
                        +--------------+
```

## Quickstart

```bash
# 1. Install dependencies (Python 3.11+).
pip install -r requirements.txt

# 2. Run the test suite.
pytest -q

# 3. Walk through the full pipeline end-to-end.
python scripts/demo.py

# 4. Serve the gateway.
uvicorn aegis.gateway.app:app --reload
curl http://localhost:8000/health
curl http://localhost:8000/tools
curl -X POST http://localhost:8000/chat \
    -H 'Content-Type: application/json' \
    -d '{"messages":[{"role":"user","content":"What firewall incidents happened?"}],"use_agents":true}'
```

## Docker

```bash
docker compose up --build
curl http://localhost:8000/health
```

## Extending to real LLMs

1. Export `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`.
2. Fill in `complete(...)` on the relevant class in
   `src/aegis/gateway/providers.py`.
3. Send `{"provider": "openai"}` in the `/chat` body.

Guardrails, the tracer, and the agent graph are provider-agnostic and
need no further changes.

## Project structure

```
aegis-mcp/
  src/aegis/
    mcp_server/      # JSON-RPC 2.0 MCP server + seeded tools
    gateway/         # FastAPI app + LLM providers
    agents/          # State-graph engine + supervisor/researcher/writer
    guardrails/      # Input and output scanners
    observability/   # In-memory tracer
  tests/             # pytest suite (fully offline)
  scripts/demo.py    # End-to-end CLI demo
  seed/              # Synthetic incidents and policies
  Dockerfile, docker-compose.yml, .github/workflows/ci.yml
```

## License

MIT. See `LICENSE` or the `license` field in `pyproject.toml`.
