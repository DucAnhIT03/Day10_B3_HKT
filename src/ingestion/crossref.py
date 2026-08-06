from __future__ import annotations

import hashlib
import html
import json
import re
import time
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import requests

from core.config import Settings
from core.utils import ensure_parent, normalize_whitespace, read_json, write_json

CROSSREF_WORKS_URL = "https://api.crossref.org/works"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 5
REQUEST_TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class PaperRecord:
    paper_id: str
    title: str
    summary: str
    authors: list[str]
    categories: list[str]
    primary_category: str
    published: str
    updated: str
    abs_url: str
    pdf_url: str
    comment: str


def _as_text(value: Any) -> str:
    """Return Crossref scalar/list values as one normalized string."""
    if value is None:
        return ""
    if isinstance(value, str):
        return normalize_whitespace(value)
    if isinstance(value, (list, tuple)):
        return normalize_whitespace(
            " ".join(_as_text(item) for item in value if item is not None)
        )
    return normalize_whitespace(str(value))


def _has_visible_text(value: str) -> bool:
    without_markup = re.sub(r"<[^>]*>", " ", html.unescape(value))
    return bool(normalize_whitespace(without_markup))


def _format_crossref_date(value: Any) -> str:
    """Convert either Crossref date-parts or date-time to an ISO date."""
    if not isinstance(value, dict):
        return ""

    date_parts = value.get("date-parts")
    if isinstance(date_parts, list) and date_parts and isinstance(date_parts[0], list):
        parts = date_parts[0]
        try:
            year = int(parts[0])
            month = int(parts[1]) if len(parts) > 1 else 1
            day = int(parts[2]) if len(parts) > 2 else 1
            return date(year, month, day).isoformat()
        except (IndexError, TypeError, ValueError):
            return ""

    date_time = _as_text(value.get("date-time"))
    if not date_time:
        return ""
    try:
        return (
            datetime.fromisoformat(date_time.replace("Z", "+00:00")).date().isoformat()
        )
    except ValueError:
        match = re.match(r"^(\d{4}-\d{2}-\d{2})", date_time)
        return match.group(1) if match else ""


