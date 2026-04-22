"""Tests for the state-graph engine and multi-agent roles."""

from __future__ import annotations

from aegis.agents.graph import END, StateGraph
from aegis.agents.roles import build_graph
from aegis.gateway.providers import MockProvider
from aegis.mcp_server.tools import build_default_server


def test_state_graph_basic_linear_flow() -> None:
    graph = StateGraph()

    def a(state):
        state["a"] = True
        state["next"] = "b"
        return state

    def b(state):
        state["b"] = True
        state["next"] = END
        return state

    graph.add_node("a", a)
    graph.add_node("b", b)
    graph.add_edge("a", "b")
    graph.add_edge("b", END)
    graph.set_entry("a")

    final = graph.run({})
    assert final["a"] and final["b"]
    assert final["trace"] == ["a", "b"]


def test_state_graph_max_steps_guard() -> None:
    graph = StateGraph(max_steps=3)

    def loop(state):
        state["next"] = "loop"
        return state

    graph.add_node("loop", loop)
    graph.add_edge("loop", "loop")
    graph.set_entry("loop")

    final = graph.run({})
    assert "error" in final


def test_multi_agent_run_produces_answer() -> None:
    mcp = build_default_server()
    provider = MockProvider()
    graph = build_graph(mcp, provider)

    final = graph.run(
        {
            "messages": [
                {
                    "role": "user",
                    "content": "What incidents involved the perimeter firewall this month?",
                }
            ],
            "question": "What incidents involved the perimeter firewall this month?",
        }
    )

    assert final["answer"], "writer node must produce an answer"
    # Trace should include supervisor and writer; researcher for this question.
    assert "supervisor" in final["trace"]
    assert "researcher" in final["trace"]
    assert "writer" in final["trace"]

    # Tool calls captured
    assert final["tool_calls"]
    assert final["tool_calls"][0]["tool"] == "search_incidents"
    # Research results stored
    assert final["research"]


def test_supervisor_skips_research_for_chit_chat() -> None:
    mcp = build_default_server()
    provider = MockProvider()
    graph = build_graph(mcp, provider)

    final = graph.run(
        {
            "messages": [{"role": "user", "content": "Hello there, how are you today?"}],
            "question": "Hello there, how are you today?",
        }
    )

    assert final["answer"]
    assert "researcher" not in final["trace"]
    assert "writer" in final["trace"]
