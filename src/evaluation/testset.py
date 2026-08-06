from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from core.utils import first_sentence, write_json


REQUIRED_COLUMNS = {
    "paper_id",
    "title",
    "summary",
    "authors_joined",
    "categories_joined",
    "published",
}
MAX_SELECTED_DOCUMENTS = 6


def _question_specs(row: pd.Series) -> list[tuple[str, str, str]]:
    paper_id = str(row["paper_id"])
    title = str(row["title"])
    reference = f"the paper with DOI '{paper_id}' titled {title}"
    specs = [
        (
            "summary",
            f"What is the summary of {reference}?",
            first_sentence(str(row["summary"])),
        ),
        (
            "authors",
            f"Who authored {reference}?",
            str(row["authors_joined"]),
        ),
        (
            "date",
            f"When was {reference} published?",
            str(row["published"]),
        ),
        (
            "categories",
            f"What categories are associated with {reference}?",
            str(row["categories_joined"]),
        ),
    ]
    return [spec for spec in specs if spec[2].strip()]


def build_test_set(df: pd.DataFrame, output_path) -> list[dict[str, Any]]:
    """Tạo evaluation set deterministic từ cleaned dataframe và ghi JSON."""
    missing = REQUIRED_COLUMNS.difference(df.columns)
    if missing:
        raise ValueError(f"Cleaned dataframe thiếu các cột bắt buộc: {sorted(missing)}")

    candidates = df.copy()
    for column in REQUIRED_COLUMNS:
        candidates[column] = candidates[column].fillna("")

    candidates = candidates[
        candidates["paper_id"].astype(str).str.strip().ne("")
        & candidates["title"].astype(str).str.strip().ne("")
        & candidates["summary"].astype(str).str.strip().ne("")
        & candidates["published"].astype(str).str.strip().ne("")
    ]
    candidates = (
        candidates.drop_duplicates(subset=["paper_id"], keep="first")
        .sort_values(["published", "paper_id"], ascending=[False, True], kind="stable")
    )

    if len(candidates) < 2:
        raise ValueError("Cần ít nhất hai document hợp lệ để tạo evaluation set.")

    selected = candidates.head(MAX_SELECTED_DOCUMENTS)
    test_set: list[dict[str, Any]] = []
    counters: dict[str, int] = {}

    for _, row in selected.iterrows():
        for question_type, question, ground_truth in _question_specs(row):
            counters[question_type] = counters.get(question_type, 0) + 1
            test_set.append(
                {
                    "id": f"{question_type}-{counters[question_type]:03d}",
                    "question_type": question_type,
                    "question": question,
                    "ground_truth": ground_truth,
                    "ground_truth_doc_ids": [str(row["paper_id"])],
                }
            )

    if not test_set:
        raise ValueError("Không tạo được câu hỏi hợp lệ từ cleaned dataframe.")

    write_json(Path(output_path), test_set)
    return test_set
