from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core.config import load_settings
from evaluation.testset import build_test_set
from ingestion.cleaning import build_clean_dataframe
from ingestion.crossref import PaperRecord, fetch_source_records, parse_crossref_payload


def crossref_payload() -> dict:
    return {
        "message": {
            "items": [
                {
                    "DOI": "10.1000/ALPHA",
                    "title": ["  Alpha   Paper  "],
                    "abstract": "<jats:p>Alpha summary. More detail.</jats:p>",
                    "author": [
                        {"given": "Ada", "family": "Lovelace"},
                        {"given": "Ada", "family": "Lovelace"},
                    ],
                    "subject": ["Artificial Intelligence", "Artificial Intelligence"],
                    "published": {"date-parts": [[2026, 7, 1]]},
                    "updated": {"date-parts": [[2026, 7, 2]]},
                    "URL": "https://doi.org/10.1000/alpha",
                    "link": [
                        {
                            "URL": "https://example.test/alpha.pdf",
                            "content-type": "application/pdf",
                        }
                    ],
                },
                {
                    "DOI": "10.1000/alpha",
                    "title": ["Duplicate"],
                    "abstract": "This duplicate must be removed.",
                    "published": {"date-parts": [[2026, 7, 1]]},
                },
                {
                    "DOI": "10.1000/missing-summary",
                    "title": ["Invalid paper"],
                },
            ]
        }
    }


class FakeResponse:
    status_code = 200
    headers: dict[str, str] = {}

    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


class MemberOneTests(unittest.TestCase):
    def test_parse_crossref_payload_normalizes_and_deduplicates(self) -> None:
        records = parse_crossref_payload(crossref_payload())

        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record.paper_id, "10.1000/alpha")
        self.assertEqual(record.title, "Alpha Paper")
        self.assertEqual(record.summary, "Alpha summary. More detail.")
        self.assertEqual(record.authors, ["Ada Lovelace"])
        self.assertEqual(record.categories, ["Artificial Intelligence"])
        self.assertEqual(record.published, "2026-07-01")
        self.assertEqual(record.pdf_url, "https://example.test/alpha.pdf")

    def test_fetch_saves_raw_response_and_records(self) -> None:
        with TemporaryDirectory() as temp_dir:
            settings = load_settings(Path(temp_dir))
            with patch(
                "ingestion.crossref.requests.get",
                return_value=FakeResponse(crossref_payload()),
            ):
                records = fetch_source_records(settings)

            self.assertEqual(len(records), 1)
            self.assertTrue(settings.paths.raw_api_response.exists())
            self.assertTrue(settings.paths.raw_records_json.exists())
            saved = json.loads(settings.paths.raw_records_json.read_text(encoding="utf-8"))
            self.assertEqual(saved[0]["paper_id"], "10.1000/alpha")


class MemberTwoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.records = [
            PaperRecord(
                paper_id="10.1000/ALPHA",
                title=" Alpha   Paper ",
                summary="Alpha summary. More detail.",
                authors=["Ada Lovelace", "ada lovelace", ""],
                categories=["AI", " AI "],
                primary_category="",
                published="2026-07-01",
                updated="2026-07-02",
                abs_url="https://doi.org/10.1000/alpha",
                pdf_url="",
                comment="",
            ),
            PaperRecord(
                paper_id="10.1000/beta",
                title="Beta Paper",
                summary="Beta summary.",
                authors=["Grace Hopper"],
                categories=["Data Science"],
                primary_category="Data Science",
                published="2026-06-01",
                updated="",
                abs_url="https://doi.org/10.1000/beta",
                pdf_url="",
                comment="",
            ),
            PaperRecord(
                paper_id="10.1000/invalid",
                title="Invalid date",
                summary="This row is removed because its date is invalid.",
                authors=[],
                categories=[],
                primary_category="",
                published="2026-13-01",
                updated="",
                abs_url="",
                pdf_url="",
                comment="",
            ),
        ]

    def test_clean_dataframe_matches_downstream_contract(self) -> None:
        df = build_clean_dataframe(
            self.records,
            run_date=datetime(2026, 8, 1, tzinfo=UTC),
        )

        self.assertEqual(df["paper_id"].tolist(), ["10.1000/alpha", "10.1000/beta"])
        self.assertEqual(df.loc[0, "title"], "Alpha Paper")
        self.assertEqual(df.loc[0, "authors"], ["Ada Lovelace"])
        self.assertEqual(df.loc[0, "primary_category"], "AI")
        self.assertEqual(df.loc[0, "age_days"], 31)
        self.assertIn("Title: Alpha Paper", df.loc[0, "text_for_embedding"])
        self.assertIn("Summary: Alpha summary. More detail.", df.loc[0, "text_for_embedding"])

    def test_test_set_is_deterministic_and_compatible_with_evaluator(self) -> None:
        df = build_clean_dataframe(
            self.records,
            run_date=datetime(2026, 8, 1, tzinfo=UTC),
        )
        with TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "test_set.json"
            first = build_test_set(df, output_path)
            second = build_test_set(df.sample(frac=1, random_state=7), output_path)

            self.assertEqual(first, second)
            self.assertEqual(len(first), 8)
            self.assertEqual(
                {item["question_type"] for item in first},
                {"summary", "authors", "date", "categories"},
            )
            self.assertTrue(all(item["ground_truth_doc_ids"] for item in first))
            self.assertTrue(all("'10.1000/" in item["question"] for item in first))
            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8")), first)


if __name__ == "__main__":
    unittest.main()
