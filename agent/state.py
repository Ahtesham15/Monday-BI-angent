"""
AgentState — serializable state passed between LangGraph nodes.
DataFrames and DataQualityReports live in agent.data_cache (not here).
"""
from __future__ import annotations

from typing import TypedDict, Optional, Annotated
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    # ── Conversation ──────────────────────────────────────────────
    messages: Annotated[list[BaseMessage], add_messages]
    user_query: str

    # ── Routing ───────────────────────────────────────────────────
    boards_needed: list[str]
    is_cross_board: bool

    # ── Data (serialisable references only) ───────────────────────
    thread_id: str             # key into data_cache for DataFrames + reports
    quality_summaries: dict    # {board_name: str} — used by analyst prompt
    data_loaded: bool          # flag so fetcher skips on subsequent turns

    # ── Analysis ──────────────────────────────────────────────────
    analysis: Optional[dict]   # serialisable dict from AnalysisResult

    # ── Output ────────────────────────────────────────────────────
    response: Optional[str]
    confidence: Optional[str]  # "high" | "medium" | "low" | "insufficient"

    # ── Control flow ──────────────────────────────────────────────
    retry_count: int
    max_retries: int
