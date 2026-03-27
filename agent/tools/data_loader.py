"""
Data loader — loads board data from Excel files or Monday.com API.
Controlled by DATA_SOURCE env var: "excel" (default) or "api".
Returns raw DataFrames with original column names (not yet canonicalized).
"""
from __future__ import annotations

import os
import pandas as pd
from pathlib import Path

from agent.tools.schema_registry import get_board, get_boards

_PROJECT_ROOT = Path(__file__).parent.parent.parent


# ---------------------------------------------------------------------------
# Excel loader
# ---------------------------------------------------------------------------

def _excel_path(board_name: str) -> Path:
    cfg = get_board(board_name)
    raw = cfg.get("excel_path", "")
    p = Path(raw)
    return p if p.is_absolute() else (_PROJECT_ROOT / p).resolve()


def load_board_excel(board_name: str) -> pd.DataFrame:
    cfg = get_board(board_name)
    path = _excel_path(board_name)
    header_row = cfg.get("excel_header_row", 0)
    df = pd.read_excel(path, header=header_row, dtype=str)
    return df.reset_index(drop=True)


# ---------------------------------------------------------------------------
# API loader
# ---------------------------------------------------------------------------

def load_board_api(board_name: str) -> pd.DataFrame:
    from agent.tools.monday_client import fetch_board_items, items_to_rows
    cfg = get_board(board_name)
    board_id = cfg.get("monday_board_id", "")
    if not board_id or board_id == "REPLACE_WITH_REAL_ID":
        raise ValueError(
            f"monday_board_id for '{board_name}' is not set in config/boards.yaml. "
            "Run: python scripts/introspect_board.py"
        )
    items = fetch_board_items(board_id)
    rows = items_to_rows(items)
    return pd.DataFrame(rows).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def load_board(board_name: str) -> pd.DataFrame:
    source = os.getenv("DATA_SOURCE", "excel").lower()
    if source == "api":
        return load_board_api(board_name)
    return load_board_excel(board_name)


def load_all() -> dict[str, pd.DataFrame]:
    """Load all boards defined in boards.yaml."""
    return {name: load_board(name) for name in get_boards()}


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    boards = load_all()
    for name, df in boards.items():
        print(f"\n{name}: {df.shape[0]} rows × {df.shape[1]} cols")
        print("Columns:", list(df.columns)[:8], "...")
