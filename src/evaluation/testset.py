from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from core.utils import first_sentence, write_json


def _cell_text(value: Any) -> str:
    if value is None or (not isinstance(value, (list, dict)) and pd.isna(value)):
        return ""
    return str(value).strip()


def build_test_set(df: pd.DataFrame, output_path) -> list[dict[str, Any]]:
    """Build a deterministic 5-10 question evaluation set from clean data."""
    required_columns = {
        "paper_id",
        "title",
        "summary",
        "authors_joined",
        "categories_joined",
        "published",
    }
    missing_columns = sorted(required_columns.difference(df.columns))
    if missing_columns:
        raise ValueError(
            f"Clean dataframe is missing columns: {', '.join(missing_columns)}"
        )

    usable = df.copy()
    usable = usable[
        usable["paper_id"].map(bool)
        & usable["title"].map(bool)
        & usable["summary"].map(bool)
    ]
    usable = usable.sort_values(by=["paper_id"], kind="stable").reset_index(drop=True)
    if len(usable) < 3:
        raise ValueError(
            "At least 3 clean papers are required to build a useful frozen test set."
        )

    # Use a bounded, deterministic subset so rebuilding from the same clean snapshot is stable.
    selected = usable.head(5).to_dict(orient="records")
    candidates: list[tuple[str, str, str]] = []

    for row in selected[:3]:
        title = _cell_text(row["title"])
        candidates.append(
            (
                f"What is the main focus of '{title}'?",
                first_sentence(_cell_text(row["summary"])),
                _cell_text(row["paper_id"]),
            )
        )

    for row in selected:
        authors = _cell_text(row["authors_joined"])
        if authors:
            title = _cell_text(row["title"])
            candidates.append(
                (f"Who authored '{title}'?", authors, _cell_text(row["paper_id"]))
            )
        if len(candidates) >= 5:
            break

    for row in selected:
        published = _cell_text(row["published"])
        if published:
            title = _cell_text(row["title"])
            candidates.append(
                (
                    f"When was '{title}' published?",
                    published,
                    _cell_text(row["paper_id"]),
                )
            )
        if len(candidates) >= 7:
            break

    for row in selected:
        categories = _cell_text(row["categories_joined"])
        if categories:
            title = _cell_text(row["title"])
            candidates.append(
                (
                    f"What categories describe '{title}'?",
                    categories,
                    _cell_text(row["paper_id"]),
                )
            )
        if len(candidates) >= 8:
            break

    # Some Crossref records omit authors/categories. Fill any gap with direct summary questions.
    if len(candidates) < 5:
        for row in selected[3:]:
            title = _cell_text(row["title"])
            candidates.append(
                (
                    f"What is the main focus of '{title}'?",
                    first_sentence(_cell_text(row["summary"])),
                    _cell_text(row["paper_id"]),
                )
            )
            if len(candidates) >= 5:
                break
    if len(candidates) < 5:
        raise ValueError(
            "Could not create at least 5 answerable questions from the clean data."
        )

    test_set = [
        {
            "id": f"q{index}",
            "question_type": "factual",
            "question": question,
            "ground_truth": ground_truth,
            "ground_truth_doc_ids": [paper_id],
        }
        for index, (question, ground_truth, paper_id) in enumerate(
            candidates[:10], start=1
        )
    ]
    write_json(Path(output_path), test_set)
    return test_set
