"""
Fetcher node — loads and cleans board data, stores in data_cache.
Skips if data already loaded for this thread.
"""
from __future__ import annotations

from agent.state import AgentState
from agent.data_cache import store, is_loaded
from agent.tools.data_loader import load_all
from agent.nodes.data_cleaner import clean_all


def fetcher_node(state: AgentState) -> dict:
    thread_id = state["thread_id"]

    if is_loaded(thread_id) and state.get("data_loaded"):
        return {}

    raw = load_all()
    clean, reports = clean_all(raw)

    store(thread_id, clean, reports)

    return {
        "quality_summaries": {b: r.summary() for b, r in reports.items()},
        "data_loaded": True,
    }
