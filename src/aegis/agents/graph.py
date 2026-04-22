"""
Minimal state-graph engine.

Nodes are plain callables ``fn(state: dict) -> dict`` that return the
updated state. The special key ``next`` in the returned state chooses the
following node. The sentinel ``"END"`` terminates the run.

This is a tiny, dependency-free re-implementation of the LangGraph shape
used by the rest of the codebase. Swapping it for the real library later
is a one-import change.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

END = "END"

NodeFn = Callable[[Dict[str, Any]], Dict[str, Any]]


class StateGraph:
    """Deterministic directed state graph."""

    def __init__(self, max_steps: int = 32) -> None:
        self._nodes: Dict[str, NodeFn] = {}
        self._edges: Dict[str, List[str]] = {}
        self._entry: Optional[str] = None
        self.max_steps = max_steps

    # -- Construction -----------------------------------------------------

    def add_node(self, name: str, fn: NodeFn) -> None:
        if name == END:
            raise ValueError(f"'{END}' is a reserved node name")
        self._nodes[name] = fn
        self._edges.setdefault(name, [])

    def add_edge(self, from_node: str, to_node: str) -> None:
        if from_node not in self._nodes:
            raise ValueError(f"Unknown source node: {from_node}")
        if to_node != END and to_node not in self._nodes:
            raise ValueError(f"Unknown target node: {to_node}")
        self._edges.setdefault(from_node, []).append(to_node)

    def set_entry(self, name: str) -> None:
        if name not in self._nodes:
            raise ValueError(f"Unknown entry node: {name}")
        self._entry = name

    # -- Execution --------------------------------------------------------

    def run(self, initial_state: Dict[str, Any]) -> Dict[str, Any]:
        if self._entry is None:
            raise RuntimeError("Entry node not set")

        state = dict(initial_state)
        trace: List[str] = list(state.get("trace", []))
        state["trace"] = trace

        current = self._entry
        steps = 0
        while current != END:
            if steps >= self.max_steps:
                state["error"] = f"max_steps ({self.max_steps}) exceeded"
                break
            if current not in self._nodes:
                state["error"] = f"unknown node {current}"
                break

            trace.append(current)
            state = self._nodes[current](state)
            if not isinstance(state, dict):
                raise TypeError(f"Node '{current}' must return a dict; got {type(state)}")
            state.setdefault("trace", trace)

            next_node = state.get("next")
            if next_node is None:
                # Default: fall through to the first edge; END if none.
                outgoing = self._edges.get(current, [])
                next_node = outgoing[0] if outgoing else END
            current = next_node
            steps += 1

        state["steps"] = steps
        return state

    # -- Introspection ----------------------------------------------------

    @property
    def nodes(self) -> List[str]:
        return list(self._nodes)
