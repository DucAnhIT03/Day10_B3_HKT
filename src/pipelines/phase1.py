from __future__ import annotations

import json
from datetime import UTC, datetime

import pandas as pd

from core.config import load_settings
from core.utils import read_json, write_csv, write_json
from evaluation.metrics import evaluate_pipeline
from evaluation.testset import build_test_set
from ingestion.cleaning import build_clean_dataframe
from ingestion.crossref import fetch_source_records, load_raw_records
from observability.quality import build_freshness_report, run_data_quality_checks
from observability.reporting import generate_phase1_report
from retrieval.index import LocalEmbeddingIndex


def _json_records(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.to_json(orient="records", date_format="iso"))


def _load_frozen_test_set(path, clean_doc_ids: set[str]) -> list[dict]:
    test_set = read_json(path)
    required = {
        "id",
        "question_type",
        "question",
        "ground_truth",
        "ground_truth_doc_ids",
    }
    if not isinstance(test_set, list) or not 5 <= len(test_set) <= 10:
        raise ValueError("Frozen test set must contain between 5 and 10 samples.")
    for index, item in enumerate(test_set):
        if not isinstance(item, dict) or not required.issubset(item):
            raise ValueError(
                f"Frozen test sample at index {index} does not match the required schema."
            )
    expected_ids = {
        str(doc_id) for item in test_set for doc_id in item["ground_truth_doc_ids"]
    }
    missing_ids = sorted(expected_ids.difference(clean_doc_ids))
    if missing_ids:
        raise RuntimeError(
            "Baseline corpus is missing frozen ground-truth documents: "
            + ", ".join(missing_ids)
        )
    return test_set


def main() -> None:
    """Run the reproducible clean-data baseline from raw snapshot to evidence."""
    settings = load_settings()
    raw_snapshot_complete = (
        settings.paths.raw_api_response.exists()
        and settings.paths.raw_records_json.exists()
        and settings.paths.raw_provenance_json.exists()
    )
    source_refreshed = settings.refresh_source or not raw_snapshot_complete
    records = (
        fetch_source_records(settings)
        if source_refreshed
        else load_raw_records(settings.paths.raw_records_json)
    )

    run_date = datetime.now(UTC)
    clean_df = build_clean_dataframe(records, run_date=run_date)
    if clean_df.empty:
        raise RuntimeError("Baseline cleaning produced no valid papers.")
    write_csv(clean_df, settings.paths.clean_csv)
    write_json(settings.paths.clean_json, _json_records(clean_df))

    index = LocalEmbeddingIndex.build(
        clean_df, settings, settings.paths.embeddings_json
    )
    clean_doc_ids = set(clean_df["paper_id"].astype(str))
    if settings.refresh_test_set or not settings.paths.eval_testset.exists():
        test_set = build_test_set(clean_df, settings.paths.eval_testset)
    else:
        test_set = _load_frozen_test_set(settings.paths.eval_testset, clean_doc_ids)

    evaluation = evaluate_pipeline(
        settings=settings,
        index=index,
        test_set_path=settings.paths.eval_testset,
        metrics_output_path=settings.paths.baseline_metrics,
        answers_output_path=settings.paths.baseline_answers,
    )
    quality = run_data_quality_checks(
        clean_df, settings, report_name="baseline_quality"
    )
    freshness = build_freshness_report(
        clean_df, settings, settings.paths.freshness_report
    )

    source_summary = {
        "source_api": settings.source_api,
        "source_query": settings.source_query,
        "source_filter": settings.source_filter,
        "source_refreshed": source_refreshed,
        "raw_records": len(records),
        "source_provenance": str(
            settings.paths.raw_provenance_json.relative_to(settings.paths.project_dir)
        ).replace("\\", "/"),
        "clean_records": len(clean_df),
        "test_samples": len(test_set),
        "embedding_model": settings.embedding_model,
        "embedding_dimensions": 384,
        "chroma_collection": index.collection_name,
        "run_at_utc": run_date.isoformat(),
    }
    generate_phase1_report(
        settings.paths.baseline_report,
        source_summary=source_summary,
        metrics=evaluation.summary,
        quality=quality,
        freshness=freshness,
    )

    if not quality["success"] or not freshness["is_fresh"]:
        raise RuntimeError(
            "Baseline evidence was written, but one or more data-quality gates failed."
        )
    print(
        "Baseline complete: "
        f"{len(clean_df)} clean papers, {len(test_set)} frozen questions, "
        f"retrieval_hit_rate={evaluation.summary['retrieval_hit_rate']:.4f}, "
        f"mean_token_f1={evaluation.summary['mean_token_f1']:.4f}, "
        f"quality={quality['status']}, freshness={freshness['status']}."
    )
