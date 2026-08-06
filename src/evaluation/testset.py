from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from core.utils import first_sentence, read_json, write_json


FROZEN_TEST_FIELDS = {
    "id",
    "question_type",
    "question",
    "ground_truth",
    "ground_truth_doc_ids",
}


def _cell_text(value: Any) -> str:
    if value is None or (not isinstance(value, (list, dict)) and pd.isna(value)):
        return ""
    return str(value).strip()


def load_frozen_test_set(
    path: Path,
    corpus_doc_ids: set[str] | None = None,
    *,
    corpus_name: str = "corpus",
) -> list[dict[str, Any]]:
    """Load and validate the immutable evaluation contract.

    When ``corpus_doc_ids`` is supplied, every ground-truth document must be
    present. Controlled corruption deliberately skips that presence check so a
    removed document remains in the frozen evaluation set and scores as a miss.
    """
    test_set = read_json(Path(path))
    if not isinstance(test_set, list) or not 5 <= len(test_set) <= 10:
        raise ValueError("Frozen test set must contain between 5 and 10 samples.")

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
        raise ValueError(f"Clean dataframe is missing columns: {', '.join(missing_columns)}")

    usable = df.copy()
    usable = usable[
        usable["paper_id"].map(bool)
        & usable["title"].map(bool)
        & usable["summary"].map(bool)
    ]
    usable = usable.sort_values(by=["paper_id"], kind="stable").reset_index(drop=True)
    if len(usable) < 3:
        raise ValueError("At least 3 clean papers are required to build a useful frozen test set.")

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
            candidates.append((f"Who authored '{title}'?", authors, _cell_text(row["paper_id"])))
        if len(candidates) >= 5:
            break

    for row in selected:
        published = _cell_text(row["published"])
        if published:
            title = _cell_text(row["title"])
            candidates.append(
                (f"When was '{title}' published?", published, _cell_text(row["paper_id"]))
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
        raise ValueError("Could not create at least 5 answerable questions from the clean data.")

    test_set = [
        {
            "id": f"q{index}",
            "question_type": "factual",
            "question": question,
            "ground_truth": ground_truth,
            "ground_truth_doc_ids": [paper_id],
        }
        for index, (question, ground_truth, paper_id) in enumerate(candidates[:10], start=1)
    ]
    write_json(Path(output_path), test_set)
    return test_set
