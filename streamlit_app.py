from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard.data import STATES, load_dashboard_artifacts

PROJECT_DIR = Path(__file__).resolve().parent
STATE_LABELS = {
    "Baseline": "Đối chứng",
    "Corrupted": "Bị nhiễu",
    "Repaired": "Đã phục hồi",
}
STATUS_LABELS = {
    "PASS": "ĐẠT",
    "FAIL": "KHÔNG ĐẠT",
    "MISSING": "THIẾU",
    "UNKNOWN": "CHƯA XÁC ĐỊNH",
}
SCENARIO_LABELS = {
    "blank_summary": "Xóa tóm tắt",
    "stale_date": "Làm cũ ngày xuất bản",
    "add_noise": "Chèn nhiễu nội dung",
    "duplicate_records": "Tạo bản ghi trùng",
    "drop_ground_truth_record": "Xóa tài liệu đáp án",
}
QUALITY_CHECK_LABELS = {
    "row_count": "Số lượng bản ghi",
    "paper_id_completeness": "Độ đầy đủ mã bài báo",
    "title_completeness": "Độ đầy đủ tiêu đề",
    "summary_completeness": "Độ đầy đủ tóm tắt",
    "text_for_embedding_completeness": "Độ đầy đủ văn bản biểu diễn",
    "published_completeness": "Độ đầy đủ ngày xuất bản",
    "paper_id_uniqueness": "Tính duy nhất của mã bài báo",
    "summary_min_length": "Độ dài tối thiểu của tóm tắt",
    "publication_freshness": "Độ tươi mới của bài báo",
}
DIMENSION_LABELS = {
    "volume": "Số lượng",
    "completeness": "Độ đầy đủ",
    "uniqueness": "Tính duy nhất",
    "validity": "Tính hợp lệ",
    "freshness": "Độ tươi mới",
}

st.set_page_config(
    page_title="Giám sát dữ liệu RAG",
    page_icon=":material/monitoring:",
    layout="wide",
)


@st.cache_data(ttl="30s", max_entries=2, show_spinner=False)
def load_artifacts(project_dir: str) -> dict:
    return load_dashboard_artifacts(project_dir)


def metric_value(metrics: dict, key: str) -> float:
    try:
        return float(metrics.get(key, 0.0))
    except (TypeError, ValueError):
        return 0.0


def optional_metric_value(metrics: dict, key: str) -> float | None:
    value = metrics.get(key)
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def status_badge(label: str, status: str) -> None:
    passed = status == "PASS"
    display_status = STATUS_LABELS.get(status, status or STATUS_LABELS["UNKNOWN"])
    st.badge(
        f"{label}: {display_status}",
        icon=":material/check_circle:" if passed else ":material/error:",
        color="green" if passed else "red",
    )


def quality_failed_checks(payload: dict) -> list[str]:
    return [
        QUALITY_CHECK_LABELS.get(
            str(check.get("name", "unknown")), str(check.get("name", "không xác định"))
        )
        for check in payload.get("checks", [])
        if not check.get("success")
    ]


def _localized_evaluation_item(item: dict, display_payload: dict) -> dict:
    translations = {
        str(entry.get("id")): entry
        for entry in display_payload.get("items", [])
        if isinstance(entry, dict) and entry.get("id")
    }
    translation = translations.get(str(item["id"]), {})
    title_match = re.search(r"'([^']+)'", str(item.get("question", "")))
    return {
        "question": translation.get("question_vi", item["question"]),
        "ground_truth": translation.get("ground_truth_vi", item["ground_truth"]),
        "paper_title": title_match.group(1) if title_match else "",
        "translation": translation,
    }


