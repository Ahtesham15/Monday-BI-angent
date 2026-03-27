"""
Analyst node — calls GPT-4o with clean data from the cache.
"""
from __future__ import annotations

from langchain_core.messages import AIMessage
from agent.state import AgentState
from agent.data_cache import get_clean_data
from agent.nodes.analyst import run_analyst


def analyst_node(state: AgentState) -> dict:
    query = state["user_query"]
    retry = state.get("retry_count", 0)

    if retry > 0:
        query = (
            f"{query}\n\n"
            f"[Previous attempt had low confidence. "
            f"Try a different approach or clearly state what cannot be answered. "
            f"Retry {retry}/{state.get('max_retries', 2)}]"
        )

    clean_data = get_clean_data(state["thread_id"])

    result = run_analyst(
        user_query=query,
        clean_dfs=clean_data,
        quality_summaries=state["quality_summaries"],
        boards_needed=state["boards_needed"],
    )

    return {
        "analysis": {
            "answer": result.answer,
            "key_metrics": result.key_metrics,
            "methodology": result.methodology,
            "excluded_rows": result.excluded_rows,
            "follow_ups": result.follow_ups,
        },
        "messages": [AIMessage(content=result.answer)],
    }
