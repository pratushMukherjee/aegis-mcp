"""
Default MCP tools backed by JSON seed data.

Tools:
  - search_incidents(query, limit)
  - fetch_policy(policy_id)
  - summarize_report(text, max_words)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aegis.mcp_server.server import MCPError, MCPServer, TOOL_EXECUTION_ERROR


# Seed directory. Resolves to <repo>/seed regardless of cwd.
_REPO_ROOT = Path(__file__).resolve().parents[3]
SEED_DIR = _REPO_ROOT / "seed"


def _load_json(path: Path) -> Any:
    if not path.exists():
        raise MCPError(TOOL_EXECUTION_ERROR, f"Seed file missing: {path}")
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_incidents(seed_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    base = seed_dir or SEED_DIR
    return _load_json(base / "incidents.json")


def load_policies(seed_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    base = seed_dir or SEED_DIR
    return _load_json(base / "policies.json")


# -- Tool implementations --------------------------------------------------


def search_incidents(query: str, limit: int = 5, seed_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Substring search over incident titles/descriptions/system."""
    if not isinstance(query, str):
        raise MCPError(TOOL_EXECUTION_ERROR, "query must be a string")
    if not isinstance(limit, int) or limit < 1:
        limit = 5

    incidents = load_incidents(seed_dir)
    q = query.lower().strip()
    matches: List[Dict[str, Any]] = []
    for inc in incidents:
        hay = " ".join(
            [
                str(inc.get("title", "")),
                str(inc.get("description", "")),
                str(inc.get("system", "")),
                str(inc.get("id", "")),
            ]
        ).lower()
        if q == "" or q in hay:
            matches.append(inc)

    # Deterministic order: by date desc, then id
    matches.sort(key=lambda x: (str(x.get("date", "")), str(x.get("id", ""))), reverse=True)
    return {"query": query, "count": min(len(matches), limit), "results": matches[:limit]}


def fetch_policy(policy_id: str, seed_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Return a single policy document or an error."""
    if not isinstance(policy_id, str):
        raise MCPError(TOOL_EXECUTION_ERROR, "policy_id must be a string")
    policies = load_policies(seed_dir)
    for pol in policies:
        if pol.get("id") == policy_id:
            return {"policy": pol}
    raise MCPError(TOOL_EXECUTION_ERROR, f"Policy not found: {policy_id}")


def summarize_report(text: str, max_words: int = 40) -> Dict[str, Any]:
    """Deterministic first-N-words summary."""
    if not isinstance(text, str):
        raise MCPError(TOOL_EXECUTION_ERROR, "text must be a string")
    if not isinstance(max_words, int) or max_words < 1:
        max_words = 40
    words = text.split()
    truncated = words[:max_words]
    summary = " ".join(truncated)
    if len(words) > max_words:
        summary = summary + "..."
    return {
        "summary": summary,
        "input_word_count": len(words),
        "output_word_count": len(truncated),
    }


# -- Registration helpers --------------------------------------------------


SEARCH_INCIDENTS_SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "Substring to match"},
        "limit": {
            "type": "integer",
            "description": "Max results (default 5)",
            "minimum": 1,
        },
    },
    "required": ["query"],
}

FETCH_POLICY_SCHEMA = {
    "type": "object",
    "properties": {
        "policy_id": {"type": "string", "description": "Policy identifier e.g. POL-001"},
    },
    "required": ["policy_id"],
}

SUMMARIZE_REPORT_SCHEMA = {
    "type": "object",
    "properties": {
        "text": {"type": "string", "description": "Text to summarize"},
        "max_words": {"type": "integer", "description": "Max words in output"},
    },
    "required": ["text"],
}


def register_default_tools(server: MCPServer, seed_dir: Optional[Path] = None) -> None:
    """Attach the three default tools to the given server."""

    def _search(query: str, limit: int = 5) -> Dict[str, Any]:
        return search_incidents(query, limit=limit, seed_dir=seed_dir)

    def _fetch(policy_id: str) -> Dict[str, Any]:
        return fetch_policy(policy_id, seed_dir=seed_dir)

    def _summarize(text: str, max_words: int = 40) -> Dict[str, Any]:
        return summarize_report(text, max_words=max_words)

    server.register_tool(
        "search_incidents",
        "Search the incident corpus by substring.",
        SEARCH_INCIDENTS_SCHEMA,
        _search,
    )
    server.register_tool(
        "fetch_policy",
        "Fetch a policy document by its identifier.",
        FETCH_POLICY_SCHEMA,
        _fetch,
    )
    server.register_tool(
        "summarize_report",
        "Produce a deterministic first-N-words summary of input text.",
        SUMMARIZE_REPORT_SCHEMA,
        _summarize,
    )


def build_default_server(seed_dir: Optional[Path] = None) -> MCPServer:
    """Create an MCPServer with default tools registered."""
    server = MCPServer()
    register_default_tools(server, seed_dir=seed_dir)
    return server