def load_evaluation_display_translations() -> dict:
    """Nạp bản dịch giao diện trực tiếp để không bị giữ lại bởi cache dữ liệu."""
    translation_path = PROJECT_DIR / "data" / "eval" / "test_set_vi.json"
    try:
        payload = json.loads(translation_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _localized_answer(answer: dict, item: dict, display_payload: dict, localized_item: dict) -> str:
    source_answer = str(answer.get("answer", "")).strip()
    if not source_answer:
        return str(
            display_payload.get(
                "empty_answer_vi",
                "Không có câu trả lời trong trạng thái dữ liệu này.",
            )
        )
    if source_answer == str(item.get("ground_truth", "")).strip():
        return str(localized_item["ground_truth"])
    return str(display_payload.get("answers_vi_by_source_text", {}).get(source_answer, source_answer))


def render_overview(bundle: dict) -> None:
    metrics = bundle["metrics"]
    baseline = metrics["Baseline"]
    corrupted = metrics["Corrupted"]
    repaired = metrics["Repaired"]
    clean_rows = len(bundle["datasets"]["Baseline"])

    with st.container(horizontal=True):
        st.metric(
            "Tài liệu sạch",
            clean_rows,
            border=True,
            help="Số bài báo sau bước làm sạch ở trạng thái đối chứng.",
        )
        st.metric(
            "Câu hỏi đã đóng băng",
            len(bundle["test_set"]),
            border=True,
            help="Cùng một bộ câu hỏi được dùng cho cả ba trạng thái.",
        )
        st.metric(
            "Truy xuất sau phục hồi",
            f"{metric_value(repaired, 'retrieval_hit_rate'):.1%}",
            f"+{metric_value(repaired, 'retrieval_hit_rate') - metric_value(corrupted, 'retrieval_hit_rate'):.1%}",
            border=True,
            chart_data=[
                metric_value(baseline, "retrieval_hit_rate"),
                metric_value(corrupted, "retrieval_hit_rate"),
                metric_value(repaired, "retrieval_hit_rate"),
            ],
        )
        st.metric(
            "Token F1 sau phục hồi",
            f"{metric_value(repaired, 'mean_token_f1'):.1%}",
            f"+{metric_value(repaired, 'mean_token_f1') - metric_value(corrupted, 'mean_token_f1'):.1%}",
            border=True,
            chart_data=[
                metric_value(baseline, "mean_token_f1"),
                metric_value(corrupted, "mean_token_f1"),
                metric_value(repaired, "mean_token_f1"),
            ],
        )

    with st.container(horizontal=True):
        for state in STATES:
            status_badge(
                STATE_LABELS[state], bundle["quality"][state].get("status", "UNKNOWN")
            )

    comparison = pd.DataFrame(
        [
            {
                "Trạng thái": STATE_LABELS[state],
                "Tỷ lệ truy xuất trúng": metric_value(
                    metrics[state], "retrieval_hit_rate"
                ),
                "Token F1 trung bình": metric_value(metrics[state], "mean_token_f1"),
                "Độ chính xác bộ chấm": optional_metric_value(
                    metrics[state], "judge_accuracy"
                ),
                "Điểm bộ chấm trung bình": optional_metric_value(
                    metrics[state], "mean_judge_score"
                ),
            }
            for state in STATES
        ]
    )

    chart_col, table_col = st.columns([1.15, 1], vertical_alignment="top")
    with chart_col, st.container(border=True):
        st.subheader("Tác động lên truy xuất và chất lượng câu trả lời")
        st.bar_chart(
            comparison,
            x="Trạng thái",
            y=["Tỷ lệ truy xuất trúng", "Token F1 trung bình"],
            y_label="Điểm (0–1)",
            height=340,
        )
    with table_col, st.container(border=True):
        st.subheader("Bảng chỉ số của ba trạng thái")
        st.dataframe(
            comparison,
            hide_index=True,
            height=340,
            column_config={
                "Tỷ lệ truy xuất trúng": st.column_config.ProgressColumn(
                    min_value=0.0, max_value=1.0, format="percent"
                ),
                "Token F1 trung bình": st.column_config.ProgressColumn(
                    min_value=0.0, max_value=1.0, format="percent"
                ),
                "Độ chính xác bộ chấm": st.column_config.ProgressColumn(
                    min_value=0.0, max_value=1.0, format="percent"
                ),
                "Điểm bộ chấm trung bình": st.column_config.NumberColumn(
                    format="%.2f / 5"
                ),
            },
        )
        st.caption(
            f"Chế độ chấm: `{baseline.get('judge_mode', 'chưa xác định')}`. "
            "Nếu chưa cấu hình LLM, các cột điểm chấm được để trống; hệ thống không tạo điểm giả."
        )

    with st.container(border=True):
        st.subheader("Kết luận kiểm soát")
        retrieval_drop = metric_value(baseline, "retrieval_hit_rate") - metric_value(
            corrupted, "retrieval_hit_rate"
        )
        token_drop = metric_value(baseline, "mean_token_f1") - metric_value(
            corrupted, "mean_token_f1"
        )
        st.markdown(
            f"- Dữ liệu nhiễu làm tỷ lệ truy xuất giảm **{retrieval_drop:.1%}** và Token F1 giảm **{token_drop:.1%}**.\n"
            "- Phục hồi từ ảnh chụp dữ liệu thô đưa các chỉ số và tín hiệu giám sát về mức đối chứng.\n"
            "- Bộ đánh giá đóng băng được giữ nguyên nên tiêu chuẩn so sánh không thay đổi giữa chừng."
        )


def render_quality(bundle: dict, selected_state: str) -> None:
    quality = bundle["quality"][selected_state]
    freshness = bundle["freshness"][selected_state]
    status_badge("Chất lượng dữ liệu", quality.get("status", "UNKNOWN"))
    status_badge("Độ tươi mới", freshness.get("status", "UNKNOWN"))

    with st.container(horizontal=True):
        st.metric(
            "Tổng bản ghi",
            quality.get("total_rows", 0),
            border=True,
        )
        st.metric(
            "Số kiểm tra đạt",
            f"{sum(check.get('success', False) for check in quality.get('checks', []))}/{len(quality.get('checks', []))}",
            border=True,
        )
        st.metric(
            "Bản ghi quá cũ",
            freshness.get("stale_rows", 0),
            border=True,
            delta_color="inverse",
        )
        st.metric(
            "Tuổi tối đa",
            f"{freshness.get('maximum_age_days', 0)} ngày",
            border=True,
        )

    checks = pd.DataFrame(quality.get("checks", []))
    if checks.empty:
        st.warning(
            "Chưa có tệp kiểm tra chất lượng cho trạng thái này.",
            icon=":material/warning:",
        )
        return
    checks["observed"] = checks["observed"].map(
        lambda value: (
            json.dumps(value, ensure_ascii=False, sort_keys=True)
            if isinstance(value, (dict, list))
            else str(value)
        )
    )
    checks["name"] = checks["name"].map(
        lambda value: QUALITY_CHECK_LABELS.get(value, value)
    )
    checks["dimension"] = checks["dimension"].map(
        lambda value: DIMENSION_LABELS.get(value, value)
    )
    checks["status"] = checks["status"].map(
        lambda value: STATUS_LABELS.get(value, value)
    )
    with st.container(border=True):
        st.subheader(f"Hợp đồng chất lượng · {STATE_LABELS[selected_state]}")
        st.dataframe(
            checks[["name", "dimension", "status", "observed", "expected"]],
            hide_index=True,
            column_config={
                "name": st.column_config.TextColumn("Phép kiểm tra", pinned=True),
                "dimension": st.column_config.TextColumn("Khía cạnh"),
                "status": st.column_config.TextColumn("Trạng thái"),
                "observed": st.column_config.TextColumn(
                    "Giá trị quan sát", width="large"
                ),
                "expected": st.column_config.TextColumn(
                    "Giá trị kỳ vọng", width="medium"
                ),
            },
        )

    overview = pd.DataFrame(
        [
            {
                "Trạng thái": STATE_LABELS[state],
                "Chất lượng": STATUS_LABELS.get(
                    bundle["quality"][state].get("status", "UNKNOWN"), "CHƯA XÁC ĐỊNH"
                ),
                "Kiểm tra không đạt": ", ".join(
                    quality_failed_checks(bundle["quality"][state])
                )
                or "Không có",
                "Độ tươi mới": STATUS_LABELS.get(
                    bundle["freshness"][state].get("status", "UNKNOWN"),
                    "CHƯA XÁC ĐỊNH",
                ),
                "Bản ghi quá cũ": bundle["freshness"][state].get("stale_rows", 0),
                "Tuổi lớn nhất": bundle["freshness"][state].get("maximum_age_days", 0),
            }
            for state in STATES
        ]
    )
    with st.container(border=True):
        st.subheader("So sánh observability")
        st.dataframe(overview, hide_index=True)


def render_evaluation(bundle: dict) -> None:
    test_set = bundle["test_set"]
    if not test_set:
        st.error("Không tìm thấy bộ đánh giá đã đóng băng.", icon=":material/error:")
        return
    item_by_id = {str(item["id"]): item for item in test_set}
    selected_id = st.selectbox(
        "Chọn câu hỏi", list(item_by_id), key="evaluation_question"
    )
    item = item_by_id[selected_id]
    # Không lấy bản dịch từ `bundle`: bundle có cache 30 giây để tối ưu dashboard,
    # còn nội dung đánh giá phải phản ánh ngay bản tiếng Việt trong tệp nguồn.
    display_payload = load_evaluation_display_translations()
    localized_item = _localized_evaluation_item(item, display_payload)
    st.subheader(localized_item["question"])
    st.caption(
        "Bản tiếng Việt dùng để hiển thị; chỉ số vẫn được tính trên bộ test gốc đã đóng băng."
    )
    if localized_item["paper_title"]:
        st.caption("Tiêu đề bài báo (nguyên văn từ Crossref): " + localized_item["paper_title"])
    st.caption("Tài liệu chứa đáp án chuẩn: " + ", ".join(item["ground_truth_doc_ids"]))
    with st.container(border=True):
        st.markdown("**Đáp án chuẩn**")
        st.write(localized_item["ground_truth"])
    with st.expander("Xem câu hỏi và đáp án nguyên văn tiếng Anh"):
        st.markdown("**Câu hỏi gốc**")
        st.write(item["question"])
        st.markdown("**Đáp án chuẩn gốc**")
        st.write(item["ground_truth"])

    rows = []
    answer_by_state: dict[str, dict] = {}
    for state in STATES:
        state_answers = {
            str(answer["id"]): answer for answer in bundle["answers"][state]
        }
        answer = state_answers.get(selected_id, {})
        answer_by_state[state] = answer
        rows.append(
            {
                "Trạng thái": STATE_LABELS[state],
                "Câu trả lời": _localized_answer(
                    answer, item, display_payload, localized_item
                ),
                "Truy xuất trúng": bool(answer.get("retrieval_hit", False)),
                "Token F1": metric_value(answer, "token_f1"),
                "Điểm bộ chấm": answer.get("judge", {}).get("score"),
                "Tài liệu đứng đầu": (answer.get("retrieved_doc_ids") or [""])[0],
            }
        )
    st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        column_config={
            "Câu trả lời": st.column_config.TextColumn(width="large"),
            "Truy xuất trúng": st.column_config.CheckboxColumn(),
            "Token F1": st.column_config.ProgressColumn(
                min_value=0.0, max_value=1.0, format="percent"
            ),
            "Điểm bộ chấm": st.column_config.ProgressColumn(min_value=0, max_value=5),
        },
    )

    for state in STATES:
        answer = answer_by_state[state]
        with st.expander(
            f"Ngữ cảnh truy xuất · {STATE_LABELS[state]}",
            icon=":material/manage_search:",
        ):
            st.write("Mã tài liệu:", answer.get("retrieved_doc_ids", []))
            contexts = answer.get("retrieved_contexts", [])
            st.caption(
                contexts[0][:1200]
                + ("…" if contexts and len(contexts[0]) > 1200 else "")
                if contexts
                else "Không có ngữ cảnh truy xuất"
            )


