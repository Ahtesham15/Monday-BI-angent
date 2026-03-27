"""
Introspect Monday.com boards — discover board IDs and column metadata.
Run once to populate config/boards.yaml.

Usage:
  python scripts/introspect_board.py              # list all boards
  python scripts/introspect_board.py <board_id>   # show columns for a board
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from agent.tools.monday_client import list_boards, get_board_columns


def show_boards():
    print("\nYour Monday.com boards:\n")
    boards = list_boards()
    print(f"{'ID':<15} {'Items':<8} Name")
    print("-" * 60)
    for b in boards:
        print(f"{b['id']:<15} {str(b.get('items_count', '?')):<8} {b['name']}")
    print(f"\nTotal: {len(boards)} boards")


def show_columns(board_id: str):
    print(f"\nColumns for board {board_id}:\n")
    cols = get_board_columns(board_id)
    print(f"{'Monday ID':<30} {'Type':<20} Title")
    print("-" * 70)
    for c in cols:
        print(f"{c['id']:<30} {c['type']:<20} {c['title']}")
    print(f"\nTotal: {len(cols)} columns")
    print("\nYAML snippet for boards.yaml:")
    print("    columns:")
    for c in cols:
        ctype = _infer_type(c["type"])
        print(f"      {_to_snake(c['title'])}:")
        print(f"        monday_id: \"{c['id']}\"")
        print(f"        title: \"{c['title']}\"")
        print(f"        type: \"{ctype}\"")


def _infer_type(monday_type: str) -> str:
    mapping = {
        "text": "text", "name": "text", "long_text": "text",
        "numeric": "number", "numbers": "number",
        "date": "date", "timeline": "date",
        "status": "status", "color": "status",
        "dropdown": "status",
        "boolean": "boolean", "checkbox": "boolean",
        "people": "text", "person": "text",
        "email": "text", "phone": "text", "link": "text",
    }
    return mapping.get(monday_type.lower(), "text")


def _to_snake(title: str) -> str:
    import re
    s = title.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        show_columns(sys.argv[1])
    else:
        show_boards()
