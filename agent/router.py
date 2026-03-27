"""
Query router — decides which board(s) to query based on the user's question.
Keywords come from config/boards.yaml router_keywords, not hardcoded here.
"""
from __future__ import annotations

from agent.tools.schema_registry import get_router_keywords, get_boards


def route(query: str) -> list[str]:
    """
    Returns a list of board names relevant to the query.
    Falls back to the first board in boards.yaml if nothing matches.
    """
    q = query.lower()
    keyword_map = get_router_keywords()
    matched = [
        board for board, keywords in keyword_map.items()
        if any(kw in q for kw in keywords)
    ]

    if matched:
        # Deduplicate while preserving order
        seen = set()
        return [b for b in matched if not (b in seen or seen.add(b))]

    # Default: first board defined in config
    all_boards = list(get_boards().keys())
    return [all_boards[0]] if all_boards else []