def render_corpus(bundle: dict, selected_state: str, search_text: str) -> None:
    df = bundle["datasets"][selected_state].copy()
    if df.empty:
        st.error("Không tìm thấy dữ liệu cho trạng thái này.", icon=":material/error:")
        return
    if search_text.strip():
        columns = [
            column
            for column in ("paper_id", "title", "authors_joined", "summary")
            if column in df
        ]
        searchable = df[columns].fillna("").astype(str).agg(" ".join, axis=1)
        df = df[
            searchable.str.contains(
                re.escape(search_text.strip()), case=False, regex=True
            )
        ]

    summaries = df.get("summary", pd.Series("", index=df.index)).fillna("").astype(str)
    paper_ids = df.get("paper_id", pd.Series("", index=df.index)).astype(str)
    ages = pd.to_numeric(
        df.get("age_days", pd.Series(0, index=df.index)), errors="coerce"
    )
    embeddings = df.get("text_for_embedding", pd.Series("", index=df.index)).astype(str)
    with st.container(horizontal=True):
        st.metric("Bản ghi hiển thị", len(df), border=True)
        st.metric("Tóm tắt rỗng", int(summaries.str.strip().eq("").sum()), border=True)
        st.metric("Mã bài báo trùng", int(paper_ids.duplicated().sum()), border=True)
        st.metric(
            "Bản ghi quá cũ",
            int((ages > bundle["settings"]["freshness_threshold_days"]).sum()),
            border=True,
        )
        st.metric(
            "Bản ghi có nhiễu",
            int(embeddings.str.contains("[CORRUPTED-NOISE]", regex=False).sum()),
            border=True,
        )

    visible_columns = [
        column
        for column in (
            "paper_id",
            "title",
            "authors_joined",
            "published",
            "age_days",
            "summary_chars",
            "abs_url",
        )
        if column in df
    ]
    st.dataframe(
        df[visible_columns],
        hide_index=True,
        height=560,
        column_config={
            "paper_id": st.column_config.TextColumn("Mã bài báo", pinned=True),
            "title": st.column_config.TextColumn("Tiêu đề", width="large"),
            "authors_joined": st.column_config.TextColumn("Tác giả", width="medium"),
            "published": st.column_config.DateColumn(
                "Ngày xuất bản", format="YYYY-MM-DD"
            ),
            "age_days": st.column_config.NumberColumn("Số ngày tuổi", format="%d"),
            "summary_chars": st.column_config.NumberColumn(
                "Độ dài tóm tắt", format="%d"
            ),
            "abs_url": st.column_config.LinkColumn("Nguồn"),
        },
    )


