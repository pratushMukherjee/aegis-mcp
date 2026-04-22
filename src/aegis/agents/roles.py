"""
Supervisor -> Researcher -> Writer multi-agent handoff.

Each node reads/writes a plain-dict state:

    state = {
        "question": str,
        "messages": list[{"role","content"}],
        "mcp": MCPServer,
        "provider": LLMProvider,
        "research": list[dict],
        "tool_calls": list[dict],
        "answer": str,
        "next": str,         # set by each node
        "trace": list[str],  # maintained by the engine
    }
"""

from __future__ import annotations

from typing import Any, Dict

from aegis.agents.graph import END, StateGraph
from aegis.gateway.providers import LLMProvider
from aegis.mcp_server.server import MCPServer
from aegis.observability.tracer import tracer


# Words that suggest the user is asking about concrete incidents / data.
_RESEARCH_HINTS = (
    "incident",
    "incidents",
    "firewall",
    "breach",
    "alert",
    "ransomware",
    "phishing",
    "policy",
    "log",
    "logs",
    "dns",
    "perimeter",
    "anomal",
    "what",
    "which",
    "show",
    "list",
    "find",
    "search",
)


def _last_user_question(state: Dict[str, Any]) -> str:
    if state.get("question"):
        return str(state["question"])
    for msg in reversed(state.get("messages", [])):
        if msg.get("role") == "user":
            return str(msg.get("content", ""))
    return ""


def supervisor_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """Route to the researcher if evidence is needed, otherwise writer."""
    with tracer.start_span("agent.supervisor") as span:
        question = _last_user_question(state)
        state["question"] = question
        researched = bool(state.get("researched"))

        lower = question.lower()
        needs_research = any(hint in lower for hint in _RESEARCH_HINTS)
        # Once the researcher has run at least once, hand off to writer
        # regardless of whether the corpus returned hits -- otherwise the
        # writer can still draft a best-effort answer.
        if researched or not needs_research:
            state["next"] = "writer"
            span.set_attribute("decision", "writer")
        else:
            state["next"] = "researcher"
            span.set_attribute("decision", "researcher")
        span.set_attribute("question_len", len(question))
    return state


_STOPWORDS = frozenset(
    {
        "a", "an", "the", "and", "or", "but", "is", "are", "was", "were",
        "be", "been", "being", "am", "to", "of", "in", "on", "for", "with",
        "by", "at", "from", "as", "that", "this", "these", "those", "it",
        "its", "what", "which", "who", "whom", "whose", "when", "where",
        "why", "how", "about", "into", "over", "under", "please", "can",
        "could", "would", "should", "do", "does", "did", "have", "has",
        "had", "any", "some", "all", "no", "not", "me", "my", "you", "your",
        "we", "our", "they", "them", "their", "there", "here", "month",
        "day", "week", "year", "today", "yesterday", "tomorrow", "involved",
        "involving", "show", "find", "list", "search", "tell",
    }
)


def _extract_keywords(question: str, limit: int = 4) -> List[str]:
    """Pull meaningful tokens out of a free-form question.

    The MCP ``search_incidents`` tool matches by substring, so handing it
    the full sentence typically returns zero hits. We strip stopwords and
    keep the first few content tokens to drive a useful search.
    """
    import re as _re

    tokens = _re.findall(r"[A-Za-z][A-Za-z0-9\-]*", question.lower())
    kept: List[str] = []
    for tok in tokens:
        if len(tok) <= 2 or tok in _STOPWORDS:
            continue
        if tok in kept:
            continue
        kept.append(tok)
        if len(kept) >= limit:
            break
    return kept


def researcher_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """Call the MCP search_incidents tool and store results."""
    with tracer.start_span("agent.researcher") as span:
        mcp: MCPServer = state["mcp"]
        question = _last_user_question(state)

        tool_calls = state.setdefault("tool_calls", [])
        research = state.setdefault("research", [])

        # Try a keyword-based search first; fall back to the first keyword
        # alone, then to the raw question. This mirrors how a human analyst
        # relaxes a query when the first pass returns nothing.
        keywords = _extract_keywords(question)
        queries: List[str] = []
        if keywords:
            # Try the whole phrase first, then pairwise combinations,
            # then single keywords in order. This mirrors how an analyst
            # relaxes a query when the first pass returns nothing.
            queries.append(" ".join(keywords))
            for i in range(len(keywords) - 1):
                queries.append(f"{keywords[i]} {keywords[i + 1]}")
            queries.extend(keywords)
        queries.append(question)

        total_hits = 0
        for q in queries:
            envelope = mcp.call_tool("search_incidents", {"query": q, "limit": 5})
            payload = envelope["content"][0]["data"]
            tool_calls.append(
                {
                    "tool": "search_incidents",
                    "arguments": {"query": q, "limit": 5},
                    "result_count": payload.get("count", 0),
                }
            )
            hits = payload.get("results", [])
            if hits:
                # Deduplicate by id.
                seen_ids = {item.get("id") for item in research}
                for item in hits:
                    if item.get("id") not in seen_ids:
                        research.append(item)
                        seen_ids.add(item.get("id"))
                total_hits += len(hits)
                break

        span.set_attribute("results", total_hits)
        span.set_attribute("keywords", ",".join(keywords))
        state["researched"] = True

        # Hand back to supervisor so it can decide to write.
        state["next"] = "supervisor"
    return state


def writer_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """Ask the provider to draft a final answer using research context."""
    with tracer.start_span("agent.writer") as span:
        provider: LLMProvider = state["provider"]
        question = _last_user_question(state)
        research = state.get("research", [])

        context_lines = []
        for item in research:
            context_lines.append(
                f"- {item.get('id')} [{item.get('severity')}] {item.get('title')} "
                f"({item.get('system')}, {item.get('date')})"
            )
        context = "\n".join(context_lines) if context_lines else "(no supporting incidents found)"

        user_content = (
            f"Question: {question}\n\n"
            f"Supporting incidents:\n{context}\n\n"
            f"Draft a concise analyst-style answer."
        )
        messages = [
            {"role": "system", "content": "You are an AegisMCP incident-response analyst."},
            {"role": "user", "content": user_content},
        ]
        completion = provider.complete(messages)
        state["answer"] = completion["content"]
        state["provider_name"] = completion.get("provider")
        state["tokens_used"] = completion.get("tokens_used", 0)
        state["next"] = END
        span.set_attribute("tokens_used", state["tokens_used"])
    return state


def build_graph(mcp: MCPServer, provider: LLMProvider) -> StateGraph:
    """Wire up the supervisor -> researcher/writer graph."""
    graph = StateGraph(max_steps=8)

    # Wrap nodes so they always see mcp/provider in state without the caller
    # having to pre-populate them.
    def _supervisor(state: Dict[str, Any]) -> Dict[str, Any]:
        state.setdefault("mcp", mcp)
        state.setdefault("provider", provider)
        return supervisor_node(state)

    def _researcher(state: Dict[str, Any]) -> Dict[str, Any]:
        state.setdefault("mcp", mcp)
        return researcher_node(state)

    def _writer(state: Dict[str, Any]) -> Dict[str, Any]:
        state.setdefault("provider", provider)
        return writer_node(state)

    graph.add_node("supervisor", _supervisor)
    graph.add_node("researcher", _researcher)
    graph.add_node("writer", _writer)

    graph.add_edge("supervisor", "researcher")
    graph.add_edge("supervisor", "writer")
    graph.add_edge("researcher", "supervisor")
    graph.add_edge("writer", END)

    graph.set_entry("supervisor")
    return graph
