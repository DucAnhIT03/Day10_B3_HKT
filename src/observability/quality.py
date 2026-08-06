from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from core.config import Settings
from core.utils import now_utc, write_json


def _non_blank_mask(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        return pd.Series(False, index=df.index, dtype=bool)
    values = df[column]
    return values.notna() & values.astype(str).str.strip().ne("")


def _check(
    name: str,
    dimension: str,
    success: bool,
    observed: Any,
    expected: str,
) -> dict[str, Any]:
    return {
        "name": name,
        "dimension": dimension,
        "status": "PASS" if success else "FAIL",
        "success": bool(success),
        "observed": observed,
        "expected": expected,
    }


def run_data_quality_checks(
    df: pd.DataFrame, settings: Settings, report_name: str
) -> dict[str, Any]:
    """Run deterministic completeness, uniqueness, validity, and freshness checks."""
    total_rows = len(df)
    checks: list[dict[str, Any]] = []
    checks.append(_check("row_count", "volume", total_rows > 0, total_rows, "> 0"))

    for column in ("paper_id", "title", "summary", "text_for_embedding", "published"):
        complete_rows = int(_non_blank_mask(df, column).sum())
        checks.append(
            _check(
                f"{column}_completeness",
                "completeness",
                complete_rows == total_rows and total_rows > 0,
                {"complete_rows": complete_rows, "total_rows": total_rows},
                "100% non-blank",
            )
        )

    paper_ids = (
        df.loc[_non_blank_mask(df, "paper_id"), "paper_id"].astype(str).str.casefold()
    )
    duplicate_ids = int(paper_ids.duplicated().sum())
    checks.append(
        _check(
            "paper_id_uniqueness",
            "uniqueness",
            duplicate_ids == 0 and len(paper_ids) == total_rows and total_rows > 0,
            {"duplicate_rows": duplicate_ids, "total_rows": total_rows},
            "0 duplicates",
        )
    )

    if "summary" in df.columns:
        summary_lengths = df["summary"].fillna("").astype(str).str.strip().str.len()
    else:
        summary_lengths = pd.Series(0, index=df.index, dtype=int)
    short_summaries = int((summary_lengths < 100).sum())
    checks.append(
        _check(
            "summary_min_length",
            "validity",
            short_summaries == 0 and total_rows > 0,
            {
                "short_rows": short_summaries,
                "minimum_chars": int(summary_lengths.min()) if total_rows else 0,
            },
            ">= 100 characters",
        )
    )

    if "age_days" in df.columns:
        ages = pd.to_numeric(df["age_days"], errors="coerce")
    else:
        ages = pd.Series(float("nan"), index=df.index)
    missing_ages = int(ages.isna().sum())
    stale_rows = int((ages > settings.freshness_threshold_days).sum())
    checks.append(
        _check(
            "publication_freshness",
            "freshness",
            total_rows > 0 and missing_ages == 0 and stale_rows == 0,
            {
                "missing_age_rows": missing_ages,
                "stale_rows": stale_rows,
                "maximum_age_days": int(ages.max()) if ages.notna().any() else None,
            },
            f"all age_days <= {settings.freshness_threshold_days}",
        )
    )

    success = all(item["success"] for item in checks)
    payload = {
        "report_name": report_name,
        "generated_at": now_utc().isoformat(),
        "total_rows": total_rows,
        "status": "PASS" if success else "FAIL",
        "success": success,
        "checks": checks,
    }
    safe_name = (
        re.sub(r"[^a-zA-Z0-9_.-]+", "_", Path(str(report_name)).stem) or "quality"
    )
    write_json(settings.paths.quality_dir / f"{safe_name}.json", payload)
    return payload


def build_freshness_report(
    df: pd.DataFrame, settings: Settings, report_path
) -> dict[str, Any]:
    """Summarize publication-date coverage and threshold-based freshness."""
    total_rows = len(df)
    published = (
        pd.to_datetime(df["published"], errors="coerce", utc=True)
        if "published" in df.columns
        else pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns, UTC]")
    )
    ages = (
        pd.to_numeric(df["age_days"], errors="coerce")
        if "age_days" in df.columns
        else pd.Series(float("nan"), index=df.index)
    )
    missing_published_rows = int(published.isna().sum())
    stale_rows = int((ages > settings.freshness_threshold_days).sum())
    is_fresh = (
        total_rows > 0
        and missing_published_rows == 0
        and ages.notna().all()
        and stale_rows == 0
    )

    payload = {
        "generated_at": now_utc().isoformat(),
        "freshness_threshold_days": settings.freshness_threshold_days,
        "latest_published": published.max().date().isoformat()
        if published.notna().any()
        else None,
        "oldest_published": published.min().date().isoformat()
        if published.notna().any()
        else None,
        "maximum_age_days": int(ages.max()) if ages.notna().any() else None,
        "missing_published_rows": missing_published_rows,
        "stale_rows": stale_rows,
        "total_rows": total_rows,
        "is_fresh": bool(is_fresh),
        "status": "PASS" if is_fresh else "FAIL",
    }
    write_json(Path(report_path), payload)
    return payload
