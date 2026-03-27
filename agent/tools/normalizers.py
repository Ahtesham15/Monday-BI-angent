"""
Pure type coercion and fuzzy matching functions.
Status canonical maps are no longer stored here — they live in config/boards.yaml.
"""
import re
import pandas as pd
import dateutil.parser
from datetime import datetime
from typing import Optional
from thefuzz import fuzz


def coerce_number(value) -> tuple[Optional[float], Optional[str]]:
    """Returns (parsed_value, error_message)."""
    if pd.isna(value):
        return None, None
    s = str(value).strip()
    if not s or s.lower() == "nan":
        return None, None
    s = re.sub(r"[₹$,\s]", "", s)
    multipliers = {"k": 1e3, "K": 1e3, "M": 1e6, "B": 1e9, "Cr": 1e7, "L": 1e5}
    for suffix, mult in multipliers.items():
        if s.endswith(suffix):
            try:
                return float(s[: -len(suffix)]) * mult, None
            except ValueError:
                return None, f"Failed to parse '{value}' as number"
    try:
        return float(s), None
    except ValueError:
        return None, f"Failed to parse '{value}' as number"


def coerce_date(value, column_name: str = "") -> tuple[Optional[datetime], Optional[str]]:
    """Returns (parsed_date, error_message). Filters header contamination."""
    if pd.isna(value):
        return None, None
    s = str(value).strip()
    if not s or s.lower() == "nan":
        return None, None
    if column_name and s.lower() == column_name.lower():
        return None, f"Header contamination: '{value}'"
    if isinstance(value, datetime):
        return value, None
    try:
        return dateutil.parser.parse(s), None
    except (ValueError, OverflowError):
        return None, f"Failed to parse '{value}' as date"


def parse_quantity_with_unit(value) -> tuple[Optional[float], Optional[str]]:
    """Parse '5360 HA' → (5360.0, 'HA'),  '45days' → (45.0, 'days')."""
    if pd.isna(value):
        return None, None
    s = str(value).strip()
    match = re.match(r"^([\d.,]+)\s*(.*)$", s)
    if match:
        try:
            num = float(match.group(1).replace(",", ""))
            unit = match.group(2).strip() or None
            return num, unit
        except ValueError:
            pass
    return None, s


def normalize_status(
    raw_value,
    canonical_map: dict[str, list[str]],
    threshold: int = 80,
) -> tuple[str, str, int]:
    """
    Three-tier matching: exact → case-insensitive → fuzzy.
    Returns (canonical_value, match_method, confidence_score).
    """
    if pd.isna(raw_value):
        return "MISSING", "null", 0

    raw = str(raw_value).strip()
    if not raw or raw.lower() == "nan":
        return "MISSING", "null", 0

    # Tier 1: Exact
    for canonical, variants in canonical_map.items():
        if raw in variants:
            return canonical, "exact", 100

    # Tier 2: Case-insensitive
    raw_lower = raw.lower()
    for canonical, variants in canonical_map.items():
        if raw_lower in [v.lower() for v in variants]:
            return canonical, "case_insensitive", 95

    # Tier 3: Fuzzy
    best_score, best_canonical = 0, None
    for canonical, variants in canonical_map.items():
        for variant in variants:
            score = fuzz.ratio(raw_lower, variant.lower())
            if score > best_score:
                best_score = score
                best_canonical = canonical

    if best_score >= threshold:
        return best_canonical, "fuzzy", best_score

    return f"UNMAPPED:{raw}", "unmapped", 0
