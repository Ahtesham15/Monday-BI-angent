"""
Schema registry — loads config/boards.yaml and provides a clean API.
This is the single source of truth for all board schemas.
"""
from __future__ import annotations

import yaml
from pathlib import Path
from functools import lru_cache

_CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / "boards.yaml"


@lru_cache(maxsize=1)
def _load() -> dict:
    with open(_CONFIG_PATH) as f:
        return yaml.safe_load(f)


def get_boards() -> dict[str, dict]:
    """Return all board configs keyed by board name."""
    return _load().get("boards", {})


def get_board(board_name: str) -> dict:
    boards = get_boards()
    if board_name not in boards:
        raise KeyError(f"Board '{board_name}' not found in boards.yaml. Available: {list(boards.keys())}")
    return boards[board_name]


def get_columns(board_name: str) -> dict[str, dict]:
    """Return column configs for a board, keyed by canonical name."""
    return get_board(board_name).get("columns", {})


def get_columns_by_type(board_name: str, col_type: str) -> list[str]:
    """Return canonical names of all columns with the given type."""
    return [
        name for name, cfg in get_columns(board_name).items()
        if cfg.get("type") == col_type
    ]


def get_dead_columns(board_name: str) -> list[str]:
    """Return canonical names of columns explicitly marked dead: true."""
    return [
        name for name, cfg in get_columns(board_name).items()
        if cfg.get("dead", False)
    ]


def get_status_map(board_name: str, col_name: str) -> dict[str, list[str]]:
    """Return canonical_values mapping for a status column."""
    cfg = get_columns(board_name).get(col_name, {})
    return cfg.get("canonical_values", {})


def get_cross_board_keys(board_name: str) -> list[str]:
    """Return column names marked as cross_board_key: true."""
    return [
        name for name, cfg in get_columns(board_name).items()
        if cfg.get("cross_board_key", False)
    ]


def get_router_keywords() -> dict[str, list[str]]:
    """Return {board_name: [keywords]} for the query router."""
    return {
        name: cfg.get("router_keywords", [])
        for name, cfg in get_boards().items()
    }


def get_excel_title_map(board_name: str) -> dict[str, str]:
    """Return {excel_title: canonical_name} for column renaming from Excel."""
    return {
        cfg["excel_title"]: name
        for name, cfg in get_columns(board_name).items()
        if "excel_title" in cfg
    }


def get_primary_name_col(board_name: str) -> str:
    """Return the canonical name of the board's primary item-name column."""
    return get_board(board_name).get("primary_name_col", "name")


def get_monday_id_map(board_name: str) -> dict[str, str]:
    """Return {monday_column_id: canonical_name} for renaming from API data."""
    primary = get_primary_name_col(board_name)
    mapping = {"_item_name": primary}   # Monday item name → board's primary name column
    for name, cfg in get_columns(board_name).items():
        mid = cfg.get("monday_id")
        if mid and mid != "name":
            mapping[mid] = name
    return mapping


def reload():
    """Force reload of YAML (clears lru_cache)."""
    _load.cache_clear()
