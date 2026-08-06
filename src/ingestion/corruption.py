from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from core.utils import now_utc, write_json


NOISE_MARKER = "[CORRUPTED-NOISE]"


def _ordered_targets(df: pd.DataFrame, target_doc_ids: Iterable[str] | None) -> list[str]:
    """Return deterministic targets, prioritising frozen ground-truth documents."""
    available = {str(value).casefold(): str(value) for value in df["paper_id"]}
    requested = list(target_doc_ids or [])
    targets: list[str] = []
    seen: set[str] = set()

    if requested:
        for value in requested:
            key = str(value).casefold()
            if key in available and key not in seen:
                targets.append(available[key])
                seen.add(key)
    else:
        targets = sorted(available.values(), key=str.casefold)[:3]

    if len(targets) < 3:
        raise ValueError("Controlled corruption requires at least 3 target documents in the dataframe.")
    return targets


def _embedding_text(row: pd.Series) -> str:
    return (
        f"Title: {row.get('title', '')} | Authors: {row.get('authors_joined', '')} | "
        f"Summary: {row.get('summary', '')}"
    )


def _age_days_for_year_2000(today: date) -> int:
    return (today - date(2000, 1, 1)).days


def corrupt_clean_dataframe(
    df: pd.DataFrame,
    output_log_path: str | Path,
    target_doc_ids: Iterable[str] | None = None,
    run_date: datetime | None = None,
) -> pd.DataFrame:
    """Apply deterministic corruptions that overlap frozen evaluation documents."""
    required = {
        "paper_id",
        "title",
        "summary",
        "authors_joined",
        "published",
        "age_days",
        "text_for_embedding",
    }
    missing = sorted(required.difference(df.columns))
    if missing:
        raise ValueError(f"Clean dataframe is missing corruption columns: {', '.join(missing)}")
    if df.empty:
        raise ValueError("Cannot corrupt an empty dataframe.")

    corrupted = df.copy(deep=True).reset_index(drop=True)
    targets = _ordered_targets(corrupted, target_doc_ids)
    dropped_id, damaged_id, noisy_id = targets[:3]
    effective_run_date = run_date or datetime.now(UTC)
    if effective_run_date.tzinfo is None:
        effective_run_date = effective_run_date.replace(tzinfo=UTC)
    today = effective_run_date.astimezone(UTC).date()
    scenarios: list[dict[str, Any]] = []

    # Scenario 1: remove content from a frozen ground-truth record.
    damaged_mask = corrupted["paper_id"].astype(str).str.casefold() == damaged_id.casefold()
    original_summary_chars = int(corrupted.loc[damaged_mask, "summary"].astype(str).str.len().iloc[0])
    corrupted.loc[damaged_mask, "summary"] = ""
    if "summary_chars" in corrupted.columns:
        corrupted.loc[damaged_mask, "summary_chars"] = 0
    scenarios.append(
        {
            "scenario": "blank_summary",
            "paper_ids": [damaged_id],
            "rows_affected": int(damaged_mask.sum()),
            "changes": {"original_summary_chars": original_summary_chars, "new_summary_chars": 0},
        }
    )

    # Scenario 2: truncate another frozen ground-truth title (from member 4's flow).
    noisy_mask = corrupted["paper_id"].astype(str).str.casefold() == noisy_id.casefold()
    original_title = str(corrupted.loc[noisy_mask, "title"].iloc[0])
    truncated_title = original_title[: max(1, int(len(original_title) * 0.3))]
    corrupted.loc[noisy_mask, "title"] = truncated_title
    scenarios.append(
        {
            "scenario": "truncate_title",
            "paper_ids": [noisy_id],
            "rows_affected": int(noisy_mask.sum()),
            "changes": {
                "original_title_chars": len(original_title),
                "new_title_chars": len(truncated_title),
            },
        }
    )

    # Scenario 3: make a selected document stale so freshness must fail.
    original_published = str(corrupted.loc[damaged_mask, "published"].iloc[0])
    original_age_days = int(corrupted.loc[damaged_mask, "age_days"].iloc[0])
    stale_age_days = _age_days_for_year_2000(today)
    corrupted.loc[damaged_mask, "published"] = "2000-01-01"
    corrupted.loc[damaged_mask, "age_days"] = stale_age_days
    scenarios.append(
        {
            "scenario": "stale_date",
            "paper_ids": [damaged_id],
            "rows_affected": int(damaged_mask.sum()),
            "changes": {
                "published": {"before": original_published, "after": "2000-01-01"},
                "age_days": {"before": original_age_days, "after": stale_age_days},
            },
        }
    )

    # Rebuild canonical text after corrupting the title and summary.
    corrupted["text_for_embedding"] = corrupted.apply(_embedding_text, axis=1)

    # Scenario 4: inject strong unrelated noise into two evaluation documents.
    noisy_ids = [damaged_id, noisy_id]
    noise_mask = corrupted["paper_id"].astype(str).str.casefold().isin(
        {value.casefold() for value in noisy_ids}
    )
    noise_payload = (
        f" {NOISE_MARKER} lottery weather football cryptocurrency "
        "zxqv 9999 unrelated-content " * 40
    ).strip()
    original_embedding_chars = {
        str(row.paper_id): len(str(row.text_for_embedding))
        for row in corrupted.loc[noise_mask, ["paper_id", "text_for_embedding"]].itertuples(index=False)
    }
    corrupted.loc[noise_mask, "text_for_embedding"] = (
        noise_payload + " " + corrupted.loc[noise_mask, "text_for_embedding"].astype(str)
    )
    scenarios.append(
        {
            "scenario": "add_noise",
            "paper_ids": noisy_ids,
            "rows_affected": int(noise_mask.sum()),
            "changes": {
                "marker": NOISE_MARKER,
                "original_embedding_chars": original_embedding_chars,
                "noise_chars_added": len(noise_payload) + 1,
            },
        }
    )

    # Scenario 5: append a duplicate while preserving its paper_id.
    duplicate_rows = corrupted.loc[noisy_mask].copy(deep=True)
    corrupted = pd.concat([corrupted, duplicate_rows], ignore_index=True)
    scenarios.append(
        {
            "scenario": "duplicate_records",
            "paper_ids": [noisy_id],
            "rows_affected": len(duplicate_rows),
            "changes": {"id_preserved": True, "rows_appended": len(duplicate_rows)},
        }
    )

    # Scenario 6: remove a frozen ground-truth record so retrieval is affected.
    drop_mask = corrupted["paper_id"].astype(str).str.casefold() == dropped_id.casefold()
    dropped_rows = int(drop_mask.sum())
    corrupted = corrupted.loc[~drop_mask].reset_index(drop=True)
    scenarios.append(
        {
            "scenario": "drop_ground_truth_record",
            "paper_ids": [dropped_id],
            "rows_affected": dropped_rows,
            "changes": {"rows_removed": dropped_rows},
        }
    )

    requested_keys = {str(value).casefold() for value in (target_doc_ids or [])}
    changed_ids = {paper_id.casefold() for scenario in scenarios for paper_id in scenario["paper_ids"]}
    overlap_ids = sorted((requested_keys & changed_ids) if requested_keys else changed_ids)
    corruption_summary = {
        scenario["scenario"]: {
            "count": scenario["rows_affected"],
            "paper_ids": scenario["paper_ids"],
        }
        for scenario in scenarios
    }
    log = {
        "generated_at": now_utc().isoformat(),
        "strategy": "deterministic_frozen_ground_truth_overlap",
        "input_rows": len(df),
        "output_rows": len(corrupted),
        "original_record_count": len(df),
        "final_record_count": len(corrupted),
        "record_count_delta": len(corrupted) - len(df),
        "target_ground_truth_doc_ids": targets,
        "overlap_ground_truth_doc_ids": overlap_ids,
        "scenario_count": len(scenarios),
        "scenarios": scenarios,
        "corruptions": corruption_summary,
        "assertions": {
            "at_least_three_scenarios": len(scenarios) >= 3,
            "ground_truth_overlap": bool(overlap_ids),
        },
    }
    if not all(log["assertions"].values()):
        raise RuntimeError("Controlled-corruption safety assertions failed.")
    write_json(Path(output_log_path), log)
    return corrupted
