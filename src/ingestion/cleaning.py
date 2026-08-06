from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

import pandas as pd

from core.utils import normalize_whitespace
from ingestion.crossref import PaperRecord


OUTPUT_COLUMNS = [
    "paper_id",
    "title",
    "summary",
    "authors",
    "categories",
    "primary_category",
    "published",
    "updated",
    "age_days",
    "authors_joined",
    "categories_joined",
    "summary_chars",
    "text_for_embedding",
    "abs_url",
    "pdf_url",
    "comment",
]


def _normalize_text(value: Any) -> str:
    if value is None or (not isinstance(value, (list, dict)) and pd.isna(value)):
        return ""
    return normalize_whitespace(str(value))


def _normalize_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple, set)):
        return []

    normalized: list[str] = []
    seen: set[str] = set()
    for item in value:
        cleaned = _normalize_text(item)
        key = cleaned.casefold()
        if cleaned and key not in seen:
            normalized.append(cleaned)
            seen.add(key)
    return normalized


def _run_timestamp(run_date: datetime) -> pd.Timestamp:
    timestamp = pd.Timestamp(run_date)
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize(UTC)
    else:
        timestamp = timestamp.tz_convert(UTC)
    return timestamp.normalize()


def _embedding_text(row: pd.Series) -> str:
    parts = [f"Title: {row['title']}"]
    if row["authors_joined"]:
        parts.append(f"Authors: {row['authors_joined']}")
    if row["categories_joined"]:
        parts.append(f"Categories: {row['categories_joined']}")
    parts.append(f"Published: {row['published']}")
    parts.append(f"Summary: {row['summary']}")
    return "\n".join(parts)


def build_clean_dataframe(records: list[PaperRecord], run_date: datetime) -> pd.DataFrame:
    """Chuẩn hóa raw records thành dataframe ổn định để index và đánh giá."""
    if not records:
        raise ValueError("Cần ít nhất một raw record để tạo cleaned dataframe.")

    df = pd.DataFrame(asdict(record) for record in records)
    required_raw_columns = {"paper_id", "title", "summary", "authors", "categories", "published"}
    missing = required_raw_columns.difference(df.columns)
    if missing:
        raise ValueError(f"Raw records thiếu các trường bắt buộc: {sorted(missing)}")

    text_columns = [
        "paper_id",
        "title",
        "summary",
        "primary_category",
        "published",
        "updated",
        "abs_url",
        "pdf_url",
        "comment",
    ]
    for column in text_columns:
        if column not in df:
            df[column] = ""
        df[column] = df[column].map(_normalize_text)

    df["paper_id"] = df["paper_id"].str.lower()
    df["authors"] = df["authors"].map(_normalize_list)
    df["categories"] = df["categories"].map(_normalize_list)
    df["primary_category"] = df.apply(
        lambda row: row["primary_category"] or (row["categories"][0] if row["categories"] else ""),
        axis=1,
    )

    published_dates = pd.to_datetime(df["published"], errors="coerce", utc=True)
    updated_dates = pd.to_datetime(df["updated"], errors="coerce", utc=True)

    valid_rows = (
        df["paper_id"].ne("")
        & df["title"].ne("")
        & df["summary"].ne("")
        & published_dates.notna()
    )
    df = df.loc[valid_rows].copy()
    published_dates = published_dates.loc[valid_rows]
    updated_dates = updated_dates.loc[valid_rows]

    if df.empty:
        raise ValueError("Không còn record hợp lệ sau bước cleaning.")

    df["published"] = published_dates.dt.strftime("%Y-%m-%d")
    df["updated"] = updated_dates.dt.strftime("%Y-%m-%d").fillna("")
    df["age_days"] = (_run_timestamp(run_date) - published_dates.dt.normalize()).dt.days.astype("int64")
    df["authors_joined"] = df["authors"].map(lambda values: ", ".join(values))
    df["categories_joined"] = df["categories"].map(lambda values: ", ".join(values))
    df["summary_chars"] = df["summary"].str.len().astype("int64")
    df["text_for_embedding"] = df.apply(_embedding_text, axis=1)

    df = (
        df.drop_duplicates(subset=["paper_id"], keep="first")
        .sort_values(["published", "paper_id"], ascending=[False, True], kind="stable")
        .reset_index(drop=True)
    )
    return df[OUTPUT_COLUMNS]
