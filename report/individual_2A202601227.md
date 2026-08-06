# Báo cáo cá nhân — Phan Văn Hiếu

## 1. Thông tin

| Trường | Nội dung |
|---|---|
| Họ tên | Phan Văn Hiếu |
| MSSV | 2A202601227 |
| Vai trò | Data observability owner |
| Module | `src/observability/quality.py`, `src/observability/reporting.py` |
| Artifact chính | `data/quality/*.json`, `data/reports/*.md` |
| Ngày xác nhận | 2026-08-06 |

## 2. Phạm vi và kết quả bàn giao

Tôi xây dựng các check deterministic cho volume, completeness, uniqueness, summary validity và publication freshness; đồng thời viết report Markdown từ JSON đã lưu. Các check được chạy độc lập trên baseline, corrupted và repaired để không nhầm dữ liệu lỗi với trạng thái nguồn.

| Nhiệm vụ | Bằng chứng |
|---|---|
| Completeness cho 5 trường bắt buộc | `baseline_quality.json`: 24/24 ở mọi trường |
| ID uniqueness | baseline/repaired 0 duplicate; corrupted 1 duplicate |
| Summary threshold | baseline/repaired 0 short, min 826; corrupted 1 short |
| Freshness | 175 → 9714 → 175 ngày; PASS → FAIL → PASS |
| Markdown reporting | `phase1_report.md`, `corruption_report.md` |

## 3. Cách triển khai

`run_data_quality_checks` tạo payload gồm `name`, `dimension`, `status`, `observed`, `expected`, sau đó ghi JSON. Completeness dùng mask non-blank; uniqueness chuẩn hóa `paper_id` casefold trước khi đếm duplicate; validity đo summary dưới 100 ký tự; freshness kiểm tra `age_days` không thiếu và không vượt 180. `build_freshness_report` lưu latest/oldest published, maximum age, stale rows và status. Reporting dùng cùng payload persisted để bảng Markdown không lệch với metric.

## 4. Quyết định kỹ thuật và lỗi đã xử lý

- **Quyết định:** để corrupted quality FAIL thay vì lọc lại lỗi trước khi check. Như vậy báo cáo đo đúng mức hỏng của artifact persisted.
- **Lỗi:** ban đầu dễ lẫn `None`, chuỗi rỗng và giá trị ngày không parse được. Tôi dùng mask non-blank và `pd.to_datetime(..., errors="coerce", utc=True)` rồi ghi rõ missing rows.
- **Xác minh:** `data/quality/baseline_quality.json` và `repaired_quality.json` có `success=true`; `corrupted_quality.json` có `success=false` với đúng 4 check fail. `python -m pytest -q` đạt 6 passed.

## 5. Hiểu biết end-to-end

Quality chạy sau khi pipeline ghi clean/corrupted/repaired dataframe, còn freshness là một lát cắt chuyên biệt theo ngày xuất bản. Cả hai không sửa dữ liệu; chúng chỉ phát tín hiệu để orchestration quyết định dừng hay tiếp tục. Frozen test set giữ nguyên để quality signal và RAG metrics có cùng mẫu so sánh.

## 6. Phân tích kết quả

Corrupted có summary completeness 23/24, duplicate ID 1, short summary 1 và stale row 1; đây là bằng chứng trực tiếp cho các kịch bản corruption. Sau repair từ raw snapshot, mọi check về PASS. Vì quality và freshness phục hồi cùng lúc với retrieval/Token F1 nên kết luận repair được hỗ trợ bởi cả observability và RAG artifacts.

## 7. Hướng cải thiện và cam kết

Hướng tiếp theo là thêm ngưỡng cảnh báo theo tỷ lệ, trend theo nhiều lần chạy và xuất Great Expectations validation result. Tôi không ghi secret trong báo cáo; mọi kết luận đều đối chiếu JSON thực tế.

