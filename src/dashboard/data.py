from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from core.config import load_settings

STATES = ("Baseline", "Corrupted", "Repaired")


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _artifact_row(root: Path, category: str, path: Path) -> dict[str, Any]:
    exists = path.exists()
    return {
        "Nhóm": category,
        "Tệp minh chứng": path.name,
        "Đường dẫn": str(path.relative_to(root)).replace("\\", "/"),
        "Trạng thái": "PASS" if exists else "MISSING",
        "Kích thước (KB)": round(path.stat().st_size / 1024, 1) if exists else 0.0,
        "Cập nhật": (
            datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).isoformat(
                timespec="seconds"
            )
            if exists
            else ""
        ),
    }


def _placeholder_count(path: Path) -> int:
    return len(re.findall(r"\[[^\]]+\]", _read_text(path)))


def load_dashboard_artifacts(project_dir: str | Path) -> dict[str, Any]:
    """Đọc các tệp minh chứng mà không thay đổi đầu ra của pipeline."""
    root = Path(project_dir).resolve()
    settings = load_settings(root)
    quality_dir = settings.paths.quality_dir

    metric_paths = {
        "Baseline": settings.paths.baseline_metrics,
        "Corrupted": settings.paths.corrupted_metrics,
        "Repaired": settings.paths.repaired_metrics,
    }
    answer_paths = {
        "Baseline": settings.paths.baseline_answers,
        "Corrupted": settings.paths.corrupted_answers,
        "Repaired": settings.paths.repaired_answers,
    }
    quality_paths = {
        "Baseline": quality_dir / "baseline_quality.json",
        "Corrupted": quality_dir / "corrupted_quality.json",
        "Repaired": quality_dir / "repaired_quality.json",
    }
    freshness_paths = {
        "Baseline": settings.paths.freshness_report,
        "Corrupted": settings.paths.corrupted_freshness_report,
        "Repaired": settings.paths.repaired_freshness_report,
    }
    dataset_paths = {
        "Baseline": settings.paths.clean_json,
        "Corrupted": settings.paths.corrupted_clean_json,
        "Repaired": settings.paths.repaired_clean_json,
    }

    tracked_paths: list[tuple[str, Path]] = [
        ("C2 · Dữ liệu thô", settings.paths.raw_api_response),
        ("C2 · Dữ liệu thô", settings.paths.raw_records_json),
        ("C2 · Nguồn gốc", settings.paths.raw_provenance_json),
        ("C2 · Dữ liệu sạch", settings.paths.clean_csv),
        ("C2 · Dữ liệu sạch", settings.paths.clean_json),
        ("C2 · Bộ đánh giá", settings.paths.eval_testset),
        ("C2 · Bản dịch giao diện", settings.paths.eval_testset_vietnamese),
        ("C3 · Kết quả", settings.paths.baseline_metrics),
        ("C3 · Kết quả", settings.paths.baseline_answers),
        ("C3 · Chất lượng", quality_paths["Baseline"]),
        ("C3 · Chất lượng", freshness_paths["Baseline"]),
        ("C3 · Báo cáo", settings.paths.baseline_report),
        ("C4 · Dữ liệu", settings.paths.corrupted_clean_csv),
        ("C4 · Kết quả", settings.paths.corruption_log),
        ("C4 · Kết quả", settings.paths.corrupted_metrics),
        ("C4 · Kết quả", settings.paths.repaired_metrics),
        ("C4 · Chất lượng", quality_paths["Corrupted"]),
        ("C4 · Chất lượng", quality_paths["Repaired"]),
        ("C4 · Báo cáo", settings.paths.comparison_report),
    ]

    datasets = {
        state: pd.DataFrame(_read_json(path, []))
        for state, path in dataset_paths.items()
    }
    artifacts = pd.DataFrame(
        [_artifact_row(root, category, path) for category, path in tracked_paths]
    )

    return {
        "project_dir": root,
        "settings": {
            "source_query": settings.source_query,
            "source_filter": settings.source_filter,
            "embedding_model": settings.embedding_model,
            "top_k": settings.top_k,
            "freshness_threshold_days": settings.freshness_threshold_days,
        },
        "metrics": {
            state: _read_json(path, {}) for state, path in metric_paths.items()
        },
        "answers": {
            state: _read_json(path, []) for state, path in answer_paths.items()
        },
        "quality": {
            state: _read_json(path, {}) for state, path in quality_paths.items()
        },
        "freshness": {
            state: _read_json(path, {}) for state, path in freshness_paths.items()
        },
        "datasets": datasets,
        "test_set": _read_json(settings.paths.eval_testset, []),
        "test_set_vi": _read_json(settings.paths.eval_testset_vietnamese, {}),
        "corruption_log": _read_json(settings.paths.corruption_log, {}),
        "provenance": _read_json(settings.paths.raw_provenance_json, {}),
        "reports": {
            "Baseline": _read_text(settings.paths.baseline_report),
            "Corruption": _read_text(settings.paths.comparison_report),
        },
        "artifacts": artifacts,
        "documentation": {
            "group_report_placeholders": _placeholder_count(
                root / "report" / "group_report.md"
            ),
            "individual_report_placeholders": _placeholder_count(
                root / "report" / "individual_report.md"
            ),
        },
    }
