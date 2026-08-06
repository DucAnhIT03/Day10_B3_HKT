from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from datetime import date
from html import unescape
from pathlib import Path
from typing import Any

import requests

from core.config import Settings


CROSSREF_API_URL = "https://api.crossref.org/works"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_RETRIES = 5
REQUEST_TIMEOUT_SECONDS = 30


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


def _clean_text(value: Any) -> str:
    """Loại bỏ HTML/XML tags và chuẩn hóa khoảng trắng."""
    if value is None:
        return ""

    if isinstance(value, list):
        value = " ".join(str(item) for item in value if item is not None)

    text = unescape(str(value))
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    return text


def _first_title(item: dict[str, Any]) -> str:
    raw_title = item.get("title")

    if isinstance(raw_title, list):
        raw_title = raw_title[0] if raw_title else ""

    return _clean_text(raw_title)


def _extract_summary(item: dict[str, Any]) -> str:
    return _clean_text(
        item.get("abstract")
        or item.get("description")
        or ""
    )


def _extract_authors(item: dict[str, Any]) -> list[str]:
    raw_authors = item.get("author") or []
    authors: list[str] = []

    if not isinstance(raw_authors, list):
        return authors

    for author in raw_authors:
        if not isinstance(author, dict):
            continue

        given = _clean_text(author.get("given"))
        family = _clean_text(author.get("family"))

        full_name = " ".join(
            part for part in [given, family] if part
        ).strip()

        if full_name and full_name not in authors:
            authors.append(full_name)

    return authors


def _extract_categories(item: dict[str, Any]) -> list[str]:
    raw_subjects = item.get("subject") or []

    if isinstance(raw_subjects, str):
        raw_subjects = [raw_subjects]

    if not isinstance(raw_subjects, list):
        return []

    categories: list[str] = []

    for subject in raw_subjects:
        cleaned = _clean_text(subject)

        if cleaned and cleaned not in categories:
            categories.append(cleaned)

    return categories


def _extract_date(item: dict[str, Any], *field_names: str) -> str:
    """
    Đọc ngày Crossref dạng:
    {"date-parts": [[2024, 8, 5]]}

    Trả về định dạng YYYY-MM-DD.
    """
    for field_name in field_names:
        raw_value = item.get(field_name)

        if not isinstance(raw_value, dict):
            continue

        date_parts = (
            raw_value.get("date-parts")
            or raw_value.get("date_parts")
        )

        if not isinstance(date_parts, list) or not date_parts:
            continue

        first_part = date_parts[0]

        if not isinstance(first_part, list) or not first_part:
            continue

        try:
            year = int(first_part[0])
            month = int(first_part[1]) if len(first_part) > 1 else 1
            day = int(first_part[2]) if len(first_part) > 2 else 1

            parsed_date = date(year, month, day)
            return parsed_date.isoformat()
        except (TypeError, ValueError, IndexError):
            continue

    return ""


def _extract_pdf_url(item: dict[str, Any]) -> str:
    links = item.get("link") or []

    if not isinstance(links, list):
        return ""

    for link in links:
        if not isinstance(link, dict):
            continue

        url = _clean_text(link.get("URL") or link.get("url"))
        content_type = _clean_text(
            link.get("content-type")
            or link.get("content_type")
        ).lower()

        if not url:
            continue

        if "pdf" in content_type or url.lower().endswith(".pdf"):
            return url

    return ""


def _extract_comment(item: dict[str, Any]) -> str:
    raw_comment = (
        item.get("relation")
        or item.get("assertion")
        or item.get("subtitle")
        or ""
    )

    if isinstance(raw_comment, dict):
        return json.dumps(raw_comment, ensure_ascii=False)

    if isinstance(raw_comment, list):
        return _clean_text(
            " ".join(str(value) for value in raw_comment)
        )

    return _clean_text(raw_comment)


def parse_crossref_payload(payload: dict) -> list[PaperRecord]:
    """Parse Crossref payload thành danh sách PaperRecord."""
    if not isinstance(payload, dict):
        raise ValueError("Crossref payload phải là một dictionary.")

    message = payload.get("message")

    if not isinstance(message, dict):
        raise ValueError(
            "Crossref payload không chứa object 'message'."
        )

    items = message.get("items")

    if not isinstance(items, list):
        raise ValueError(
            "Crossref payload không chứa danh sách 'message.items'."
        )

    records: list[PaperRecord] = []
    seen_paper_ids: set[str] = set()

    for item in items:
        if not isinstance(item, dict):
            continue

        paper_id = _clean_text(
            item.get("DOI")
            or item.get("doi")
            or ""
        ).lower()

        title = _first_title(item)
        summary = _extract_summary(item)

        # Yêu cầu bắt buộc: phải có DOI, title và abstract/description.
        if not paper_id or not title or not summary:
            continue

        # Tránh duplicate theo DOI.
        if paper_id in seen_paper_ids:
            continue

        authors = _extract_authors(item)
        categories = _extract_categories(item)

        published = _extract_date(
            item,
            "published",
            "published-online",
            "published-print",
            "issued",
        )

        updated = _extract_date(
            item,
            "updated",
            "indexed",
            "created",
        )

        abs_url = _clean_text(
            item.get("URL")
            or item.get("url")
            or f"https://doi.org/{paper_id}"
        )

        pdf_url = _extract_pdf_url(item)
        comment = _extract_comment(item)

        record = PaperRecord(
            paper_id=paper_id,
            title=title,
            summary=summary,
            authors=authors,
            categories=categories,
            primary_category=categories[0] if categories else "",
            published=published,
            updated=updated,
            abs_url=abs_url,
            pdf_url=pdf_url,
            comment=comment,
        )

        records.append(record)
        seen_paper_ids.add(paper_id)

    return records

