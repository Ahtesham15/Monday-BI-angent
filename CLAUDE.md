# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the agent

```bash
cd "bi-agent"

# Single question
python main.py "What is our pipeline by stage?"

# Interactive REPL (supports multi-turn, /new to reset session)
python main.py

# Discover Monday.com boards
python scripts/introspect_board.py

# Show columns for a specific board
python scripts/introspect_board.py <board_id>

# Smoke-test individual layers
python agent/tools/data_loader.py
python agent/nodes/data_cleaner.py
python agent/nodes/formatter.py
```

## Environment (`.env`)

```
OPENAI_API_KEY=...
MONDAY_API_KEY=...
DATA_SOURCE=excel        # "excel" or "api"
```

Install dependencies: `pip install -r requirements.txt`

## Architecture

### LangGraph flow

```
main.py
  └── agent/pipeline.py          # manages thread_id, invokes the graph
        └── agent/graph.py       # StateGraph definition + MemorySaver checkpointer
              ├── router_node    # keyword match → boards_needed (reads boards.yaml)
              ├── fetcher_node   # load + clean data → data_cache (skips if already loaded)
              ├── analyst_node   # GPT-4o reasoning over clean data
              ├── formatter_node # confidence scoring + caveats + response string
              └── increment_retry → analyst_node  (conditional retry loop)
```

**Conditional edge:** after `formatter_node`, if confidence is `low`/`insufficient` and `retry_count < max_retries`, loops back to `analyst_node` with a nudge prompt. Max 2 retries.

### State split (important)

LangGraph state (`agent/state.py`) must be serializable — it only holds strings, dicts, lists, and message objects.

DataFrames and `DataQualityReport` objects live in `agent/data_cache.py` (plain Python dict, keyed by `thread_id`). Nodes read from/write to this cache directly; the state only holds `thread_id` as the key and `quality_summaries` (string) for the analyst prompt.

### Single source of truth: `config/boards.yaml`

All board-specific config lives here — nothing is hardcoded in Python:
- `monday_board_id` — live API board ID
- `primary_name_col` — canonical name of the board's item-name column
- `excel_title` / `monday_id` per column — drives column renaming for both data sources
- `type` per column — drives type coercion: `text | number | date | status | quantity_with_unit`
- `canonical_values` per status column — drives fuzzy normalization
- `dead: true` — auto-excluded columns
- `cross_board_key: true` — columns used for cross-board joining
- `router_keywords` per board — drives query routing

To add a new board: add a YAML entry with `monday_board_id`, `primary_name_col`, columns, and `router_keywords`. No Python changes needed.

### Data cleaning pipeline (6 stages, in `data_cleaner.py`)

1. Column rename (Excel title or Monday ID → canonical name)
2. Header contamination removal (checks value against canonical name + excel_title)
3. Type coercion (number, date, quantity_with_unit)
4. Status normalization (exact → case-insensitive → fuzzy, threshold 80)
5. Column health assessment + dead column drop
6. Duplicate detection (fuzzy name match + attribute overlap)

### Session behaviour

- First question in a session: fetches from Monday.com API (or Excel), cleans, caches (~15-25s)
- Subsequent questions: LLM call only (~10-12s), data reused from `data_cache`
- `/new` in interactive mode: clears cache, resets thread, next question re-fetches

### Known data quirks (handled automatically)

- Deal Funnel rows 50 and 179 are header-contaminated (Monday.com export artefact)
- `close_date_actual` is 92% empty — marked `dead: true` in schema
- Work Order `customer_code` uses `WOCOMPANY_` prefix; Deal Funnel uses `COMPANY` — incompatible for joining
- `quantity_per_po` contains mixed units ("5360 HA", "45days") — split into `_value` and `_unit` columns
- `billing_status` contains the typo `"BIlled"` — handled by `canonical_values` in schema

## What is not built yet (planned)

- Cross-board linker node (composite-key join on deal_name + owner_code + sector)
- SQLite caching for API responses (reduce Monday.com API calls between sessions)
- Eval suite (`evals/`)
- Query-aware confidence scoring (currently scores all board columns, not just ones used in the answer)
