from __future__ import annotations

from datetime import UTC, datetime
import hashlib
from pathlib import Path

import pandas as pd

from core.config import load_settings
from core.utils import read_json, write_json, write_text
from evaluation.testset import load_frozen_test_set


RAW_RECORD_FIELDS = {
    "paper_id",
    "title",
    "summary",
    "authors",
    "categories",
    "primary_category",
    "published",
    "updated",
    "abs_url",
    "pdf_url",
    "comment",
}
REQUIRED_CLEAN_COLUMNS = {
    "paper_id",
    "title",
    "summary",
    "published",
    "authors_joined",
    "categories_joined",
    "age_days",
    "text_for_embedding",
    "abs_url",
    "pdf_url",
}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _non_blank(series: pd.Series) -> pd.Series:
    return series.notna() & series.astype(str).str.strip().ne("")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def main() -> None:
    """Validate C2 artifacts and write reproducible checkpoint evidence."""
    settings = load_settings()
    paths = settings.paths
    required_paths = [
        paths.raw_api_response,
        paths.raw_records_json,
        paths.clean_csv,
        paths.clean_json,
        paths.eval_testset,
    ]
    missing_paths = [str(path) for path in required_paths if not path.exists()]
    _require(not missing_paths, "C2 is missing artifacts: " + ", ".join(missing_paths))

    raw_response = read_json(paths.raw_api_response)
    _require(isinstance(raw_response, dict), "Raw Crossref response must be a JSON object.")
    message = raw_response.get("message")
    _require(isinstance(message, dict), "Raw Crossref response is missing message object.")
    api_items = message.get("items")
    _require(isinstance(api_items, list), "Raw Crossref response message.items must be a list.")

    raw_records = read_json(paths.raw_records_json)
    _require(isinstance(raw_records, list) and raw_records, "Parsed raw records must be a non-empty list.")
    for index, record in enumerate(raw_records):
        _require(
            isinstance(record, dict) and RAW_RECORD_FIELDS.issubset(record),
            f"Raw record {index} does not match PaperRecord schema.",
        )

    clean_json = read_json(paths.clean_json)
    _require(isinstance(clean_json, list) and clean_json, "Clean JSON must be a non-empty list.")
    clean_csv = pd.read_csv(paths.clean_csv, keep_default_na=False)
    _require(
        REQUIRED_CLEAN_COLUMNS.issubset(clean_csv.columns),
        "Clean CSV is missing columns: "
        + ", ".join(sorted(REQUIRED_CLEAN_COLUMNS.difference(clean_csv.columns))),
    )
    _require(len(clean_csv) == len(clean_json), "Clean CSV and JSON row counts differ.")

    for column in ("paper_id", "title", "summary", "published", "text_for_embedding"):
        _require(_non_blank(clean_csv[column]).all(), f"Clean column {column} contains blank values.")
    normalized_ids = clean_csv["paper_id"].astype(str).str.strip().str.casefold()
    _require(not normalized_ids.duplicated().any(), "Clean paper_id values must be unique.")
    _require(
        clean_csv["summary"].astype(str).str.len().ge(100).all(),
        "Every clean summary must contain at least 100 characters.",
    )
    published = pd.to_datetime(clean_csv["published"], errors="coerce", utc=True)
    _require(published.notna().all(), "Every clean published value must be a valid date.")
    ages = pd.to_numeric(clean_csv["age_days"], errors="coerce")
    _require(ages.notna().all(), "Every clean age_days value must be numeric.")
    canonical_text = clean_csv["text_for_embedding"].astype(str)
    _require(
        (
            canonical_text.str.startswith("Title: ")
            & canonical_text.str.contains(" | Authors: ", regex=False)
            & canonical_text.str.contains(" | Summary: ", regex=False)
        ).all(),
        "text_for_embedding does not follow the canonical template.",
    )

    csv_ids = set(normalized_ids)
    json_ids = {str(record["paper_id"]).strip().casefold() for record in clean_json}
    _require(csv_ids == json_ids, "Clean CSV and JSON contain different paper IDs.")
    test_set = load_frozen_test_set(
        paths.eval_testset,
        set(clean_csv["paper_id"].astype(str)),
        corpus_name="C2 clean corpus",
    )
    test_hash = _sha256(paths.eval_testset)
    ground_truth_ids = sorted(
        {
            str(doc_id)
            for sample in test_set
            for doc_id in sample["ground_truth_doc_ids"]
        },
        key=str.casefold,
    )

    evidence = {
        "checkpoint": "C2",
        "status": "PASS",
        "validated_at_utc": datetime.now(UTC).isoformat(),
        "artifacts": {
            "raw_response": str(paths.raw_api_response.relative_to(paths.project_dir)),
            "raw_records": str(paths.raw_records_json.relative_to(paths.project_dir)),
            "clean_csv": str(paths.clean_csv.relative_to(paths.project_dir)),
            "clean_json": str(paths.clean_json.relative_to(paths.project_dir)),
            "frozen_test_set": str(paths.eval_testset.relative_to(paths.project_dir)),
        },
        "counts": {
            "crossref_api_items": len(api_items),
            "parsed_raw_records": len(raw_records),
            "clean_records": len(clean_csv),
            "test_samples": len(test_set),
            "unique_ground_truth_documents": len(ground_truth_ids),
        },
        "frozen_test_set": {
            "sha256": test_hash,
            "question_types": sorted({sample["question_type"] for sample in test_set}),
            "ground_truth_doc_ids": ground_truth_ids,
        },
        "contracts": {
            "raw_schema_valid": True,
            "clean_schema_valid": True,
            "clean_csv_json_consistent": True,
            "paper_ids_unique_non_blank": True,
            "summary_minimum_100_chars": True,
            "published_and_age_days_valid": True,
            "embedding_text_canonical": True,
            "test_schema_valid": True,
            "all_ground_truth_documents_present": True,
        },
    }
    evidence_path = paths.project_dir / "data" / "results" / "checkpoint_c2_validation.json"
    report_path = paths.project_dir / "data" / "reports" / "checkpoint_c2_report.md"
    write_json(evidence_path, evidence)
    write_text(
        report_path,
        "\n".join(
            [
                "# Checkpoint C2 — Clean Data & Frozen Evaluation Set",
                "",
                "Status: **PASS**",
                "",
                "| Evidence | Value |",
                "| --- | --- |",
                f"| Crossref API items | {len(api_items)} |",
                f"| Parsed raw records | {len(raw_records)} |",
                f"| Clean records | {len(clean_csv)} |",
                f"| Frozen questions | {len(test_set)} |",
                f"| Unique ground-truth documents | {len(ground_truth_ids)} |",
                f"| Test-set SHA-256 | `{test_hash}` |",
                "",
                "## Why the test set is frozen",
                "",
                "The questions, reference answers, and ground-truth document IDs must remain identical "
                "across baseline, corrupted, and repaired evaluations. Otherwise a metric change could "
                "come from a different or easier test set instead of the data state being measured.",
                "",
                "## Missing ground-truth document policy",
                "",
                "An unexpected missing ID in baseline or repaired data is a broken evaluation contract: "
                "stop the pipeline, restore the document from the audited raw snapshot, rebuild the index, "
                "and evaluate again. During controlled corruption, keep the frozen question and score the "
                "missing document as a retrieval miss. Never silently delete the question or replace its ID.",
                "",
            ]
        ),
    )
    print(
        "Checkpoint C2 PASS: "
        f"{len(raw_records)} raw records, {len(clean_csv)} clean records, "
        f"{len(test_set)} frozen questions, sha256={test_hash}."
    )


if __name__ == "__main__":
    main()
