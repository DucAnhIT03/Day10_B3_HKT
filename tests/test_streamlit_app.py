from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest


PROJECT_DIR = Path(__file__).resolve().parents[1]


def test_dashboard_smoke_and_primary_views() -> None:
    app = AppTest.from_file(PROJECT_DIR / "streamlit_app.py", default_timeout=20).run()
    assert not app.exception
    assert app.title[0].value.endswith("RAG data observability")
    assert len(app.metric) >= 4

    app.segmented_control(key="dashboard_view").set_value("Chất lượng dữ liệu").run()
    assert not app.exception
    assert any("Quality contract" in item.value for item in app.subheader)

    app.segmented_control(key="dashboard_view").set_value("Evaluation").run()
    assert not app.exception
    assert app.selectbox(key="evaluation_question").value

    app.segmented_control(key="dashboard_view").set_value("Audit").run()
    assert not app.exception
    assert any("Corruption audit log" in item.value for item in app.subheader)
