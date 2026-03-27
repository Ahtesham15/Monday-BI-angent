"""
Pipeline — thin wrapper around the LangGraph app.
One thread_id per session; state and data persist across questions.
"""
from __future__ import annotations

import uuid
from agent.graph import app
from agent.data_cache import clear as clear_cache

_thread_id: str = str(uuid.uuid4())


def run(user_query: str, thread_id: str | None = None) -> str:
    from agent.data_cache import is_loaded
    tid = thread_id or _thread_id
    config = {"configurable": {"thread_id": tid}}

    already_loaded = is_loaded(tid)

    # First call: full init. Subsequent calls: only reset per-question fields.
    if already_loaded:
        state = {
            "user_query": user_query,
            "messages": [],
            "boards_needed": [],
            "is_cross_board": False,
            "analysis": None,
            "response": None,
            "confidence": None,
            "retry_count": 0,
            # data_loaded / quality_summaries / thread_id kept from checkpoint
        }
    else:
        state = {
            "user_query": user_query,
            "messages": [],
            "thread_id": tid,
            "boards_needed": [],
            "is_cross_board": False,
            "quality_summaries": {},
            "data_loaded": False,
            "analysis": None,
            "response": None,
            "confidence": None,
            "retry_count": 0,
            "max_retries": 2,
        }

    result = app.invoke(state, config=config)
    return result.get("response", "No response generated.")


def new_session() -> str:
    global _thread_id
    clear_cache(_thread_id)
    _thread_id = str(uuid.uuid4())
    return _thread_id
