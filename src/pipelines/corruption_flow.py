from __future__ import annotations

from datetime import UTC, datetime
import json
from pathlib import Path

import pandas as pd

from core.config import load_settings
from core.utils import read_json, write_csv, write_json
from evaluation.metrics import evaluate_pipeline
from evaluation.testset import load_frozen_test_set
from ingestion.cleaning import build_clean_dataframe
from ingestion.corruption import corrupt_clean_dataframe
from ingestion.crossref import load_raw_records
from observability.quality import build_freshness_report, run_data_quality_checks
from observability.reporting import generate_corruption_report
from retrieval.index import LocalEmbeddingIndex


def _json_records(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.to_json(orient="records", date_format="iso"))


def _require_artifacts(paths: list[Path]) -> None:
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise FileNotFoundError(
            "Checkpoint C4 requires a completed C3 baseline. Missing: " + ", ".join(missing)
        )


def _frozen_ground_truth_ids(test_set: list[dict]) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    for item in test_set:
        for value in item.get("ground_truth_doc_ids", []):
            paper_id = str(value)
            if paper_id.casefold() not in seen:
                ordered.append(paper_id)
                seen.add(paper_id.casefold())
    return ordered


def main() -> None:
    """Run deterministic corruption, raw-snapshot repair, and three-state comparison."""
    settings = load_settings()
    baseline_quality_path = settings.paths.quality_dir / "baseline_quality.json"
    _require_artifacts(
        [
            settings.paths.clean_json,
            settings.paths.raw_records_json,
            settings.paths.eval_testset,
            settings.paths.baseline_metrics,
            baseline_quality_path,
            settings.paths.freshness_report,
        ]
    )

    baseline_df = pd.DataFrame(read_json(settings.paths.clean_json))
    baseline_metrics = read_json(settings.paths.baseline_metrics)
    baseline_quality = read_json(baseline_quality_path)
    baseline_freshness = read_json(settings.paths.freshness_report)
    baseline_doc_ids = set(baseline_df["paper_id"].astype(str))
    test_set = load_frozen_test_set(
        settings.paths.eval_testset,
        baseline_doc_ids,
        corpus_name="Baseline corpus",
    )
    target_doc_ids = _frozen_ground_truth_ids(test_set)

    corrupted_df = corrupt_clean_dataframe(
        baseline_df,
        settings.paths.corruption_log,
        target_doc_ids=target_doc_ids,
        run_date=datetime.now(UTC),
    )
    write_csv(corrupted_df, settings.paths.corrupted_clean_csv)
    write_json(settings.paths.corrupted_clean_json, _json_records(corrupted_df))

    # Re-read the requested CSV artifact so evaluation exercises the persisted corrupted state.
    corrupted_df = pd.read_csv(settings.paths.corrupted_clean_csv, keep_default_na=False)
    corrupted_index = LocalEmbeddingIndex.build(
        corrupted_df,
        settings,
        settings.paths.corrupted_embeddings_json,
    )
    corrupted_evaluation = evaluate_pipeline(
        settings,
        corrupted_index,
        settings.paths.eval_testset,
        settings.paths.corrupted_metrics,
        settings.paths.corrupted_answers,
    )
    corrupted_quality = run_data_quality_checks(
        corrupted_df,
        settings,
        report_name="corrupted_quality",
    )
    corrupted_freshness = build_freshness_report(
        corrupted_df,
        settings,
        settings.paths.corrupted_freshness_report,
    )

    # Repair is intentionally based on the immutable C2 snapshot, never the current API state.
    raw_records = load_raw_records(settings.paths.raw_records_json)
    repaired_df = build_clean_dataframe(raw_records, run_date=datetime.now(UTC))
    load_frozen_test_set(
        settings.paths.eval_testset,
        set(repaired_df["paper_id"].astype(str)),
        corpus_name="Repaired corpus",
    )
    write_csv(repaired_df, settings.paths.repaired_clean_csv)
    write_json(settings.paths.repaired_clean_json, _json_records(repaired_df))
    repaired_index = LocalEmbeddingIndex.build(
        repaired_df,
        settings,
        settings.paths.repaired_embeddings_json,
    )
    repaired_evaluation = evaluate_pipeline(
        settings,
        repaired_index,
        settings.paths.eval_testset,
        settings.paths.repaired_metrics,
        settings.paths.repaired_answers,
    )
    repaired_quality = run_data_quality_checks(
        repaired_df,
        settings,
        report_name="repaired_quality",
    )
    repaired_freshness = build_freshness_report(
        repaired_df,
        settings,
        settings.paths.repaired_freshness_report,
    )

    generate_corruption_report(
        settings.paths.comparison_report,
        baseline_metrics,
        corrupted_evaluation.summary,
        repaired_evaluation.summary,
        corrupted_quality,
        repaired_quality,
        corrupted_freshness,
        repaired_freshness,
        baseline_quality=baseline_quality,
        baseline_freshness=baseline_freshness,
    )

    if corrupted_quality["success"] or corrupted_freshness["is_fresh"]:
        raise RuntimeError("Controlled corruption did not trigger the required observability failures.")
    if not repaired_quality["success"] or not repaired_freshness["is_fresh"]:
        raise RuntimeError("Raw-snapshot repair did not restore all observability gates.")
    print(
        "Corruption flow complete: "
        f"retrieval_hit_rate {baseline_metrics['retrieval_hit_rate']:.4f} -> "
        f"{corrupted_evaluation.summary['retrieval_hit_rate']:.4f} -> "
        f"{repaired_evaluation.summary['retrieval_hit_rate']:.4f}; "
        f"mean_token_f1 {baseline_metrics['mean_token_f1']:.4f} -> "
        f"{corrupted_evaluation.summary['mean_token_f1']:.4f} -> "
        f"{repaired_evaluation.summary['mean_token_f1']:.4f}; "
        f"quality {baseline_quality['status']} -> {corrupted_quality['status']} -> "
        f"{repaired_quality['status']}."
    )
