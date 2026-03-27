"""
Data cleaner — 6-stage pipeline, fully driven by config/boards.yaml.
No hardcoded column names or status maps.
"""
from __future__ import annotations

import os
import pandas as pd
from dataclasses import dataclass, field
from typing import Literal, Optional

from agent.tools.schema_registry import (
    get_columns,
    get_columns_by_type,
    get_dead_columns,
    get_status_map,
    get_excel_title_map,
    get_monday_id_map,
)
from agent.tools.normalizers import (
    coerce_number,
    coerce_date,
    parse_quantity_with_unit,
    normalize_status,
)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class ColumnHealth:
    column: str
    missing_rate: float
    classification: Literal["usable", "partial", "sparse", "dead"]
    total_rows: int
    missing_rows: int
    note: Optional[str] = None


@dataclass
class DataQualityReport:
    board_name: str
    total_rows: int
    clean_rows: int

    contaminated_rows_removed: int = 0
    contaminated_indices: list[int] = field(default_factory=list)

    renamed_columns: dict[str, str] = field(default_factory=dict)
    unmapped_columns: list[str] = field(default_factory=list)

    type_errors: list[dict] = field(default_factory=list)
    coercion_count: int = 0

    normalization_log: list[dict] = field(default_factory=list)
    unmapped_values: dict[str, list[str]] = field(default_factory=dict)

    column_health: list[ColumnHealth] = field(default_factory=list)
    dead_columns_excluded: list[str] = field(default_factory=list)

    suspected_duplicates: list[dict] = field(default_factory=list)
    duplicate_count: int = 0

    def summary(self) -> str:
        lines = [f"Board: {self.board_name} ({self.total_rows} rows → {self.clean_rows} clean)"]
        if self.contaminated_rows_removed:
            lines.append(
                f"  ⚠ Removed {self.contaminated_rows_removed} header-contaminated rows "
                f"at indices {self.contaminated_indices}"
            )
        if self.type_errors:
            lines.append(f"  ⚠ {len(self.type_errors)} type coercion failures")
        if self.unmapped_values:
            total = sum(len(v) for v in self.unmapped_values.values())
            lines.append(
                f"  ⚠ {total} unmapped status values across {len(self.unmapped_values)} columns"
            )
        dead = [ch for ch in self.column_health if ch.classification == "dead"]
        sparse = [ch for ch in self.column_health if ch.classification == "sparse"]
        if dead:
            lines.append(f"  ⚠ {len(dead)} dead columns excluded: {', '.join(ch.column for ch in dead)}")
        if sparse:
            lines.append(
                f"  ⚠ {len(sparse)} sparse columns (>60% missing): "
                f"{', '.join(ch.column for ch in sparse)}"
            )
        if self.suspected_duplicates:
            lines.append(f"  ⚠ {self.duplicate_count} suspected duplicate pairs detected")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Stage 1 + 2: Column renaming then header contamination
# (Rename first so contamination check works against canonical names + excel
#  titles regardless of whether data came from Excel or the API.)
# ---------------------------------------------------------------------------

def _rename_columns(df: pd.DataFrame, board: str, report: DataQualityReport) -> pd.DataFrame:
    source = os.getenv("DATA_SOURCE", "excel").lower()
    col_map = get_excel_title_map(board) if source != "api" else get_monday_id_map(board)

    renamed, unmapped = {}, []
    for col in df.columns:
        if col in col_map:
            renamed[col] = col_map[col]
        else:
            unmapped.append(col)

    report.renamed_columns = renamed
    report.unmapped_columns = unmapped
    return df.rename(columns=renamed)


def _remove_header_contamination(df: pd.DataFrame, board: str, report: DataQualityReport) -> pd.DataFrame:
    """
    Detect rows where cell values match their column's canonical name OR excel title.
    Works for both Excel and API data because renaming already happened.
    """
    from agent.tools.schema_registry import get_columns as _get_cols
    # Build a set of known label strings per canonical column name
    col_labels: dict[str, set[str]] = {}
    for cname, cfg in _get_cols(board).items():
        labels = {cname.lower(), cname.replace("_", " ").lower()}
        if "excel_title" in cfg:
            labels.add(cfg["excel_title"].strip().lower())
        col_labels[cname] = labels

    contaminated = []
    for idx, row in df.iterrows():
        matches = 0
        non_null = 0
        for col in df.columns:
            val = row[col]
            if pd.isna(val):
                continue
            non_null += 1
            labels = col_labels.get(col, {col.lower()})
            if str(val).strip().lower() in labels:
                matches += 1
        if non_null > 0 and matches / non_null > 0.5:
            contaminated.append(idx)

    report.contaminated_rows_removed = len(contaminated)
    report.contaminated_indices = contaminated
    return df.drop(contaminated).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Stage 3: Type coercion (schema-driven)
# ---------------------------------------------------------------------------