def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
        )


def _build_request_params(settings: Settings) -> dict[str, Any]:
    params: dict[str, Any] = {
        "query": settings.source_query,
        "rows": settings.max_results,
    }

    source_filter = getattr(settings, "source_filter", "")

    if source_filter:
        params["filter"] = source_filter

    return params


def fetch_source_records(settings: Settings) -> list[PaperRecord]:
    """Gọi Crossref API, lưu raw response và parsed records."""
    params = _build_request_params(settings)

    headers = {
        "Accept": "application/json",
        "User-Agent": (
            "Day10-Data-Pipeline-Lab/1.0 "
            "(mailto:student@example.com)"
        ),
    }

    payload: dict[str, Any] | None = None
    last_error: Exception | None = None

    for attempt in range(MAX_RETRIES):
        try:
            response = requests.get(
                CROSSREF_API_URL,
                params=params,
                headers=headers,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )

            if response.status_code in RETRYABLE_STATUS_CODES:
                retry_after = response.headers.get("Retry-After")

                if retry_after and retry_after.isdigit():
                    delay = int(retry_after)
                else:
                    delay = 2 ** attempt

                print(
                    f"Crossref trả về HTTP {response.status_code}. "
                    f"Thử lại sau {delay} giây "
                    f"({attempt + 1}/{MAX_RETRIES})."
                )

                time.sleep(delay)
                continue

            response.raise_for_status()

            payload = response.json()
            break

        except requests.HTTPError as exc:
            last_error = exc
            break
        except (requests.Timeout, requests.ConnectionError, ValueError) as exc:
            last_error = exc

            if attempt == MAX_RETRIES - 1:
                break

            delay = 2 ** attempt

            print(
                f"Lỗi khi gọi Crossref: {exc}. "
                f"Thử lại sau {delay} giây "
                f"({attempt + 1}/{MAX_RETRIES})."
            )

            time.sleep(delay)

    if payload is None:
        raise RuntimeError(
            "Không thể lấy dữ liệu từ Crossref sau "
            f"{MAX_RETRIES} lần thử."
        ) from last_error

    raw_response_path = settings.paths.raw_api_response
    raw_records_path = settings.paths.raw_records_json

    _save_json(raw_response_path, payload)

    records = parse_crossref_payload(payload)

    if not records:
        raise ValueError(
            "Crossref API trả về dữ liệu nhưng không có record nào "
            "đủ DOI, title và abstract/description."
        )

    records_as_dicts = [asdict(record) for record in records]
    _save_json(raw_records_path, records_as_dicts)

    print("Crossref ingestion completed")
    print(f"Query: {settings.source_query}")
    print(f"Parsed records: {len(records)}")
    print(f"Raw response: {raw_response_path}")
    print(f"Raw records: {raw_records_path}")

    return records


def load_raw_records(path: Path) -> list[PaperRecord]:
    """Đọc JSON snapshot và map thành PaperRecord."""
    if not path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy raw records file: {path}"
        )

    with path.open("r", encoding="utf-8") as file:
        payload = json.load(file)

    if isinstance(payload, dict):
        if isinstance(payload.get("records"), list):
            payload = payload["records"]
        elif isinstance(payload.get("items"), list):
            payload = payload["items"]

    if not isinstance(payload, list):
        raise ValueError(
            "Raw records JSON phải chứa một danh sách records."
        )

    records: list[PaperRecord] = []
    seen_paper_ids: set[str] = set()

    def load_string_list(value: Any, field_name: str, index: int) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError(
                f"Trường {field_name!r} tại record {index} phải là một list."
            )
        return [cleaned for item in value if (cleaned := _clean_text(item))]

    for index, item in enumerate(payload):
        if not isinstance(item, dict):
            raise ValueError(
                f"Record tại vị trí {index} không phải object."
            )

        try:
            record = PaperRecord(
                paper_id=_clean_text(item.get("paper_id", "")).lower(),
                title=_clean_text(item.get("title", "")),
                summary=_clean_text(item.get("summary", "")),
                authors=load_string_list(item.get("authors"), "authors", index),
                categories=load_string_list(item.get("categories"), "categories", index),
                primary_category=_clean_text(
                    item.get("primary_category", "")
                ),
                published=_clean_text(item.get("published", "")),
                updated=_clean_text(item.get("updated", "")),
                abs_url=_clean_text(item.get("abs_url", "")),
                pdf_url=_clean_text(item.get("pdf_url", "")),
                comment=_clean_text(item.get("comment", "")),
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Không thể parse raw record tại vị trí {index}."
            ) from exc

        if not record.paper_id:
            raise ValueError(
                f"Raw record tại vị trí {index} thiếu paper_id."
            )

        if record.paper_id in seen_paper_ids:
            continue

        records.append(record)
        seen_paper_ids.add(record.paper_id)

    return records