def _first_date(item: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = _format_crossref_date(item.get(key))
        if value:
            return value
    return ""


def _parse_authors(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []

    authors: list[str] = []
    for author in value:
        if isinstance(author, dict):
            name = _as_text(author.get("name"))
            if not name:
                name = _as_text([author.get("given"), author.get("family")])
        else:
            name = _as_text(author)
        if name and name.casefold() not in {
            existing.casefold() for existing in authors
        }:
            authors.append(name)
    return authors


def _find_pdf_url(item: dict[str, Any]) -> str:
    links = item.get("link", [])
    if not isinstance(links, list):
        return ""
    for link in links:
        if not isinstance(link, dict):
            continue
        url = _as_text(link.get("URL"))
        content_type = _as_text(link.get("content-type")).lower()
        if url and (content_type == "application/pdf" or url.lower().endswith(".pdf")):
            return url
    return ""


def parse_crossref_payload(payload: dict) -> list[PaperRecord]:
    """Parse a Crossref API payload into flat, audit-friendly paper records."""
    if not isinstance(payload, dict):
        raise ValueError("Crossref payload must be a JSON object.")
    message = payload.get("message", {})
    items = message.get("items", []) if isinstance(message, dict) else []
    if not isinstance(items, list):
        raise ValueError("Crossref payload message.items must be a list.")

    records: list[PaperRecord] = []
    seen_ids: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue

        title = _as_text(item.get("title"))
        abstract = _as_text(item.get("abstract"))
        description = _as_text(item.get("description"))
        summary = abstract if _has_visible_text(abstract) else description
        # Filtering happens before cleaning, but markup-only fields still count as empty.
        if not _has_visible_text(title) or not _has_visible_text(summary):
            continue

        doi = _as_text(item.get("DOI")).lower()
        abs_url = _as_text(item.get("URL"))
        if not abs_url:
            resource = item.get("resource")
            if isinstance(resource, dict) and isinstance(resource.get("primary"), dict):
                abs_url = _as_text(resource["primary"].get("URL"))
        paper_id = doi or abs_url
        if not paper_id or paper_id.casefold() in seen_ids:
            continue
        seen_ids.add(paper_id.casefold())

        categories_value = item.get("subject", [])
        if isinstance(categories_value, str):
            categories_value = [categories_value]
        categories = []
        if isinstance(categories_value, list):
            for category in categories_value:
                text = _as_text(category)
                if text and text.casefold() not in {
                    existing.casefold() for existing in categories
                }:
                    categories.append(text)

        records.append(
            PaperRecord(
                paper_id=paper_id,
                title=title,
                summary=summary,
                authors=_parse_authors(item.get("author", [])),
                categories=categories,
                primary_category=categories[0] if categories else "",
                published=_first_date(
                    item,
                    (
                        "published-print",
                        "published-online",
                        "published",
                        "issued",
                        "created",
                    ),
                ),
                updated=_first_date(item, ("indexed", "deposited", "created")),
                abs_url=abs_url,
                pdf_url=_find_pdf_url(item),
                comment=_as_text(item.get("publisher")),
            )
        )
    return records


def _retry_delay_seconds(response: requests.Response, attempt: int) -> float:
    retry_after = response.headers.get("Retry-After", "").strip()
    try:
        return min(60.0, max(0.0, float(retry_after)))
    except ValueError:
        return min(30.0, float(2 ** (attempt - 1)))


def fetch_source_records(settings: Settings) -> list[PaperRecord]:
    """Fetch Crossref works, preserving both the original body and parsed records."""
    if settings.max_results < 1:
        raise ValueError("settings.max_results must be at least 1.")

    params: dict[str, Any] = {
        "query": settings.source_query,
        "rows": settings.max_results,
    }
    if settings.source_filter.strip():
        params["filter"] = settings.source_filter
    headers = {
        "Accept": "application/json",
        "User-Agent": "day10-data-observability-lab/0.1 (Crossref educational client)",
    }

    response: requests.Response | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = requests.get(
                CROSSREF_WORKS_URL,
                params=params,
                headers=headers,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
        except requests.RequestException:
            if attempt == MAX_ATTEMPTS:
                raise
            time.sleep(min(30.0, float(2 ** (attempt - 1))))
            continue

        if response.status_code not in RETRYABLE_STATUS_CODES:
            break
        if attempt == MAX_ATTEMPTS:
            response.raise_for_status()
        time.sleep(_retry_delay_seconds(response, attempt))

    if response is None:
        raise RuntimeError("Crossref request did not produce a response.")
    response.raise_for_status()

    # Write the decoded HTTP entity body byte-for-byte before parsing it.
    ensure_parent(settings.paths.raw_api_response)
    settings.paths.raw_api_response.write_bytes(response.content)
    try:
        payload = response.json()
    except (requests.JSONDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ValueError("Crossref returned a non-JSON response.") from exc

    records = parse_crossref_payload(payload)
    write_json(settings.paths.raw_records_json, [asdict(record) for record in records])
    raw_items = payload.get("message", {}).get("items", [])
    write_json(
        settings.paths.raw_provenance_json,
        {
            "schema_version": 1,
            "data_classification": "observed_real_source_data",
            "source": "Crossref REST API",
            "endpoint": CROSSREF_WORKS_URL,
            "request_url": response.url,
            "query": settings.source_query,
            "filter": settings.source_filter,
            "requested_rows": settings.max_results,
            "retrieved_at_utc": datetime.now(UTC).isoformat(),
            "http_status": response.status_code,
            "http_response_date": response.headers.get("Date", ""),
            "content_type": response.headers.get("Content-Type", ""),
            "crossref_status": payload.get("status", ""),
            "crossref_message_type": payload.get("message-type", ""),
            "raw_item_count": len(raw_items) if isinstance(raw_items, list) else 0,
            "parsed_record_count": len(records),
            "raw_response_path": str(
                settings.paths.raw_api_response.relative_to(settings.paths.project_dir)
            ).replace("\\", "/"),
            "raw_response_sha256": hashlib.sha256(response.content).hexdigest(),
            "parsed_records_path": str(
                settings.paths.raw_records_json.relative_to(settings.paths.project_dir)
            ).replace("\\", "/"),
            "parsed_records_sha256": hashlib.sha256(
                settings.paths.raw_records_json.read_bytes()
            ).hexdigest(),
        },
    )
    return records


def load_raw_records(path: Path) -> list[PaperRecord]:
    """Load a parsed-record snapshot and map each item back to ``PaperRecord``."""
    payload = read_json(path)
    if isinstance(payload, dict):
        payload = payload.get("records")
    if not isinstance(payload, list):
        raise ValueError(f"Raw records file must contain a JSON list: {path}")

    records: list[PaperRecord] = []
    for index, item in enumerate(payload):
        if not isinstance(item, dict):
            raise ValueError(f"Raw record at index {index} is not a JSON object.")
        authors = item.get("authors")
        categories = item.get("categories")
        authors = authors if isinstance(authors, list) else []
        categories = categories if isinstance(categories, list) else []
        records.append(
            PaperRecord(
                paper_id=_as_text(item.get("paper_id")),
                title=_as_text(item.get("title")),
                summary=_as_text(item.get("summary")),
                authors=[_as_text(value) for value in authors if _as_text(value)],
                categories=[_as_text(value) for value in categories if _as_text(value)],
                primary_category=_as_text(item.get("primary_category")),
                published=_as_text(item.get("published")),
                updated=_as_text(item.get("updated")),
                abs_url=_as_text(item.get("abs_url")),
                pdf_url=_as_text(item.get("pdf_url")),
                comment=_as_text(item.get("comment")),
            )
        )
    return records