def _coerce_types(df: pd.DataFrame, board: str, report: DataQualityReport) -> pd.DataFrame:
    df = df.copy()
    cols = get_columns(board)

    for col_name, cfg in cols.items():
        if col_name not in df.columns:
            continue
        ctype = cfg.get("type", "text")

        if ctype == "number":
            parsed = []
            for i, val in enumerate(df[col_name]):
                num, err = coerce_number(val)
                if err:
                    report.type_errors.append({"row": i, "col": col_name, "raw": val, "error": err})
                else:
                    report.coercion_count += 1
                parsed.append(num)
            df[col_name] = pd.array(parsed, dtype=pd.Float64Dtype())

        elif ctype == "date":
            parsed = []
            for i, val in enumerate(df[col_name]):
                dt, err = coerce_date(val, col_name)
                if err and "Header contamination" not in err:
                    report.type_errors.append({"row": i, "col": col_name, "raw": val, "error": err})
                else:
                    report.coercion_count += 1
                parsed.append(dt)
            df[col_name] = pd.to_datetime(parsed, errors="coerce")

        elif ctype == "quantity_with_unit":
            vals, units = zip(*df[col_name].map(parse_quantity_with_unit))
            df[f"{col_name}_value"] = pd.array(list(vals), dtype=pd.Float64Dtype())
            df[f"{col_name}_unit"] = list(units)

    return df


# ---------------------------------------------------------------------------
# Stage 4: Status normalization (schema-driven)
# ---------------------------------------------------------------------------

def _normalize_statuses(df: pd.DataFrame, board: str, report: DataQualityReport) -> pd.DataFrame:
    df = df.copy()
    status_cols = get_columns_by_type(board, "status")

    for col in status_cols:
        if col not in df.columns:
            continue
        cmap = get_status_map(board, col)
        if not cmap:
            continue

        normalized = []
        for val in df[col]:
            canonical, method, score = normalize_status(val, cmap)
            report.normalization_log.append(
                {"raw": val, "canonical": canonical, "method": method, "score": score, "col": col}
            )
            if method == "unmapped":
                report.unmapped_values.setdefault(col, [])
                if canonical not in report.unmapped_values[col]:
                    report.unmapped_values[col].append(canonical)
            normalized.append(canonical if canonical != "MISSING" else None)
        df[col] = normalized

    return df


# ---------------------------------------------------------------------------
# Stage 5: Column health + dead column removal
# ---------------------------------------------------------------------------

def _assess_column_health(df: pd.DataFrame, board: str, report: DataQualityReport) -> pd.DataFrame:
    df = df.copy()
    schema_dead = get_dead_columns(board)

    for col in df.columns:
        missing = df[col].isna().sum()
        rate = missing / len(df) if len(df) > 0 else 0
        if rate > 0.9:
            cls = "dead"
        elif rate > 0.6:
            cls = "sparse"
        elif rate > 0.2:
            cls = "partial"
        else:
            cls = "usable"
        report.column_health.append(
            ColumnHealth(col, round(rate, 3), cls, len(df), int(missing))
        )

    # Drop columns explicitly marked dead in schema
    cols_to_drop = [c for c in schema_dead if c in df.columns]
    report.dead_columns_excluded = cols_to_drop
    return df.drop(columns=cols_to_drop)


# ---------------------------------------------------------------------------
# Stage 6: Duplicate detection
# ---------------------------------------------------------------------------

def _detect_duplicates(df: pd.DataFrame, board: str, report: DataQualityReport) -> None:
    from thefuzz import fuzz as _fuzz
    from agent.tools.schema_registry import get_cross_board_keys, get_primary_name_col

    name_col = get_primary_name_col(board)
    attribute_cols = [c for c in get_cross_board_keys(board) if c != name_col]

    if name_col not in df.columns:
        return

    names = df[name_col].dropna().reset_index()
    suspects = []

    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            score = _fuzz.ratio(
                str(names.loc[i, name_col]).lower(),
                str(names.loc[j, name_col]).lower(),
            )
            if score >= 85:
                idx_i = names.loc[i, "index"]
                idx_j = names.loc[j, "index"]
                matched_on = [
                    col for col in attribute_cols
                    if col in df.columns
                    and pd.notna(df.loc[idx_i, col])
                    and pd.notna(df.loc[idx_j, col])
                    and str(df.loc[idx_i, col]).lower() == str(df.loc[idx_j, col]).lower()
                ]
                if matched_on:
                    suspects.append({
                        "row_a": idx_i, "row_b": idx_j,
                        "name_a": names.loc[i, name_col],
                        "name_b": names.loc[j, name_col],
                        "name_similarity": score,
                        "matched_on": matched_on,
                    })

    report.suspected_duplicates = suspects
    report.duplicate_count = len(suspects)


# ---------------------------------------------------------------------------
# Public entrypoint
# ---------------------------------------------------------------------------

def clean_board(df: pd.DataFrame, board: str) -> tuple[pd.DataFrame, DataQualityReport]:
    report = DataQualityReport(board_name=board, total_rows=len(df), clean_rows=0)

    df = _rename_columns(df, board, report)
    df = _remove_header_contamination(df, board, report)
    df = _coerce_types(df, board, report)
    df = _normalize_statuses(df, board, report)
    df = _assess_column_health(df, board, report)
    _detect_duplicates(df, board, report)

    report.clean_rows = len(df)
    return df, report


def clean_all(raw: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], dict[str, DataQualityReport]]:
    clean_dfs, reports = {}, {}
    for board, df in raw.items():
        clean_dfs[board], reports[board] = clean_board(df, board)
    return clean_dfs, reports


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    from agent.tools.data_loader import load_all
    raw = load_all()
    clean, reports = clean_all(raw)
    for board, report in reports.items():
        print("\n" + "=" * 60)
        print(report.summary())
