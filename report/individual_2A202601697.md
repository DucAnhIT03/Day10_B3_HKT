# Báo cáo cá nhân — Nguyễn Huy Tỏa

## 1. Thông tin

| Trường | Nội dung |
|---|---|
| Họ tên | Nguyễn Huy Tỏa |
| MSSV | 2A202601697 |
| Vai trò | Integration & comparison owner |
| Module | `src/pipelines/phase1.py`, `src/pipelines/corruption_flow.py` |
| Artifact chính | baseline/repaired/corrupted metrics, answers, comparison reports |
| Ngày xác nhận | 2026-08-06 |

## 2. Phạm vi và kết quả bàn giao

Tôi nối các module thành baseline pipeline và corruption flow. Pipeline kiểm tra artifact C2, làm sạch, build embedding index, load hoặc tạo frozen test set, evaluate, chạy quality/freshness và sinh report. Corruption flow đọc đúng CSV đã ghi, rebuild index lỗi, đánh giá trên test set cũ, repair từ raw records, rebuild lại và sinh bảng ba trạng thái.

| Nhiệm vụ | Bằng chứng |
|---|---|
| Baseline orchestration | `data/reports/phase1_report.md`, `baseline_metrics.json` |
| Corrupted evaluation | `corrupted_metrics.json`, `corrupted_answers.json` |
| Raw-snapshot repair | `papers_repaired.csv/.json`, `repaired_metrics.json` |
| Three-state comparison | `data/reports/corruption_report.md` |
| Frozen contract guard | baseline dừng nếu ground-truth ID thiếu |

## 3. Cách triển khai

`phase1.main` dùng raw snapshot nếu đã đủ provenance; chỉ refresh Crossref khi snapshot thiếu hoặc có cờ chủ động. `corruption_flow.main` lấy `target_doc_ids` từ `test_set.json`, ghi corrupted CSV rồi đọc lại CSV để đánh giá đúng artifact đã persist. Repair gọi `load_raw_records` và `build_clean_dataframe` với `run_date` mới, sau đó build collection `papers-repaired`. Các gate cuối flow yêu cầu corrupted quality/freshness phải FAIL và repaired phải PASS.

## 4. Quyết định kỹ thuật và lỗi đã xử lý

- **Quyết định:** repair từ raw snapshot, không fetch lại API. Điều này giữ nguyên bằng chứng C2 và tránh Crossref thay đổi làm kết quả repair không so sánh được.
- **Lỗi:** môi trường không có LLM credential. Tôi giữ pipeline chạy bằng cách để judge `not_configured`, không gán điểm heuristic; retrieval và Token F1 vẫn có giá trị.
- **Xác minh:** baseline `1.0000/1.0000`, corrupted `0.5714/0.3099`, repaired `1.0000/1.0000`; quality PASS/FAIL/PASS. `python -m pytest -q`: 6 passed.

## 5. Hiểu biết end-to-end

Pipeline chỉ tạo test set nếu file chưa tồn tại; nếu đã frozen thì validate schema và doc IDs. Vì vậy cả ba trạng thái dùng cùng 7 câu hỏi, ground truth và metric code. `retrieval_hit_rate` đo việc candidate top-k chứa ground-truth ID, còn Token F1 đo overlap token giữa answer và reference.

## 6. Phân tích kết quả

Repair phục hồi 0.4286 điểm retrieval và 0.6901 điểm Token F1 so với trạng thái corrupted. Việc rebuild index là bắt buộc vì vector store được tạo từ content lỗi; chỉ sửa CSV mà không index lại sẽ không phản ánh dữ liệu sửa.

## 7. Hướng cải thiện và cam kết

Có thể bổ sung run manifest ghi git commit, dependency hash và latency của từng stage. Tôi đã kiểm tra đường dẫn report/metrics và không đưa secret vào pipeline hay báo cáo.

