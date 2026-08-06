from __future__ import annotations

import html
import re
from datetime import UTC, datetime
from typing import Any

import pandas as pd

from core.utils import normalize_whitespace
from ingestion.crossref import PaperRecord

MIN_SUMMARY_CHARS = 100
CLEAN_COLUMNS = [
    "paper_id",
    "title",
    "summary",
    "authors",
    "categories",
    "primary_category",
    "authors_joined",
    "categories_joined",
    "published",
    "updated",
    "age_days",
    "summary_chars",
    "text_for_embedding",
    "abs_url",
    "pdf_url",
    "comment",
]


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    # Unescape first so encoded markup such as &lt;jats:p&gt; is removed too.
    text = html.unescape(str(value))
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.DOTALL)
    text = re.sub(r"<[^>]*>", " ", text)
    return normalize_whitespace(html.unescape(text))


def _author_name(value: Any) -> str:
    if isinstance(value, dict):
        name = value.get("name")
        if name:
            return _clean_text(name)
        return _clean_text(
            " ".join(str(value.get(key, "")) for key in ("given", "family"))
        )
    return _clean_text(value)


def _clean_list(value: Any, *, authors: bool = False) -> list[str]:
    if value is None:
        return []
    values = value if isinstance(value, (list, tuple, set)) else [value]
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in values:
        text = _author_name(item) if authors else _clean_text(item)
        key = text.casefold()
        if text and key not in seen:
            cleaned.append(text)
            seen.add(key)
    return cleaned


def _iso_date(value: Any) -> tuple[str, pd.Timestamp | None]:
    if value is None or not str(value).strip():
        return "", None
    parsed = pd.to_datetime(value, errors="coerce", utc=True)
    if pd.isna(parsed):
        return "", None
    timestamp = pd.Timestamp(parsed)
    return timestamp.date().isoformat(), timestamp


def build_clean_dataframe(
    records: list[PaperRecord], run_date: datetime
) -> pd.DataFrame:
    """Normalize raw records into the stable schema consumed by retrieval."""
    if run_date.tzinfo is None:
        run_date = run_date.replace(tzinfo=UTC)
    run_day = run_date.astimezone(UTC).date()

    rows: list[dict[str, Any]] = []
    for record in records:
        title = _clean_text(record.title)
        summary = _clean_text(record.summary)
        if not title or len(summary) < MIN_SUMMARY_CHARS:
            continue

        paper_id = _clean_text(record.paper_id)
        if not paper_id:
            continue
        authors = _clean_list(record.authors, authors=True)
        categories = _clean_list(record.categories)
        primary_category = _clean_text(record.primary_category)
        if not primary_category and categories:
            primary_category = categories[0]

        published, published_timestamp = _iso_date(record.published)
        updated, _ = _iso_date(record.updated)
        age_days = (
            (run_day - published_timestamp.date()).days
            if published_timestamp is not None
            else None
        )
        authors_joined = ", ".join(authors)
        categories_joined = ", ".join(categories)

        rows.append(
            {
                "paper_id": paper_id,
                "title": title,
                "summary": summary,
                "authors": authors,
                "categories": categories,
                "primary_category": primary_category,
                "authors_joined": authors_joined,
                "categories_joined": categories_joined,
                "published": published,
                "updated": updated,
                "age_days": age_days,
                "summary_chars": len(summary),
                "text_for_embedding": (
                    f"Title: {title} | Authors: {authors_joined} | Summary: {summary}"
                ),
                "abs_url": _clean_text(record.abs_url),
                "pdf_url": _clean_text(record.pdf_url),
                "comment": _clean_text(record.comment),
            }
        )

    if not rows:
        return pd.DataFrame(columns=CLEAN_COLUMNS)

    df = pd.DataFrame(rows, columns=CLEAN_COLUMNS)
    df["_paper_id_key"] = df["paper_id"].str.casefold()
    df = df.sort_values(
        by=["published", "paper_id"],
        ascending=[False, True],
        na_position="last",
        kind="stable",
    )
    df = df.drop_duplicates(subset=["_paper_id_key"], keep="first")
    df = df.drop_duplicates(subset=["title", "summary"], keep="first")
    return df.drop(columns=["_paper_id_key"]).reset_index(drop=True)
