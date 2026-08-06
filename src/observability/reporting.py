from __future__ import annotations

import json
from typing import Any

from core.utils import write_text


def _display(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value).replace("|", "\\|").replace("\n", " ")


def generate_phase1_report(
    report_path,
    source_summary: dict[str, Any],
    metrics: dict[str, Any],
    quality: dict[str, Any],
    freshness: dict[str, Any],
) -> None:
    """Write a self-contained baseline evidence report from persisted results."""
    lines = [
        "# Phase 1 Baseline Report",
        "",
        "## Source and corpus",
        "",
        "| Field | Value |",
        "| --- | --- |",
    ]
    lines.extend(f"| {_display(key)} | {_display(value)} |" for key, value in source_summary.items())

    lines.extend(
        [
            "",
            "## RAG evaluation",
            "",
            "| Metric | Value |",
            "| --- | ---: |",
        ]
    )
    for key in (
        "samples",
        "retrieval_hit_rate",
        "mean_token_f1",
        "judge_accuracy",
        "mean_judge_score",
        "judge_mode",
        "ragas",
    ):
        if key in metrics:
            lines.append(f"| {_display(key)} | {_display(metrics[key])} |")

    lines.extend(
        [
            "",
            "## Metric interpretation",
            "",
            (
                "- **Retrieval hit rate** measures the retrieval/vector-search component: a question is a "
                "hit when at least one expected `ground_truth_doc_ids` value appears in the top-k "
                "documents returned by ChromaDB. It does not, by itself, prove that the final answer is correct."
            ),
            (
                "- **Token F1** measures lexical overlap between the generated answer and the frozen ground "
                "truth. Even when retrieval finds the correct paper, an LLM may paraphrase, add context, omit "
                "words, or use different word forms, so a semantically correct answer can score below 1.0."
            ),
            (
                "- A Token F1 of 1.0 is possible only when the compared token content matches exactly. "
                "If this baseline reaches 1.0 in heuristic-fallback mode, it reflects deterministic extraction "
                "from the source text and should not be assumed for free-form LLM answers."
            ),
        ]
    )

    lines.extend(
        [
            "",
            "## Data quality",
            "",
            f"Overall status: **{_display(quality.get('status', 'UNKNOWN'))}**",
            "",
            "| Check | Dimension | Status | Observed | Expected |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for check in quality.get("checks", []):
        lines.append(
            "| {name} | {dimension} | {status} | {observed} | {expected} |".format(
                name=_display(check.get("name", "")),
                dimension=_display(check.get("dimension", "")),
                status=_display(check.get("status", "")),
                observed=_display(check.get("observed", "")),
                expected=_display(check.get("expected", "")),
            )
        )

    lines.extend(
        [
            "",
            "## Freshness",
            "",
            f"Overall status: **{_display(freshness.get('status', 'UNKNOWN'))}**",
            "",
            "| Field | Value |",
            "| --- | --- |",
        ]
    )
    lines.extend(f"| {_display(key)} | {_display(value)} |" for key, value in freshness.items())
    lines.extend(
        [
            "",
            "## Baseline conclusion",
            "",
            (
                "The clean corpus passed all configured quality and freshness gates and is the "
                "reference state for subsequent corruption and repair experiments."
                if quality.get("success") and freshness.get("is_fresh")
                else "One or more baseline gates failed; inspect the evidence above before comparison."
            ),
            "",
        ]
    )
    write_text(report_path, "\n".join(lines))


def generate_corruption_report(
    report_path,
    baseline_metrics: dict[str, Any],
    corrupted_metrics: dict[str, Any],
    repaired_metrics: dict[str, Any],
    corrupted_quality: dict[str, Any],
    repaired_quality: dict[str, Any],
    corrupted_freshness: dict[str, Any],
    repaired_freshness: dict[str, Any],
    baseline_quality: dict[str, Any] | None = None,
    baseline_freshness: dict[str, Any] | None = None,
) -> None:
    """Write the three-state RAG and observability comparison report."""
    baseline_quality = baseline_quality or {"status": "UNKNOWN", "checks": []}
    baseline_freshness = baseline_freshness or {"status": "UNKNOWN"}

    def failed_checks(payload: dict[str, Any]) -> str:
        names = [check["name"] for check in payload.get("checks", []) if not check.get("success")]
        return ", ".join(names) if names else "None"

    metric_rows = [
        "samples",
        "retrieval_hit_rate",
        "mean_token_f1",
        "judge_accuracy",
        "mean_judge_score",
        "judge_mode",
    ]
    lines = [
        "# Corruption, Repair, and Recovery Report",
        "",
        "## RAG metrics comparison",
        "",
        "| Metric | Baseline | Corrupted | Repaired |",
        "| --- | ---: | ---: | ---: |",
    ]
    for metric in metric_rows:
        lines.append(
            f"| {_display(metric)} | {_display(baseline_metrics.get(metric, 'N/A'))} | "
            f"{_display(corrupted_metrics.get(metric, 'N/A'))} | "
            f"{_display(repaired_metrics.get(metric, 'N/A'))} |"
        )

    lines.extend(
        [
            "",
            "## Observability comparison",
            "",
            "| Signal | Baseline | Corrupted | Repaired |",
            "| --- | --- | --- | --- |",
            (
                f"| Quality status | {_display(baseline_quality.get('status', 'UNKNOWN'))} | "
                f"{_display(corrupted_quality.get('status', 'UNKNOWN'))} | "
                f"{_display(repaired_quality.get('status', 'UNKNOWN'))} |"
            ),
            (
                f"| Failed quality checks | {_display(failed_checks(baseline_quality))} | "
                f"{_display(failed_checks(corrupted_quality))} | "
                f"{_display(failed_checks(repaired_quality))} |"
            ),
            (
                f"| Freshness status | {_display(baseline_freshness.get('status', 'UNKNOWN'))} | "
                f"{_display(corrupted_freshness.get('status', 'UNKNOWN'))} | "
                f"{_display(repaired_freshness.get('status', 'UNKNOWN'))} |"
            ),
            (
                f"| Stale rows | {_display(baseline_freshness.get('stale_rows', 'N/A'))} | "
                f"{_display(corrupted_freshness.get('stale_rows', 'N/A'))} | "
                f"{_display(repaired_freshness.get('stale_rows', 'N/A'))} |"
            ),
            (
                f"| Maximum age (days) | {_display(baseline_freshness.get('maximum_age_days', 'N/A'))} | "
                f"{_display(corrupted_freshness.get('maximum_age_days', 'N/A'))} | "
                f"{_display(repaired_freshness.get('maximum_age_days', 'N/A'))} |"
            ),
            "",
            "## Impact and recovery",
            "",
        ]
    )
    retrieval_drop = baseline_metrics.get("retrieval_hit_rate", 0.0) - corrupted_metrics.get(
        "retrieval_hit_rate", 0.0
    )
    retrieval_recovery = repaired_metrics.get("retrieval_hit_rate", 0.0) - corrupted_metrics.get(
        "retrieval_hit_rate", 0.0
    )
    token_drop = baseline_metrics.get("mean_token_f1", 0.0) - corrupted_metrics.get(
        "mean_token_f1", 0.0
    )
    lines.extend(
        [
            f"- Retrieval hit rate dropped by **{retrieval_drop:.4f}** after corruption.",
            f"- Mean token F1 dropped by **{token_drop:.4f}** after corruption.",
            f"- Repair recovered **{retrieval_recovery:.4f}** retrieval-hit-rate points.",
            (
                "- Repair restored the baseline RAG metrics and all observability gates."
                if repaired_metrics.get("retrieval_hit_rate") == baseline_metrics.get("retrieval_hit_rate")
                and repaired_metrics.get("mean_token_f1") == baseline_metrics.get("mean_token_f1")
                and repaired_quality.get("success")
                and repaired_freshness.get("is_fresh")
                else "- Repair did not fully restore every baseline signal; inspect the artifacts."
            ),
            "",
            "## Corruption interpretation",
            "",
            (
                "Dropping a document referenced by the frozen `ground_truth_doc_ids` has the strongest direct "
                "retrieval impact because the relevant paper no longer exists in the candidate corpus, so no "
                "embedding or ranking improvement can return it. Noise can lower semantic rank, while blank "
                "fields, stale dates, and duplicates primarily damage answer quality or observability signals."
            ),
            "",
            "## Why repair uses the raw snapshot",
            "",
            (
                "Repair must rebuild from the persisted raw snapshot instead of fetching Crossref again. The "
                "snapshot is the immutable, auditable source used by the baseline, so it isolates corruption as "
                "the experiment's only changed variable. A live API can add, remove, or update records and can "
                "also be unavailable or rate-limited; using it would make any apparent recovery non-reproducible "
                "and impossible to attribute solely to the repair logic."
            ),
            "",
        ]
    )
    write_text(report_path, "\n".join(lines))
