"""
Monday.com GraphQL API client.
Handles pagination, rate limits, and error retries.
"""
from __future__ import annotations

import os
import time
import httpx
from typing import Optional

MONDAY_API_URL = "https://api.monday.com/v2"
MAX_RETRIES = 5


def _headers() -> dict:
    return {
        "Authorization": os.environ["MONDAY_API_KEY"],
        "Content-Type": "application/json",
        "API-Version": "2024-01",
    }


def _post(query: str, variables: Optional[dict] = None, retry: int = 0) -> dict:
    payload = {"query": query}
    if variables:
        payload["variables"] = variables

    try:
        resp = httpx.post(MONDAY_API_URL, json=payload, headers=_headers(), timeout=30)
        resp.raise_for_status()
        data = resp.json()

        if "errors" in data:
            err = data["errors"][0].get("message", "Unknown error")
            # Rate limit / complexity budget
            if "ComplexityBudget" in err or "rate limit" in err.lower():
                if retry < MAX_RETRIES:
                    wait = 2 ** retry
                    print(f"  Rate limit hit, retrying in {wait}s...")
                    time.sleep(wait)
                    return _post(query, variables, retry + 1)
            raise RuntimeError(f"Monday.com API error: {err}")

        return data.get("data", {})

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 429 and retry < MAX_RETRIES:
            wait = 2 ** retry
            time.sleep(wait)
            return _post(query, variables, retry + 1)
        raise


# ---------------------------------------------------------------------------
# Board discovery
# ---------------------------------------------------------------------------

def list_boards() -> list[dict]:
    """Return all boards the API token has access to."""
    query = """
    query {
      boards(limit: 100, order_by: created_at) {
        id
        name
        description
        items_count
      }
    }
    """
    return _post(query).get("boards", [])


def get_board_columns(board_id: str) -> list[dict]:
    """Return column metadata for a board."""
    query = """
    query($board_id: [ID!]) {
      boards(ids: $board_id) {
        columns {
          id
          title
          type
          description
        }
      }
    }
    """
    boards = _post(query, {"board_id": [board_id]}).get("boards", [])
    return boards[0]["columns"] if boards else []


# ---------------------------------------------------------------------------
# Item fetching with pagination
# ---------------------------------------------------------------------------

_ITEM_FIELDS = """
    id
    name
    group { title }
    column_values {
      id
      text
      value
    }
"""


def fetch_board_items(board_id: str, column_ids: Optional[list[str]] = None) -> list[dict]:
    """
    Fetch all items from a board, handling pagination automatically.
    column_ids: if provided, only fetch these columns (reduces payload size).
    """
    items = []
    cursor = None

    col_filter = f'column_ids: {column_ids}' if column_ids else ""

    while True:
        if cursor:
            query = f"""
            query($cursor: String!) {{
              next_items_page(limit: 500, cursor: $cursor) {{
                cursor
                items {{ {_ITEM_FIELDS} }}
              }}
            }}
            """
            data = _post(query, {"cursor": cursor})
            page = data.get("next_items_page", {})
        else:
            query = f"""
            query($board_id: [ID!]) {{
              boards(ids: $board_id) {{
                items_page(limit: 500 {', ' + col_filter if col_filter else ''}) {{
                  cursor
                  items {{ {_ITEM_FIELDS} }}
                }}
              }}
            }}
            """
            data = _post(query, {"board_id": [board_id]})
            boards = data.get("boards", [])
            page = boards[0]["items_page"] if boards else {}

        batch = page.get("items", [])
        items.extend(batch)
        cursor = page.get("cursor")

        if not cursor or not batch:
            break

    return items


# ---------------------------------------------------------------------------
# Raw items → flat dict (one row per item)
# ---------------------------------------------------------------------------

def items_to_rows(items: list[dict]) -> list[dict]:
    """
    Flatten Monday.com items into a list of dicts suitable for pd.DataFrame.
    Each column_value's `text` field becomes a column keyed by column title id.
    """
    rows = []
    for item in items:
        row = {
            "_item_id": item["id"],
            "_item_name": item["name"],
            "_group": item.get("group", {}).get("title", ""),
        }
        for cv in item.get("column_values", []):
            # Use text representation — most useful for analysis
            row[cv["id"]] = cv.get("text") or None
        rows.append(row)
    return rows