def render_audit(bundle: dict) -> None:
    artifacts = bundle["artifacts"]
    provenance = bundle["provenance"]
    available = (
        int(artifacts["Trạng thái"].eq("PASS").sum()) if not artifacts.empty else 0
    )
    with st.container(horizontal=True):
        st.metric("Tệp minh chứng có sẵn", f"{available}/{len(artifacts)}", border=True)
        st.metric(
            "Kịch bản gây nhiễu",
            bundle["corruption_log"].get("scenario_count", 0),
            border=True,
        )
        st.metric(
            "Tài liệu đáp án bị tác động",
            len(bundle["corruption_log"].get("overlap_ground_truth_doc_ids", [])),
            border=True,
        )
        st.metric(
            "Bản ghi Crossref đã lưu",
            provenance.get("parsed_record_count", 0),
            border=True,
        )
    if provenance:
        st.info(
            "Nguồn quan sát: "
            f"**{provenance.get('source', 'Crossref')}** · "
            f"HTTP `{provenance.get('http_status', 'N/A')}` · "
            f"SHA-256 `{provenance.get('raw_response_sha256', '')}` · "
            f"lấy lúc `{provenance.get('retrieved_at_utc', '')}`.",
            icon=":material/verified:",
        )
    artifacts_display = artifacts.copy()
    if not artifacts_display.empty:
        artifacts_display["Trạng thái"] = artifacts_display["Trạng thái"].map(
            lambda value: STATUS_LABELS.get(value, value)
        )
    st.dataframe(
        artifacts_display,
        hide_index=True,
        column_config={
            "Kích thước (KB)": st.column_config.NumberColumn(format="%.1f KB"),
        },
    )

    docs = bundle["documentation"]
    if docs["group_report_placeholders"] or docs["individual_report_placeholders"]:
        st.warning(
            "`report/group_report.md` và `report/individual_report.md` vẫn là template. "
            "Cần điền thông tin nhóm, ownership và nhận xét cá nhân trước khi nộp.",
            icon=":material/edit_note:",
        )

    scenarios = bundle["corruption_log"].get("scenarios", [])
    if scenarios:
        scenario_df = pd.DataFrame(
            [
                {
                    "Kịch bản": SCENARIO_LABELS.get(
                        item.get("scenario"), item.get("scenario")
                    ),
                    "Mã bài báo": ", ".join(item.get("paper_ids", [])),
                    "Số dòng bị tác động": item.get("rows_affected", 0),
                    "Thay đổi": json.dumps(item.get("changes", {}), ensure_ascii=False),
                }
                for item in scenarios
            ]
        )
        with st.container(border=True):
            st.subheader("Nhật ký kiểm toán dữ liệu nhiễu")
            st.dataframe(scenario_df, hide_index=True)

    with st.expander("Báo cáo đối chứng", icon=":material/description:"):
        st.markdown(bundle["reports"]["Baseline"] or "Thiếu báo cáo")
        st.download_button(
            "Tải báo cáo đối chứng",
            bundle["reports"]["Baseline"],
            file_name="phase1_report.md",
            mime="text/markdown",
            icon=":material/download:",
            on_click="ignore",
        )
    with st.expander(
        "Báo cáo dữ liệu nhiễu và phục hồi", icon=":material/compare_arrows:"
    ):
        st.markdown(bundle["reports"]["Corruption"] or "Thiếu báo cáo")
        st.download_button(
            "Tải báo cáo so sánh",
            bundle["reports"]["Corruption"],
            file_name="corruption_report.md",
            mime="text/markdown",
            icon=":material/download:",
            on_click="ignore",
        )


