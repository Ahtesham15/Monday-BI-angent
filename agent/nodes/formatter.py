"""
Response formatter — combines caveat generation + confidence scoring + final output.
Input:  AnalysisResult + DataQualityReport(s)
Output: formatted string ready to print to the founder
"""
from __future__ import annotations

from typing import Literal
from agent.nodes.analyst import AnalysisResult
from agent.nodes.data_cleaner import DataQualityReport, ColumnHealth


# ---------------------------------------------------------------------------
# Confidence scoring
# ---------------------------------------------------------------------------

def score_confidence(
    reports: dict[str, DataQualityReport],
    boards_used: list[str],
    is_cross_board: bool = False,
) -> Literal["high", "medium", "low", "insufficient"]:
    issues = []

    for board in boards_used:
        report = reports.get(board)
        if not report:
            continue

        for ch in report.column_health:
            if ch.classification == "dead":
                issues.append("dead_column")
            elif ch.classification == "sparse":
                issues.append("sparse_column")
            elif ch.classification == "partial":
                issues.append("partial_column")

        total_unmapped = sum(len(v) for v in report.unmapped_values.values())
        if total_unmapped > 10:
            issues.append("many_unmapped")
        elif total_unmapped > 0:
            issues.append("some_unmapped")

        if report.contaminated_rows_removed > 0:
            issues.append("contamination")

    if is_cross_board:
        issues.append("cross_board_join")

    if not issues:
        return "high"
    elif "many_unmapped" in issues or issues.count("sparse_column") >= 2 or issues.count("dead_column") >= 2:
        return "low"
    elif len(issues) <= 2:
        return "medium"
    else:
        return "low"


# ---------------------------------------------------------------------------
# Caveat generation
# ---------------------------------------------------------------------------

def generate_caveats(
    reports: dict[str, DataQualityReport],
    boards_used: list[str],
    is_cross_board: bool = False,
) -> list[str]:
    caveats = []

    for board in boards_used:
        report = reports.get(board)
        if not report:
            continue

        if report.contaminated_rows_removed:
            caveats.append(
                f"{report.contaminated_rows_removed} header-contaminated rows were removed "
                f"from {board} (indices {report.contaminated_indices})."
            )

        # Only surface the most impactful data quality issues (top 3 worst columns)
        problem_cols = sorted(
            [ch for ch in report.column_health if ch.classification in ("dead", "sparse")
             and ch.column not in report.dead_columns_excluded],
            key=lambda c: c.missing_rate,
            reverse=True,
        )[:3]
        for ch in problem_cols:
            caveats.append(
                f"'{ch.column}' ({board}) is {ch.missing_rate*100:.0f}% missing — "
                "analysis on this column has significant gaps."
            )

        # Partial columns only if severely partial (≥50%)
        partial_cols = sorted(
            [ch for ch in report.column_health if ch.classification == "partial"
             and ch.missing_rate >= 0.5],
            key=lambda c: c.missing_rate,
            reverse=True,
        )[:2]
        for ch in partial_cols:
            caveats.append(
                f"'{ch.column}' ({board}) is {ch.missing_rate*100:.0f}% missing — "
                "figures may be understated."
            )

        if report.unmapped_values:
            for col, vals in report.unmapped_values.items():
                # Strip UNMAPPED: prefix for display
                display = [v.replace("UNMAPPED:", "") for v in vals]
                caveats.append(
                    f"Unrecognised values in '{col}' ({board}): {', '.join(display[:5])}"
                    + (" and more." if len(display) > 5 else ".")
                )

    if is_cross_board:
        caveats.append(
            "Cross-board join used deal name + owner code + sector as keys. "
            "Deal names are not unique — some matches may be false positives."
        )

    return caveats


# ---------------------------------------------------------------------------
# Final formatter
# ---------------------------------------------------------------------------

CONFIDENCE_EMOJI = {
    "high": "🟢",
    "medium": "🟡",
    "low": "🔴",
    "insufficient": "⛔",
}


def format_response(
    result: AnalysisResult,
    reports: dict[str, DataQualityReport],
    boards_used: list[str],
    is_cross_board: bool = False,
) -> str:
    confidence = score_confidence(reports, boards_used, is_cross_board)
    caveats = generate_caveats(reports, boards_used, is_cross_board)

    lines = []

    # Headline
    lines.append(f"📊 {result.answer}")

    # Key metrics
    if result.key_metrics:
        lines.append("\nKey numbers:")
        for m in result.key_metrics:
            lines.append(f"  • {m['name']}: {m['value']}")

    # Methodology
    if result.methodology:
        lines.append(f"\nHow this was calculated:\n  {result.methodology}")

    # Excluded rows
    if result.excluded_rows and result.excluded_rows.lower() != "none":
        lines.append(f"\nExcluded: {result.excluded_rows}")

    # Caveats
    conf_label = confidence.upper()
    conf_icon = CONFIDENCE_EMOJI.get(confidence, "")
    lines.append(f"\n{conf_icon} Confidence: {conf_label}")
    if caveats:
        lines.append("⚠️  Caveats:")
        for c in caveats:
            lines.append(f"  • {c}")

    # Follow-ups
    if result.follow_ups:
        lines.append("\n💡 You might also want to ask:")
        for q in result.follow_ups:
            lines.append(f"  • {q}")

    return "\n".join(lines)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()

    from agent.tools.data_loader import load_all
    from agent.nodes.data_cleaner import clean_all
    from agent.nodes.analyst import run_analyst

    raw = load_all()
    clean, reports = clean_all(raw)
    quality_summaries = {b: r.summary() for b, r in reports.items()}

    result = run_analyst(
        user_query="What is our pipeline by stage?",
        clean_dfs=clean,
        quality_summaries=quality_summaries,
        boards_needed=["deal_funnel"],
    )

    output = format_response(
        result=result,
        reports=reports,
        boards_used=["deal_funnel"],
    )
    print(output)
