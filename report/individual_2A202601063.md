# Báo cáo cá nhân — Nguyễn Đức Anh

## 1. Thông tin

| Trường | Nội dung |
|---|---|
| Họ tên | Nguyễn Đức Anh |
| MSSV | 2A202601063 |
| Vai trò | Source ingestion / Crossref owner |
| Module | `src/ingestion/crossref.py` |
| Artifact chính | `data/raw/crossref_response.json`, `crossref_records.json`, `crossref_provenance.json` |
| Ngày xác nhận | 2026-08-06 |

## 2. Phạm vi và kết quả bàn giao

Tôi phụ trách kết nối Crossref REST API, parse dữ liệu về `PaperRecord`, lọc bản ghi thiếu title/abstract-description, xử lý nested author và lưu snapshot audit. API thật trả HTTP 200 với 24 item; sau parse có 24 `PaperRecord`. Provenance ghi query, filter, thời điểm lấy, status, số lượng và SHA-256 của raw response/parsed records.

| Nhiệm vụ | Output | Xác minh |
|---|---|---|
| Gọi Crossref `/works` | Response gốc | `crossref_provenance.json`, HTTP 200 |
| Retry/backoff | 429/500/502/503/504, tối đa 5 attempt | `crossref.py`, test suite |
| Parse flat record | 24 record có DOI/title/summary/date | `crossref_records.json` |
| Flatten author/category đầu vào | list chuỗi ổn định | `PaperRecord` contract |
| Giữ provenance | hash và request URL | `crossref_provenance.json` |

## 3. Cách triển khai

`fetch_source_records` gửi query `agentic retrieval augmented generation large language model`, `rows=24`, filter `from-pub-date:2026-02-07,has-abstract:true`. Khi gặp lỗi tạm thời, code đọc `Retry-After`; nếu không có thì dùng exponential backoff và dừng sau 5 lần. Body bytes được ghi trước khi parse để file raw phản ánh đúng entity HTTP. `parse_crossref_payload` ưu tiên `abstract`, fallback sang `description`, bỏ markup-only field, chọn DOI làm `paper_id`, lấy ngày theo thứ tự published-print/online/published/issued/created và lọc duplicate ID.

## 4. Quyết định kỹ thuật và lỗi đã xử lý

- **Quyết định:** giữ cả response raw và records phẳng. Chỉ lưu records sẽ tiện xử lý nhưng mất bằng chứng audit; giữ raw giúp repair/reproduce mà không gọi lại API.
- **Lỗi/risks:** Crossref có thể trả abstract dạng XML hoặc author dạng dict nested. Tôi dùng `_as_text`, kiểm tra visible text và `_parse_authors` để tránh lưu markup rác hoặc tên trống.
- **Xác minh:** `python -m pytest -q` cho 6 test PASS; provenance có `raw_item_count=24`, `parsed_record_count=24`, `http_status=200`.

## 5. Hiểu biết end-to-end

Snapshot của tôi là input cho cleaning owner. Cleaning tạo `text_for_embedding`; index owner dùng trường đó để embedding và Chroma. Evaluation đối chiếu các doc ID lấy từ snapshot với frozen test set. Quality kiểm tra completeness/uniqueness sau cleaning. Repair phải đọc `crossref_records.json` của snapshot này thay vì fetch API mới, vì API sống có thể thay đổi record và làm mất tính so sánh.

## 6. Phân tích kết quả

Baseline 24 record đạt `retrieval_hit_rate=1.0000`, `mean_token_f1=1.0000`. Corruption giảm lần lượt còn `0.5714` và `0.3099`; repaired trở lại `1.0000`. Các chỉ số này xác nhận raw snapshot và schema ingestion đủ ổn định để downstream tái lập kết quả.

## 7. Hướng cải thiện và cam kết

Có thể bổ sung cache HTTP có điều kiện, lưu response headers đầy đủ hơn và kiểm tra schema Crossref theo version. Tôi đã kiểm tra source/report không chứa API key; `.env.example` chỉ dùng placeholder. Nội dung này phản ánh đúng phần ingestion tôi phụ trách và đã được đối chiếu với artifact thực tế.