with st.container(
    horizontal=True,
    horizontal_alignment="distribute",
    vertical_alignment="center",
):
    st.title(":material/monitoring: Giám sát dữ liệu RAG")
    if st.button("Làm mới tệp minh chứng", icon=":material/refresh:", type="tertiary"):
        st.cache_data.clear()
        st.rerun()

st.caption(
    "Bảng điều khiển minh chứng cho quy trình Crossref → làm sạch → ChromaDB → đánh giá → gây nhiễu → phục hồi."
)

bundle = load_artifacts(str(PROJECT_DIR))

with st.sidebar:
    st.subheader("Bộ lọc")
    selected_state = st.segmented_control(
        "Trạng thái dữ liệu",
        list(STATES),
        default="Baseline",
        required=True,
        key="dataset_state",
        format_func=lambda state: STATE_LABELS[state],
    )
    search_text = st.text_input(
        "Tìm trong kho dữ liệu",
        placeholder="Tiêu đề, DOI, tác giả…",
        key="corpus_search",
    )
    st.caption(
        f"Mô hình biểu diễn: `{bundle['settings']['embedding_model']}`  \n"
        f"Số kết quả truy xuất: `{bundle['settings']['top_k']}` · Ngưỡng tươi mới: `{bundle['settings']['freshness_threshold_days']} ngày`"
    )
    st.code(
        "python script/run_phase1.py\npython script/run_corruption_flow.py",
        language="powershell",
    )

view = st.segmented_control(
    "Chế độ xem",
    ["Tổng quan", "Chất lượng dữ liệu", "Đánh giá", "Kho dữ liệu", "Kiểm toán"],
    default="Tổng quan",
    required=True,
    key="dashboard_view",
    width="stretch",
)

if bundle["artifacts"]["Trạng thái"].ne("PASS").any():
    st.warning(
        "Một số tệp minh chứng đang thiếu. Hãy chạy lại quy trình đối chứng và quy trình gây nhiễu trước khi kết luận.",
        icon=":material/warning:",
    )

if view == "Tổng quan":
    render_overview(bundle)
elif view == "Chất lượng dữ liệu":
    render_quality(bundle, selected_state or "Baseline")
elif view == "Đánh giá":
    render_evaluation(bundle)
elif view == "Kho dữ liệu":
    render_corpus(bundle, selected_state or "Baseline", search_text)
else:
    render_audit(bundle)
