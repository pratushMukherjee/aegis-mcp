"""
End-to-end demo for AegisMCP.

Runs the full pipeline in one process:
    1. Build an MCPServer with the default tools.
    2. Build the supervisor -> researcher -> writer agent graph.
    3. Send a sample analyst question through the gateway.
    4. Print guardrail verdicts, agent trace, tool calls, answer, latency.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

# Make src/ importable when run directly.
_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aegis.agents.roles import build_graph  # noqa: E402
from aegis.gateway.providers import MockProvider  # noqa: E402
from aegis.guardrails.input_scanner import InputScanner  # noqa: E402
from aegis.guardrails.output_scanner import OutputScanner  # noqa: E402
from aegis.mcp_server.tools import build_default_server  # noqa: E402
from aegis.observability.tracer import tracer  # noqa: E402


BANNER = r"""
     _                _      __  __  ____ ____
    / \   ___  __ _ (_)___ |  \/  |/ ___|  _ \
   / _ \ / _ \/ _` || / __|| |\/| | |   | |_) |
  / ___ \  __/ (_| || \__ \| |  | | |___|  __/
 /_/   \_\___|\__, |/_|___/|_|  |_|\____|_|
              |___/
 Multi-Agent AI Gateway over Model Context Protocol
"""


def _section(title: str) -> None:
    print()
    print("=" * 70)
    print(f"  {title}")
    print("=" * 70)


def main() -> int:
    print(BANNER)
    tracer.reset()

    question = "What incidents involved the perimeter firewall this month?"
    print(f"User question: {question}")

    mcp = build_default_server()
    provider = MockProvider()
    input_scanner = InputScanner()
    output_scanner = OutputScanner()

    # --- 1. MCP tool introspection ---------------------------------------
    _section("1. MCP tool catalog")
    tools = mcp.list_tools()["tools"]
    for t in tools:
        print(f"  - {t['name']}: {t['description']}")

    # --- 2. Input guardrail ----------------------------------------------
    _section("2. Input guardrail")
    scan_in = input_scanner.scan(question)
    print(f"  passed  = {scan_in['passed']}")
    print(f"  reasons = {scan_in['reasons']}")

    # --- 3. Agent graph run ----------------------------------------------
    _section("3. Agent graph run")
    graph = build_graph(mcp, provider)

    start = time.perf_counter()
    with tracer.start_span("demo.run") as root:
        root.set_attribute("question", question)
        final = graph.run({"messages": [{"role": "user", "content": question}], "question": question})
    latency_ms = (time.perf_counter() - start) * 1000.0

    print(f"  agent trace   = {final['trace']}")
    print(f"  steps         = {final.get('steps')}")
    print("  tool calls    =")
    for call in final.get("tool_calls", []):
        print(f"    * {call['tool']}({call['arguments']}) -> {call['result_count']} results")

    # --- 4. Output guardrail ---------------------------------------------
    _section("4. Output guardrail")
    scan_out = output_scanner.scan(final.get("answer", ""))
    print(f"  passed      = {scan_out['passed']}")
    print(f"  redactions  = {scan_out['redactions']}")

    # --- 5. Final answer -------------------------------------------------
    _section("5. Final answer")
    print(scan_out["redacted_text"])

    # --- 6. Telemetry summary --------------------------------------------
    _section("6. Telemetry (tracer spans)")
    for s in tracer.spans:
        indent = "    " if s.parent_id else "  "
        print(f"{indent}- {s.name}  {s.duration_ms:.3f} ms  attrs={json.dumps(s.attributes, default=str)}")

    print()
    print(f"Total demo latency: {latency_ms:.2f} ms")
    print("Demo completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
