"""Tests for the in-repo MCP-style JSON-RPC 2.0 server."""

from __future__ import annotations

import pytest

from aegis.mcp_server.server import (
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    MCPError,
    MCPServer,
    TOOL_NOT_FOUND,
)
from aegis.mcp_server.tools import build_default_server


def test_list_tools_returns_three_tools() -> None:
    server = build_default_server()
    result = server.list_tools()
    names = {t["name"] for t in result["tools"]}
    assert names == {"search_incidents", "fetch_policy", "summarize_report"}
    for tool in result["tools"]:
        assert "description" in tool
        assert tool["inputSchema"]["type"] == "object"


def test_initialize_returns_capabilities() -> None:
    server = build_default_server()
    init = server.initialize()
    assert init["protocolVersion"]
    assert init["serverInfo"]["name"] == "aegis-mcp"
    assert "tools" in init["capabilities"]


def test_call_tool_search_incidents_shape() -> None:
    server = build_default_server()
    envelope = server.call_tool("search_incidents", {"query": "firewall", "limit": 3})
    assert envelope["isError"] is False
    payload = envelope["content"][0]["data"]
    assert payload["query"] == "firewall"
    assert 0 < payload["count"] <= 3
    assert len(payload["results"]) == payload["count"]
    for inc in payload["results"]:
        assert {"id", "title", "severity", "description", "system", "date"} <= inc.keys()


def test_call_tool_fetch_policy_returns_body() -> None:
    server = build_default_server()
    envelope = server.call_tool("fetch_policy", {"policy_id": "POL-002"})
    payload = envelope["content"][0]["data"]
    assert payload["policy"]["id"] == "POL-002"
    assert "NIST" in payload["policy"]["body"]


def test_call_tool_fetch_policy_unknown_raises() -> None:
    server = build_default_server()
    with pytest.raises(MCPError):
        server.call_tool("fetch_policy", {"policy_id": "POL-999"})


def test_call_tool_summarize_report_truncates() -> None:
    server = build_default_server()
    text = " ".join(f"w{i}" for i in range(60))
    envelope = server.call_tool("summarize_report", {"text": text, "max_words": 10})
    payload = envelope["content"][0]["data"]
    assert payload["output_word_count"] == 10
    assert payload["summary"].endswith("...")


def test_call_tool_unknown_raises() -> None:
    server = build_default_server()
    with pytest.raises(MCPError) as exc:
        server.call_tool("nonexistent_tool", {})
    assert exc.value.code == TOOL_NOT_FOUND


def test_handle_jsonrpc_list_tools() -> None:
    server = build_default_server()
    resp = server.handle({"jsonrpc": "2.0", "id": 1, "method": "list_tools"})
    assert resp["jsonrpc"] == "2.0"
    assert resp["id"] == 1
    assert len(resp["result"]["tools"]) == 3


def test_handle_jsonrpc_call_tool() -> None:
    server = build_default_server()
    resp = server.handle(
        {
            "jsonrpc": "2.0",
            "id": "req-1",
            "method": "call_tool",
            "params": {"name": "search_incidents", "arguments": {"query": "firewall"}},
        }
    )
    assert resp["id"] == "req-1"
    assert "result" in resp
    assert resp["result"]["isError"] is False


def test_handle_invalid_jsonrpc_version() -> None:
    server = build_default_server()
    resp = server.handle({"jsonrpc": "1.0", "id": 2, "method": "list_tools"})
    assert "error" in resp
    assert resp["error"]["code"] == INVALID_REQUEST


def test_handle_invalid_request_not_a_dict() -> None:
    server = build_default_server()
    resp = server.handle("not a dict")  # type: ignore[arg-type]
    assert resp["error"]["code"] == INVALID_REQUEST


def test_handle_unknown_method() -> None:
    server = build_default_server()
    resp = server.handle({"jsonrpc": "2.0", "id": 3, "method": "bogus"})
    assert resp["error"]["code"] == METHOD_NOT_FOUND


def test_handle_call_tool_unknown_name() -> None:
    server = build_default_server()
    resp = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "call_tool",
            "params": {"name": "doesnt_exist", "arguments": {}},
        }
    )
    assert resp["error"]["code"] == TOOL_NOT_FOUND


def test_tool_decorator_registration() -> None:
    server = MCPServer()

    @server.tool("echo", "Echo back", {"type": "object", "properties": {"x": {"type": "string"}}})
    def echo(x: str) -> dict:
        return {"x": x}

    assert server.has_tool("echo")
    envelope = server.call_tool("echo", {"x": "hello"})
    assert envelope["content"][0]["data"] == {"x": "hello"}
