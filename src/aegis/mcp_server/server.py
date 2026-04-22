"""
Minimal in-repo MCP-style JSON-RPC 2.0 server.

Implements the subset of the Model Context Protocol relevant for tool
exposure: ``initialize``, ``list_tools``, and ``call_tool``. The server
speaks a faithful JSON-RPC 2.0 envelope over any transport (our gateway
invokes it in-process, but the same ``handle`` method could be bolted to
stdio or WebSocket transport without changes).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

# JSON-RPC 2.0 standard error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

# MCP-specific error range (application-level)
TOOL_NOT_FOUND = -32001
TOOL_EXECUTION_ERROR = -32002


@dataclass
class ToolSpec:
    """Describes a registered MCP tool."""

    name: str
    description: str
    input_schema: Dict[str, Any]
    handler: Callable[..., Any] = field(repr=False)

    def as_dict(self) -> Dict[str, Any]:
        """Serialize to MCP list_tools response shape."""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }


class MCPError(Exception):
    """Raised by tool handlers to produce a JSON-RPC error envelope."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


class MCPServer:
    """In-process MCP-style server with a JSON-RPC 2.0 dispatch surface."""

    SERVER_NAME = "aegis-mcp"
    SERVER_VERSION = "0.1.0"
    PROTOCOL_VERSION = "2024-11-05"

    def __init__(self) -> None:
        self._tools: Dict[str, ToolSpec] = {}

    # -- Registration API -------------------------------------------------

    def tool(
        self,
        name: str,
        description: str,
        input_schema: Optional[Dict[str, Any]] = None,
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator: register a callable as an MCP tool."""

        if input_schema is None:
            input_schema = {"type": "object", "properties": {}, "required": []}

        def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            self._tools[name] = ToolSpec(
                name=name,
                description=description,
                input_schema=input_schema,
                handler=fn,
            )
            return fn

        return _decorator

    def register_tool(
        self,
        name: str,
        description: str,
        input_schema: Dict[str, Any],
        handler: Callable[..., Any],
    ) -> None:
        """Imperative registration (used by module-level helpers)."""
        self._tools[name] = ToolSpec(
            name=name,
            description=description,
            input_schema=input_schema,
            handler=handler,
        )

    # -- MCP methods ------------------------------------------------------

    def initialize(self) -> Dict[str, Any]:
        return {
            "protocolVersion": self.PROTOCOL_VERSION,
            "serverInfo": {
                "name": self.SERVER_NAME,
                "version": self.SERVER_VERSION,
            },
            "capabilities": {
                "tools": {"listChanged": False},
            },
        }

    def list_tools(self) -> Dict[str, Any]:
        return {"tools": [t.as_dict() for t in self._tools.values()]}

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if name not in self._tools:
            raise MCPError(TOOL_NOT_FOUND, f"Unknown tool: {name}")
        arguments = arguments or {}
        spec = self._tools[name]
        try:
            result = spec.handler(**arguments)
        except TypeError as exc:
            raise MCPError(INVALID_PARAMS, f"Bad arguments for tool {name}: {exc}") from exc
        except MCPError:
            raise
        except Exception as exc:  # noqa: BLE001 - surfacing tool errors as MCP errors
            raise MCPError(TOOL_EXECUTION_ERROR, f"Tool {name} failed: {exc}") from exc
        return {
            "content": [{"type": "json", "data": result}],
            "isError": False,
        }

    # -- JSON-RPC 2.0 envelope -------------------------------------------

    def handle(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Process a single JSON-RPC 2.0 request dictionary."""

        if not isinstance(request, dict):
            return self._error_response(None, INVALID_REQUEST, "Request must be a JSON object")

        if request.get("jsonrpc") != "2.0":
            return self._error_response(
                request.get("id"), INVALID_REQUEST, "Missing or invalid jsonrpc version"
            )

        method = request.get("method")
        if not isinstance(method, str):
            return self._error_response(
                request.get("id"), INVALID_REQUEST, "Missing method"
            )

        req_id = request.get("id")
        params = request.get("params") or {}

        try:
            if method == "initialize":
                result = self.initialize()
            elif method == "list_tools" or method == "tools/list":
                result = self.list_tools()
            elif method == "call_tool" or method == "tools/call":
                if not isinstance(params, dict):
                    raise MCPError(INVALID_PARAMS, "params must be an object")
                name = params.get("name")
                arguments = params.get("arguments") or {}
                if not isinstance(name, str):
                    raise MCPError(INVALID_PARAMS, "params.name must be a string")
                if not isinstance(arguments, dict):
                    raise MCPError(INVALID_PARAMS, "params.arguments must be an object")
                result = self.call_tool(name, arguments)
            else:
                return self._error_response(req_id, METHOD_NOT_FOUND, f"Method not found: {method}")
        except MCPError as exc:
            return self._error_response(req_id, exc.code, exc.message, exc.data)
        except Exception as exc:  # noqa: BLE001
            return self._error_response(req_id, INTERNAL_ERROR, str(exc))

        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    # -- Helpers ----------------------------------------------------------

    @staticmethod
    def _error_response(
        req_id: Any, code: int, message: str, data: Any = None
    ) -> Dict[str, Any]:
        err: Dict[str, Any] = {"code": code, "message": message}
        if data is not None:
            err["data"] = data
        return {"jsonrpc": "2.0", "id": req_id, "error": err}

    # -- Introspection ----------------------------------------------------

    @property
    def tool_names(self) -> List[str]:
        return list(self._tools.keys())

    def has_tool(self, name: str) -> bool:
        return name in self._tools
