"""
LangGraph StateGraph definition.

Flow:
  router → fetcher → analyst → formatter
                                   │
                    (low confidence + retries left?)
                                   │
                              back to analyst
"""
from __future__ import annotations

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from agent.state import AgentState
from agent.nodes.router_node import router_node
from agent.nodes.fetcher_node import fetcher_node
from agent.nodes.analyst_node import analyst_node
from agent.nodes.formatter_node import formatter_node


# ---------------------------------------------------------------------------
# Conditional edge: retry analyst if confidence is too low
# ---------------------------------------------------------------------------

def _should_retry(state: AgentState) -> str:
    confidence = state.get("confidence", "medium")
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 2)

    if confidence in ("low", "insufficient") and retry_count < max_retries:
        return "retry"
    return "done"


def _increment_retry(state: AgentState) -> dict:
    """Thin node that bumps the retry counter before looping back to analyst."""
    return {"retry_count": state.get("retry_count", 0) + 1}


# ---------------------------------------------------------------------------
# Build the graph
# ---------------------------------------------------------------------------

def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("router",    router_node)
    graph.add_node("fetcher",   fetcher_node)
    graph.add_node("analyst",   analyst_node)
    graph.add_node("formatter", formatter_node)
    graph.add_node("increment_retry", _increment_retry)

    graph.set_entry_point("router")

    graph.add_edge("router",    "fetcher")
    graph.add_edge("fetcher",   "analyst")
    graph.add_edge("analyst",   "formatter")

    graph.add_conditional_edges(
        "formatter",
        _should_retry,
        {
            "retry": "increment_retry",
            "done":  END,
        },
    )
    graph.add_edge("increment_retry", "analyst")

    return graph


# ---------------------------------------------------------------------------
# Compiled app — module-level singleton so it's shared across calls
# ---------------------------------------------------------------------------

_memory = MemorySaver()
app = build_graph().compile(checkpointer=_memory)
