"""
Analyst node — LLM-powered reasoning over clean data.
Uses GPT-4o to answer the user's question based on the cleaned DataFrame(s).
"""
from __future__ import annotations

import os
import pandas as pd
from dataclasses import dataclass, field
from typing import Optional

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage


# ---------------------------------------------------------------------------
# Output data class
# ---------------------------------------------------------------------------

@dataclass
class AnalysisResult:
    answer: str
    key_metrics: list[dict]          # [{"name": ..., "value": ..., "context": ...}]
    methodology: str
    excluded_rows: str
    follow_ups: list[str]
    raw_response: str = ""


# ---------------------------------------------------------------------------
# Data summarisation helpers
# ---------------------------------------------------------------------------

MAX_FULL_ROWS = 50   # send full table only if dataset is this size or smaller


def _df_to_markdown(df: pd.DataFrame, max_rows: int = MAX_FULL_ROWS) -> str:
    """Return a compact markdown representation of a DataFrame."""
    if len(df) <= max_rows:
        return df.to_markdown(index=False)

    # For large datasets: summary stats + small sample
    lines = [
        f"**Dataset:** {len(df)} rows × {len(df.columns)} columns",
        "",
        "**Column summary:**",
    ]
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_numeric_dtype(s):
            non_null = s.dropna()
            if len(non_null):
                lines.append(
                    f"- `{col}`: min={non_null.min():.2f}, max={non_null.max():.2f}, "
                    f"mean={non_null.mean():.2f}, sum={non_null.sum():.2f}, non-null={len(non_null)}/{len(s)}"
                )
            else:
                lines.append(f"- `{col}`: all null")
        else:
            top = s.value_counts().head(8).to_dict()
            lines.append(f"- `{col}`: {top}  (non-null={s.notna().sum()}/{len(s)})")

    lines += ["", "**Sample rows (first 10):**", df.head(10).to_markdown(index=False)]
    return "\n".join(lines)


def _build_data_context(clean_dfs: dict[str, pd.DataFrame], boards_needed: list[str]) -> str:
    parts = []
    for board in boards_needed:
        if board not in clean_dfs:
            continue
        df = clean_dfs[board]
        parts.append(f"### Board: {board}\n{_df_to_markdown(df)}")
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a senior BI analyst answering questions for a founder.
Your job is to answer the question directly using the data provided.

Rules:
- Answer with specific numbers, not vague statements.
- Show your methodology: what calculation or aggregation you performed.
- If you excluded any rows, say how many and why.
- Never invent numbers — only use what is in the data.
- The data may come from any type of board — work with whatever columns are present.
- Suggest 2-3 follow-up questions the founder might find useful.

Respond in this exact format:

ANSWER:
<direct answer in 1-3 sentences with specific numbers>

KEY_METRICS:
- <metric name>: <value> (<brief context>)
- <metric name>: <value> (<brief context>)

METHODOLOGY:
<brief description of how you calculated the answer>

EXCLUDED_ROWS:
<count and reason, or "None">

FOLLOW_UPS:
- <question 1>
- <question 2>
- <question 3>"""


def _parse_response(text: str) -> AnalysisResult:
    """Parse the structured LLM response into an AnalysisResult."""
    sections = {
        "answer": "",
        "key_metrics": [],
        "methodology": "",
        "excluded_rows": "",
        "follow_ups": [],
    }

    current = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("ANSWER:"):
            current = "answer"
            continue
        elif line.startswith("KEY_METRICS:"):
            current = "key_metrics"
            continue
        elif line.startswith("METHODOLOGY:"):
            current = "methodology"
            continue
        elif line.startswith("EXCLUDED_ROWS:"):
            current = "excluded_rows"
            continue
        elif line.startswith("FOLLOW_UPS:"):
            current = "follow_ups"
            continue

        if not line:
            continue

        if current == "answer":
            sections["answer"] += (" " if sections["answer"] else "") + line
        elif current == "key_metrics" and line.startswith("-"):
            raw = line[1:].strip()
            if ":" in raw:
                name, rest = raw.split(":", 1)
                sections["key_metrics"].append({"name": name.strip(), "value": rest.strip()})
            else:
                sections["key_metrics"].append({"name": raw, "value": ""})
        elif current == "methodology":
            sections["methodology"] += (" " if sections["methodology"] else "") + line
        elif current == "excluded_rows":
            sections["excluded_rows"] += (" " if sections["excluded_rows"] else "") + line
        elif current == "follow_ups" and line.startswith("-"):
            sections["follow_ups"].append(line[1:].strip())

    return AnalysisResult(
        answer=sections["answer"].strip(),
        key_metrics=sections["key_metrics"],
        methodology=sections["methodology"].strip(),
        excluded_rows=sections["excluded_rows"].strip(),
        follow_ups=sections["follow_ups"],
        raw_response=text,
    )


# ---------------------------------------------------------------------------
# Public entrypoint
# ---------------------------------------------------------------------------

def run_analyst(
    user_query: str,
    clean_dfs: dict[str, pd.DataFrame],
    quality_summaries: dict[str, str],
    boards_needed: Optional[list[str]] = None,
) -> AnalysisResult:
    """
    Call GPT-4o with the user query + cleaned data + quality report.
    boards_needed: which boards to include. Defaults to all available.
    """
    if boards_needed is None:
        boards_needed = list(clean_dfs.keys())

    llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0,
        api_key=os.environ["OPENAI_API_KEY"],
    )

    data_context = _build_data_context(clean_dfs, boards_needed)
    quality_context = "\n\n".join(
        f"**{board} data quality:**\n{summary}"
        for board, summary in quality_summaries.items()
        if board in boards_needed
    )

    human_message = f"""Question: {user_query}

{quality_context}

Data:
{data_context}"""

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=human_message),
    ]

    response = llm.invoke(messages)
    return _parse_response(response.content)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()

    from agent.tools.data_loader import load_all
    from agent.nodes.data_cleaner import clean_all

    raw = load_all()
    clean, reports = clean_all(raw)
    quality_summaries = {b: r.summary() for b, r in reports.items()}

    result = run_analyst(
        user_query="What is our pipeline by stage?",
        clean_dfs=clean,
        quality_summaries=quality_summaries,
        boards_needed=list(clean.keys())[:1],
    )

    print("ANSWER:", result.answer)
    print("\nKEY METRICS:")
    for m in result.key_metrics:
        print(f"  {m['name']}: {m['value']}")
    print("\nMETHODOLOGY:", result.methodology)
    print("\nEXCLUDED:", result.excluded_rows)
    print("\nFOLLOW-UPS:")
    for q in result.follow_ups:
        print(f"  - {q}")
