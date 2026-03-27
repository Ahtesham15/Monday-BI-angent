"""
In-process data cache — holds DataFrames and DataQualityReports outside of
LangGraph state (which must be serializable for checkpointing).

Keyed by thread_id so different sessions don't share data.
"""
from __future__ import annotations

_cache: dict[str, dict] = {}  # thread_id → {clean_data, quality_reports}


def store(thread_id: str, clean_data: dict, quality_reports: dict) -> None:
    _cache[thread_id] = {
        "clean_data": clean_data,
        "quality_reports": quality_reports,
    }


def get_clean_data(thread_id: str) -> dict:
    return _cache.get(thread_id, {}).get("clean_data", {})


def get_quality_reports(thread_id: str) -> dict:
    return _cache.get(thread_id, {}).get("quality_reports", {})


def is_loaded(thread_id: str) -> bool:
    return thread_id in _cache


def clear(thread_id: str) -> None:
    _cache.pop(thread_id, None)
