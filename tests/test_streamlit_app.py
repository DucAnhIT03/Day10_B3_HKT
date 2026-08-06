from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

PROJECT_DIR = Path(__file__).resolve().parents[1]


def test_dashboard_smoke_and_primary_views() -> None:
    app = AppTest.from_file(PROJECT_DIR / "streamlit_app.py", default_timeout=20).run()
    assert not app.exception
    assert app.title[0].value.endswith("Giám sát dữ liệu RAG")
    assert len(app.metric) >= 4

    app.segmented_control(key="dashboard_view").set_value("Chất lượng dữ liệu").run()
    assert not app.exception
    assert any("Hợp đồng chất lượng" in item.value for item in app.subheader)

    app.segmented_control(key="dashboard_view").set_value("Đánh giá").run()
    assert not app.exception
    assert app.selectbox(key="evaluation_question").value
    assert any("Trọng tâm chính của bài báo" in item.value for item in app.subheader)

    app.segmented_control(key="dashboard_view").set_value("Kiểm toán").run()
    assert not app.exception
    assert any(
        "Nhật ký kiểm toán dữ liệu nhiễu" in item.value for item in app.subheader
    )
