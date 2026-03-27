"""
Formatter node — scores confidence, generates caveats, builds final response.
"""
from __future__ import annotations

from agent.state import AgentState
from agent.data_cache import get_quality_reports
from agent.nodes.analyst import AnalysisResult
from agent.nodes.formatter import format_response, score_confidence


def formatter_node(state: AgentState) -> dict:
    a = state["analysis"]
    result = AnalysisResult(
        answer=a["answer"],
        key_metrics=a["key_metrics"],
        methodology=a["methodology"],
        excluded_rows=a["excluded_rows"],
        follow_ups=a["follow_ups"],
    )

    reports = get_quality_reports(state["thread_id"])
    boards_used = state["boards_needed"]
    is_cross = state["is_cross_board"]

    confidence = score_confidence(reports, boards_used, is_cross)
    response = format_response(result, reports, boards_used, is_cross)

    return {
        "response": response,
        "confidence": confidence,
    }
