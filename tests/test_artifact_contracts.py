from __future__ import annotations

import hashlib
import json
from pathlib import Path
from statistics import mean

import pytest

PROJECT_DIR = Path(__file__).resolve().parents[1]


def read_json(relative_path: str):
    return json.loads((PROJECT_DIR / relative_path).read_text(encoding="utf-8"))


def test_checkpoint_c2_artifact_contracts() -> None:
    raw = read_json("data/raw/crossref_response.json")
    records = read_json("data/raw/crossref_records.json")
    provenance = read_json("data/raw/crossref_provenance.json")
    clean = read_json("data/clean/papers_clean.json")
    test_set = read_json("data/eval/test_set.json")
    test_set_vi = read_json("data/eval/test_set_vi.json")

    assert raw["message"]["items"]
    raw_ids = {str(item.get("DOI", "")).lower() for item in raw["message"]["items"]}
    parsed_ids = {str(item["paper_id"]).lower() for item in records}
    assert provenance["data_classification"] == "observed_real_source_data"
    assert provenance["source"] == "Crossref REST API"
    assert provenance["http_status"] == 200
    assert (
        provenance["raw_response_sha256"]
        == hashlib.sha256(
            (PROJECT_DIR / "data/raw/crossref_response.json").read_bytes()
        ).hexdigest()
    )
    assert parsed_ids <= raw_ids
    assert len(records) == len(clean) >= 5
    assert all(row["title"] and len(row["summary"]) >= 100 for row in clean)
    assert all("<jats:" not in row["title"] + row["summary"] for row in clean)
    assert 5 <= len(test_set) <= 10
    assert (
        test_set_vi["data_classification"]
        == "vietnamese_display_translation_derived_from_frozen_real_data"
    )
    assert test_set_vi["used_for_metrics"] is False
    assert test_set_vi["source_test_set_sha256"] == hashlib.sha256(
        (PROJECT_DIR / "data/eval/test_set.json").read_bytes()
    ).hexdigest()
    assert {item["id"] for item in test_set_vi["items"]} == {
        item["id"] for item in test_set
    }
    clean_ids = {row["paper_id"] for row in clean}
    assert all(set(item["ground_truth_doc_ids"]) <= clean_ids for item in test_set)
    clean_by_id = {row["paper_id"]: row for row in clean}
    assert all(
        item["ground_truth"]
        in json.dumps(
            clean_by_id[item["ground_truth_doc_ids"][0]], ensure_ascii=False
        )
        for item in test_set
    )


def test_checkpoint_c3_metrics_match_answers_and_reports() -> None:
    metrics = read_json("data/results/baseline_metrics.json")
    answers = read_json("data/results/baseline_answers.json")
    quality = read_json("data/quality/baseline_quality.json")
    freshness = read_json("data/quality/freshness_report.json")
    report = (PROJECT_DIR / "data/reports/phase1_report.md").read_text(encoding="utf-8")

    assert metrics["samples"] == len(answers)
    assert metrics["retrieval_hit_rate"] == pytest.approx(
        mean(float(answer["retrieval_hit"]) for answer in answers)
    )
    assert metrics["mean_token_f1"] == pytest.approx(
        mean(answer["token_f1"] for answer in answers)
    )
    assert metrics["judge_mode"] != "heuristic_fallback"
    if metrics["judge_mode"] == "not_configured":
        assert metrics["judge_accuracy"] is None
        assert metrics["mean_judge_score"] is None
        assert metrics["judge_samples"] == 0
        assert all(answer["judge"]["score"] is None for answer in answers)
    assert all(
        answer["answer_mode"]
        in {"extractive_from_persisted_crossref_record", "no_supported_answer"}
        for answer in answers
    )
    assert all(
        not answer["answer_source_doc_id"]
        or answer["answer_source_doc_id"] in answer["retrieved_doc_ids"]
        for answer in answers
    )
    clean_by_id = {
        row["paper_id"]: row for row in read_json("data/clean/papers_clean.json")
    }
    assert all(
        not answer["answer_source_doc_id"]
        or answer["answer"]
        in str(
            clean_by_id[answer["answer_source_doc_id"]][
                answer["answer_source_field"]
            ]
        )
        for answer in answers
    )
    assert quality["status"] == "PASS" and all(
        check["success"] for check in quality["checks"]
    )
    assert freshness["status"] == "PASS" and freshness["is_fresh"]
    assert f"retrieval_hit_rate | {metrics['retrieval_hit_rate']:.4f}" in report


def test_checkpoint_c4_corruption_and_raw_snapshot_repair() -> None:
    baseline = read_json("data/results/baseline_metrics.json")
    corrupted = read_json("data/results/corrupted_metrics.json")
    repaired = read_json("data/results/repaired_metrics.json")
    log = read_json("data/results/corruption_log.json")
    test_set = read_json("data/eval/test_set.json")
    corrupted_quality = read_json("data/quality/corrupted_quality.json")
    repaired_quality = read_json("data/quality/repaired_quality.json")
    baseline_clean = read_json("data/clean/papers_clean.json")
    repaired_clean = read_json("data/clean/papers_repaired.json")

    frozen_ids = {
        doc_id for item in test_set for doc_id in item["ground_truth_doc_ids"]
    }
    assert log["scenario_count"] >= 3
    assert (
        log["data_classification"]
        == "controlled_corruption_derived_from_real_crossref_snapshot"
    )
    assert log["is_observed_source_data"] is False
    assert set(log["overlap_ground_truth_doc_ids"]) == frozen_ids
    assert all(log["assertions"].values())
    assert corrupted["retrieval_hit_rate"] < baseline["retrieval_hit_rate"]
    assert corrupted["mean_token_f1"] < baseline["mean_token_f1"]
    assert repaired["retrieval_hit_rate"] == pytest.approx(
        baseline["retrieval_hit_rate"]
    )
    assert repaired["mean_token_f1"] == pytest.approx(baseline["mean_token_f1"])
    assert corrupted_quality["status"] == "FAIL"
    assert repaired_quality["status"] == "PASS"
    assert repaired_clean == baseline_clean


def test_example_environment_contains_no_real_credentials() -> None:
    values = {}
    for line in (PROJECT_DIR / ".env.example").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key] = value.strip()
    for key in (
        "GOOGLE_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "OPENROUTER_API_KEY",
        "CUSTOM_LLM_API_KEY",
    ):
        assert not values.get(key) or values[key] in {"your_key_here", "placeholder"}


def test_readme_has_reproducible_commands() -> None:
    readme = (PROJECT_DIR / "README.md").read_text(encoding="utf-8")
    assert "python -m pip install -e ." in readme
    assert "python -m pytest -q" in readme
    assert "python -m streamlit run streamlit_app.py" in readme
