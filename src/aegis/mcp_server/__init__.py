"""In-repo MCP-style JSON-RPC 2.0 server."""

from aegis.mcp_server.server import MCPServer
from aegis.mcp_server.tools import register_default_tools, build_default_server

__all__ = ["MCPServer", "register_default_tools", "build_default_server"]
