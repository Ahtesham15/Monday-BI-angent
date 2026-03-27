"""
Router node — classifies the query and picks which board(s) to use.
"""
from __future__ import annotations

from langchain_core.messages import HumanMessage
from agent.state import AgentState
from agent.router import route


def router_node(state: AgentState) -> dict:
    query = state["user_query"]
    boards = route(query)
    return {
        "boards_needed": boards,
        "is_cross_board": len(boards) > 1,
        "messages": [HumanMessage(content=query)],
        "retry_count": 0,
    }
