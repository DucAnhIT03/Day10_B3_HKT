from __future__ import annotations

import json
from pathlib import Path
import re

import pandas as pd
import streamlit as st

from dashboard.data import STATES, load_dashboard_artifacts


PROJECT_DIR = Path(__file__).resolve().parent

st.set_page_config(
    page_title="RAG data observability",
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


def status_badge(label: str, status: str) -> None:
    passed = status == "PASS"
    st.badge(
        f"{label}: {status or 'UNKNOWN'}",
        icon=":material/check_circle:" if passed else ":material/error:",
        color="green" if passed else "red",
    )


def quality_failed_checks(payload: dict) -> list[str]:
    return [
        str(check.get("name", "unknown"))
        for check in payload.get("checks", [])
        if not check.get("success")
    ]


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
            help="Số paper sau cleaning ở baseline.",
        )
        st.metric(
            "Câu hỏi frozen",
            len(bundle["test_set"]),
            border=True,
            help="Cùng một test set được dùng cho cả ba trạng thái.",
        )
        st.metric(
            "Retrieval sau repair",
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
            "Token F1 sau repair",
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
            status_badge(state, bundle["quality"][state].get("status", "UNKNOWN"))

    comparison = pd.DataFrame(
        [
            {
                "Trạng thái": state,
                "Retrieval hit rate": metric_value(metrics[state], "retrieval_hit_rate"),
                "Mean token F1": metric_value(metrics[state], "mean_token_f1"),
                "Judge accuracy": metric_value(metrics[state], "judge_accuracy"),
                "Mean judge score": metric_value(metrics[state], "mean_judge_score"),
            }
            for state in STATES
        ]
    )

    chart_col, table_col = st.columns([1.15, 1], vertical_alignment="top")
    with chart_col:
        with st.container(border=True):
            st.subheader("Tác động lên retrieval và answer quality")
            st.bar_chart(
                comparison,
                x="Trạng thái",
                y=["Retrieval hit rate", "Mean token F1"],
                y_label="Điểm (0–1)",
                height=340,
            )
    with table_col:
        with st.container(border=True):
            st.subheader("Bảng metrics ba trạng thái")
            st.dataframe(
                comparison,
                hide_index=True,
                height=340,
                column_config={
                    "Retrieval hit rate": st.column_config.ProgressColumn(
                        min_value=0.0, max_value=1.0, format="percent"
                    ),
                    "Mean token F1": st.column_config.ProgressColumn(
                        min_value=0.0, max_value=1.0, format="percent"
                    ),
                    "Judge accuracy": st.column_config.ProgressColumn(
                        min_value=0.0, max_value=1.0, format="percent"
                    ),
                    "Mean judge score": st.column_config.NumberColumn(format="%.2f / 5"),
                },
            )
            st.caption(
                f"Judge mode: `{baseline.get('judge_mode', 'unknown')}`. "
                "Nếu chưa cấu hình LLM, điểm judge dùng heuristic fallback."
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
            f"- Corruption làm retrieval giảm **{retrieval_drop:.1%}** và Token F1 giảm **{token_drop:.1%}**.\n"
            "- Repair từ raw snapshot phục hồi metrics và observability về baseline.\n"
            "- Frozen evaluation set giữ nguyên nên phép so sánh không bị moving target."
        )


def render_quality(bundle: dict, selected_state: str) -> None:
    quality = bundle["quality"][selected_state]
    freshness = bundle["freshness"][selected_state]
    status_badge("Data quality", quality.get("status", "UNKNOWN"))
    status_badge("Freshness", freshness.get("status", "UNKNOWN"))

    with st.container(horizontal=True):
        st.metric(
            "Tổng bản ghi",
            quality.get("total_rows", 0),
            border=True,
        )
        st.metric(
            "Quality checks PASS",
            f"{sum(check.get('success', False) for check in quality.get('checks', []))}/{len(quality.get('checks', []))}",
            border=True,
        )
        st.metric(
            "Stale rows",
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
        st.warning("Chưa có quality artifact cho trạng thái này.", icon=":material/warning:")
        return
    checks["observed"] = checks["observed"].map(
        lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True)
        if isinstance(value, (dict, list))
        else str(value)
    )
    with st.container(border=True):
        st.subheader(f"Quality contract · {selected_state}")
        st.dataframe(
            checks[["name", "dimension", "status", "observed", "expected"]],
            hide_index=True,
            column_config={
                "name": st.column_config.TextColumn("Check", pinned=True),
                "dimension": st.column_config.TextColumn("Dimension"),
                "status": st.column_config.TextColumn("Status"),
                "observed": st.column_config.TextColumn("Observed", width="large"),
                "expected": st.column_config.TextColumn("Expected", width="medium"),
            },
        )

    overview = pd.DataFrame(
        [
            {
                "Trạng thái": state,
                "Quality": bundle["quality"][state].get("status", "UNKNOWN"),
                "Failed checks": ", ".join(quality_failed_checks(bundle["quality"][state])) or "None",
                "Freshness": bundle["freshness"][state].get("status", "UNKNOWN"),
                "Stale rows": bundle["freshness"][state].get("stale_rows", 0),
                "Maximum age": bundle["freshness"][state].get("maximum_age_days", 0),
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
        st.error("Không tìm thấy frozen evaluation set.", icon=":material/error:")
        return
    item_by_id = {str(item["id"]): item for item in test_set}
    selected_id = st.selectbox("Chọn câu hỏi", list(item_by_id), key="evaluation_question")
    item = item_by_id[selected_id]
    st.markdown(f"### {item['question']}")
    st.caption("Ground-truth document: " + ", ".join(item["ground_truth_doc_ids"]))
    with st.container(border=True):
        st.markdown("**Ground truth**")
        st.write(item["ground_truth"])

    rows = []
    answer_by_state: dict[str, dict] = {}
    for state in STATES:
        state_answers = {str(answer["id"]): answer for answer in bundle["answers"][state]}
        answer = state_answers.get(selected_id, {})
        answer_by_state[state] = answer
        rows.append(
            {
                "Trạng thái": state,
                "Câu trả lời": answer.get("answer", "Missing"),
                "Retrieval hit": bool(answer.get("retrieval_hit", False)),
                "Token F1": metric_value(answer, "token_f1"),
                "Judge score": answer.get("judge", {}).get("score", 0),
                "Top document": (answer.get("retrieved_doc_ids") or [""])[0],
            }
        )
    st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        column_config={
            "Câu trả lời": st.column_config.TextColumn(width="large"),
            "Retrieval hit": st.column_config.CheckboxColumn(),
            "Token F1": st.column_config.ProgressColumn(
                min_value=0.0, max_value=1.0, format="percent"
            ),
            "Judge score": st.column_config.ProgressColumn(min_value=0, max_value=5),
        },
    )

    for state in STATES:
        answer = answer_by_state[state]
        with st.expander(f"Retrieved context · {state}", icon=":material/manage_search:"):
            st.write("Document IDs:", answer.get("retrieved_doc_ids", []))
            contexts = answer.get("retrieved_contexts", [])
            st.caption(contexts[0][:1200] + ("…" if contexts and len(contexts[0]) > 1200 else "") if contexts else "No context")


def render_corpus(bundle: dict, selected_state: str, search_text: str) -> None:
    df = bundle["datasets"][selected_state].copy()
    if df.empty:
        st.error("Không tìm thấy dataset cho trạng thái này.", icon=":material/error:")
        return
    if search_text.strip():
        columns = [column for column in ("paper_id", "title", "authors_joined", "summary") if column in df]
        searchable = df[columns].fillna("").astype(str).agg(" ".join, axis=1)
        df = df[searchable.str.contains(re.escape(search_text.strip()), case=False, regex=True)]

    summaries = df.get("summary", pd.Series("", index=df.index)).fillna("").astype(str)
    paper_ids = df.get("paper_id", pd.Series("", index=df.index)).astype(str)
    ages = pd.to_numeric(df.get("age_days", pd.Series(0, index=df.index)), errors="coerce")
    embeddings = df.get("text_for_embedding", pd.Series("", index=df.index)).astype(str)
    with st.container(horizontal=True):
        st.metric("Bản ghi hiển thị", len(df), border=True)
        st.metric("Summary rỗng", int(summaries.str.strip().eq("").sum()), border=True)
        st.metric("Duplicate IDs", int(paper_ids.duplicated().sum()), border=True)
        st.metric(
            "Stale rows",
            int((ages > bundle["settings"]["freshness_threshold_days"]).sum()),
            border=True,
        )
        st.metric(
            "Noisy rows",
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
            "paper_id": st.column_config.TextColumn("Paper ID", pinned=True),
            "title": st.column_config.TextColumn("Title", width="large"),
            "authors_joined": st.column_config.TextColumn("Authors", width="medium"),
            "published": st.column_config.DateColumn("Published", format="YYYY-MM-DD"),
            "age_days": st.column_config.NumberColumn("Age days", format="%d"),
            "summary_chars": st.column_config.NumberColumn("Summary chars", format="%d"),
            "abs_url": st.column_config.LinkColumn("Source"),
        },
    )


def render_audit(bundle: dict) -> None:
    artifacts = bundle["artifacts"]
    available = int(artifacts["Trạng thái"].eq("PASS").sum()) if not artifacts.empty else 0
    with st.container(horizontal=True):
        st.metric("Artifacts có sẵn", f"{available}/{len(artifacts)}", border=True)
        st.metric(
            "Corruption scenarios",
            bundle["corruption_log"].get("scenario_count", 0),
            border=True,
        )
        st.metric(
            "Ground-truth overlap",
            len(bundle["corruption_log"].get("overlap_ground_truth_doc_ids", [])),
            border=True,
        )
    st.dataframe(
        artifacts,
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
                    "Scenario": item.get("scenario"),
                    "Paper IDs": ", ".join(item.get("paper_ids", [])),
                    "Rows affected": item.get("rows_affected", 0),
                    "Changes": json.dumps(item.get("changes", {}), ensure_ascii=False),
                }
                for item in scenarios
            ]
        )
        with st.container(border=True):
            st.subheader("Corruption audit log")
            st.dataframe(scenario_df, hide_index=True)

    with st.expander("Baseline report", icon=":material/description:"):
        st.markdown(bundle["reports"]["Baseline"] or "Report missing")
        st.download_button(
            "Tải baseline report",
            bundle["reports"]["Baseline"],
            file_name="phase1_report.md",
            mime="text/markdown",
            icon=":material/download:",
            on_click="ignore",
        )
    with st.expander("Corruption report", icon=":material/compare_arrows:"):
        st.markdown(bundle["reports"]["Corruption"] or "Report missing")
        st.download_button(
            "Tải comparison report",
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
    st.title(":material/monitoring: RAG data observability")
    if st.button("Làm mới artifacts", icon=":material/refresh:", type="tertiary"):
        st.cache_data.clear()
        st.rerun()

st.caption(
    "Evidence dashboard cho pipeline Crossref → cleaning → ChromaDB → evaluation → corruption → repair."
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
    )
    search_text = st.text_input(
        "Tìm trong corpus",
        placeholder="Title, DOI, author…",
        key="corpus_search",
    )
    st.caption(
        f"Embedding: `{bundle['settings']['embedding_model']}`  \n"
        f"Top-k: `{bundle['settings']['top_k']}` · Freshness: `{bundle['settings']['freshness_threshold_days']} ngày`"
    )
    st.code(
        "python script/run_phase1.py\npython script/run_corruption_flow.py",
        language="powershell",
    )

view = st.segmented_control(
    "Chế độ xem",
    ["Tổng quan", "Chất lượng dữ liệu", "Evaluation", "Corpus", "Audit"],
    default="Tổng quan",
    required=True,
    key="dashboard_view",
    width="stretch",
)

if bundle["artifacts"]["Trạng thái"].ne("PASS").any():
    st.warning(
        "Một số artifact đang thiếu. Chạy lại baseline và corruption flow trước khi kết luận.",
        icon=":material/warning:",
    )

if view == "Tổng quan":
    render_overview(bundle)
elif view == "Chất lượng dữ liệu":
    render_quality(bundle, selected_state or "Baseline")
elif view == "Evaluation":
    render_evaluation(bundle)
elif view == "Corpus":
    render_corpus(bundle, selected_state or "Baseline", search_text)
else:
    render_audit(bundle)
