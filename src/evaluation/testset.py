from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from core.utils import first_sentence, read_json, write_json


REQUIRED_COLUMNS = {
    "paper_id",
    "title",
    "summary",
    "authors_joined",
    "categories_joined",
    "published",
}
MAX_SELECTED_DOCUMENTS = 6
MAX_TEST_SAMPLES = 10
FROZEN_TEST_FIELDS = {
    "id",
    "question_type",
    "question",
    "ground_truth",
    "ground_truth_doc_ids",
}


def load_frozen_test_set(
    path: Path,
    corpus_doc_ids: set[str] | None = None,
    *,
    corpus_name: str = "corpus",
) -> list[dict[str, Any]]:
    """Load and validate the immutable evaluation contract.

    Baseline and repaired corpora must contain every ground-truth document.
    Controlled corruption omits ``corpus_doc_ids`` so a deliberately removed
    document remains in the frozen test set and is scored as a retrieval miss.
    """
    test_set = read_json(Path(path))
    if not isinstance(test_set, list) or not 5 <= len(test_set) <= MAX_TEST_SAMPLES:
        raise ValueError(
            f"Frozen test set must contain between 5 and {MAX_TEST_SAMPLES} samples."
        )

    sample_ids: set[str] = set()
    expected_doc_ids: set[str] = set()
    for index, item in enumerate(test_set):
        if not isinstance(item, dict) or not FROZEN_TEST_FIELDS.issubset(item):
            raise ValueError(
                f"Frozen test sample at index {index} does not match the required schema."
            )
        for field in ("id", "question_type", "question", "ground_truth"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise ValueError(
                    f"Frozen test sample at index {index} has an empty or invalid {field}."
                )
        sample_id = item["id"].strip().casefold()
        if sample_id in sample_ids:
            raise ValueError(f"Frozen test set contains duplicate sample id: {item['id']}")
        sample_ids.add(sample_id)

        doc_ids = item["ground_truth_doc_ids"]
        if not isinstance(doc_ids, list) or not doc_ids:
            raise ValueError(
                f"Frozen test sample at index {index} must contain ground_truth_doc_ids."
            )
        for doc_id in doc_ids:
            normalized_id = str(doc_id).strip().casefold()
            if not normalized_id:
                raise ValueError(
                    f"Frozen test sample at index {index} contains an empty ground-truth ID."
                )
            expected_doc_ids.add(normalized_id)

    if corpus_doc_ids is not None:
        available_ids = {str(doc_id).strip().casefold() for doc_id in corpus_doc_ids}
        missing_ids = sorted(expected_doc_ids.difference(available_ids))
        if missing_ids:
            raise RuntimeError(
                f"{corpus_name} is missing frozen ground-truth documents: "
                + ", ".join(missing_ids)
            )
    return test_set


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
            if len(test_set) >= MAX_TEST_SAMPLES:
                break
        if len(test_set) >= MAX_TEST_SAMPLES:
            break

    if not test_set:
        raise ValueError("Không tạo được câu hỏi hợp lệ từ cleaned dataframe.")

    write_json(Path(output_path), test_set)
    return test_set
