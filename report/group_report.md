# Group Report — Day 10: Data Pipeline & Data Observability

## 1. Thông tin bài nộp

| Thông tin | Nội dung |
| --- | --- |
| Khóa/Lớp | K3 |
| Tên nhóm | B3_HKT |
| Repository | https://github.com/DucAnhIT03/Day10_B3_HKT |
| Ngày hoàn thành | 2026-08-06 |

### Thành viên và phân công

| STT | Họ và tên | MSSV | Vai trò chính | Module/deliverable sở hữu |
| --: | --- | --- | --- | --- |
| 1 | Nguyễn Đức Anh | 2A202601063 | Source Ingestion | `src/ingestion/crossref.py` |
| 2 | Tạ Long Khánh | 2A202601197 | Cleaning & Test Set | `src/ingestion/cleaning.py`, `src/evaluation/testset.py` |
| 3 | Phan Văn Hiếu | 2A202601227 | Observability | `src/observability/quality.py`, `src/observability/reporting.py` |
| 4 | Vũ Đăng Huy | 2A202601761 | Corruption & Repair | `src/ingestion/corruption.py` |
| 5 | Nguyễn Huy Tỏa | 2A202601697 | Integration & Comparison | `src/pipelines/phase1.py`, `src/pipelines/corruption_flow.py` |

## 2. Tóm tắt kết quả

Nhóm đã hoàn thành pipeline end-to-end từ Crossref đến đánh giá RAG, kiểm tra observability, gây lỗi có kiểm soát, repair từ raw snapshot và so sánh ba trạng thái. Baseline sử dụng 24 bản ghi sạch và một evaluation set đóng băng gồm 7 câu hỏi trên 3 tài liệu ground truth. Pipeline tạo đủ raw response/records, CSV/JSON sạch, ChromaDB và embedding manifest, metrics, answers, quality/freshness JSON và báo cáo Markdown. Ở baseline, `retrieval_hit_rate`, `mean_token_f1` và `judge_accuracy` đều đạt 1.0000; 9/9 quality checks PASS và không có bản ghi stale. Corruption tác động trực tiếp đến frozen ground-truth documents bằng cách xóa một tài liệu, xóa summary, đổi ngày về năm 2000, thêm noise và tạo duplicate. Trạng thái lỗi làm hit rate giảm còn 0.5714, F1 còn 0.3099, 4/9 quality checks FAIL và freshness FAIL. Repair chạy lại cleaning từ `data/raw/crossref_records.json`, không fetch API mới, đã phục hồi toàn bộ metrics và observability gates về mức baseline. Giới hạn chính là LLM judge không khả dụng trong lần tái hiện nên hệ thống dùng heuristic fallback; Ragas cũng chưa được bật. Việc tải MiniLM lần đầu phụ thuộc mạng/cache Hugging Face và cần chế độ offline sau khi model đã được cache.

## 3. Kiến trúc và luồng dữ liệu

```text
Crossref API
    -> data/raw/crossref_response.json + crossref_records.json
    -> cleaning + stable paper_id
    -> papers_clean.csv/json
    -> MiniLM embeddings + ChromaDB index
    -> frozen test_set.json
    -> baseline evaluation + quality/freshness
    -> controlled corruption overlapping ground-truth documents
    -> corrupted index + evaluation + observability
    -> re-clean immutable raw snapshot
    -> repaired index + evaluation + observability
    -> corruption_report.md
```

### Trách nhiệm của từng khối

| Khối | Input | Xử lý chính | Output/artifact | Owner |
| --- | --- | --- | --- | --- |
| Ingestion | Crossref `/works` | Query/filter, retry/backoff, parse phẳng | `data/raw/crossref_response.json`, `crossref_records.json` | Nguyễn Đức Anh |
| Cleaning | Raw `PaperRecord` | Bỏ record lỗi, strip markup, chuẩn hóa list/date, deduplicate | `data/clean/papers_clean.csv`, `.json` | Tạ Long Khánh |
| Embedding/index | `text_for_embedding` | MiniLM 384 chiều, Chroma cosine | `data/embeddings/`, `data/chroma/` | Nguyễn Huy Tỏa (tích hợp) |
| Evaluation | Clean data và frozen test | Tạo 7 câu factual; hit rate, token F1, judge | `data/eval/test_set.json`, `data/results/*metrics.json` | Tạ Long Khánh; Nguyễn Huy Tỏa tích hợp |
| Observability | DataFrame từng trạng thái | Completeness, uniqueness, validity, freshness | `data/quality/`, `data/reports/` | Phan Văn Hiếu |
| Corruption/repair | Clean baseline, frozen IDs, raw snapshot | 5 corruption; repair bằng re-clean raw | `papers_corrupted.*`, `papers_repaired.*`, corruption log | Vũ Đăng Huy |
| Orchestration | Tất cả module và contracts | Điều phối C3/C4, gate artifact, re-index, so sánh | `phase1_report.md`, `corruption_report.md` | Nguyễn Huy Tỏa |

## 4. Cách tái hiện kết quả

### Cấu hình không chứa secret

| Biến/cấu hình | Giá trị sử dụng |
| --- | --- |
| `LLM_PROVIDER` | `gemini`; lần kiểm chứng dùng heuristic fallback vì judge không khả dụng |
| `LLM_MODEL` | `gemini-2.5-flash` |
| Embedding model | `sentence-transformers/all-MiniLM-L6-v2` (384 chiều) |
| Số lượng Crossref records | 24 |
| Retrieval `top_k` | 4 |
| Freshness threshold | 180 ngày |
| Random seed | N/A; test set và corruption được chọn theo thứ tự xác định |

### Lệnh cài đặt

```powershell
python -m pip install -e .
```

### Lệnh chạy

```powershell
.\.venv\Scripts\python.exe .\script\run_phase1.py
.\.venv\Scripts\python.exe .\script\run_corruption_flow.py
```

Khi model đã có trong cache và cần kiểm chứng hoàn toàn offline:

```powershell
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
.\.venv\Scripts\python.exe .\script\run_corruption_flow.py
```

### Kết quả tái hiện

| Lệnh | Trạng thái | Thời điểm chạy gần nhất (UTC) | Bằng chứng |
| --- | --- | --- | --- |
| Baseline pipeline | Thành công | 2026-08-06 02:59:24 | `data/reports/phase1_report.md`, `data/results/baseline_metrics.json` |
| Corruption flow | Thành công | 2026-08-06 03:01:01 | `data/reports/corruption_report.md`, ba file metrics |

## 5. Ingestion, cleaning và data contract

### Nguồn dữ liệu

| Thuộc tính | Giá trị |
| --- | --- |
| Source | `https://api.crossref.org/works` |
| Query/filter | `agentic retrieval augmented generation large language model`; `from-pub-date:2026-02-07,has-abstract:true` |
| Thời điểm snapshot gần nhất | 2026-08-06 02:48:13 UTC |
| Số record nhận được | 24 parsed records |
| Retry/backoff | Tối đa 5 lần cho 429/500/502/503/504; ưu tiên `Retry-After`, nếu thiếu dùng exponential backoff |

### Raw và clean schema

| Trường | Kiểu dữ liệu | Bắt buộc? | Ý nghĩa | Xử lý khi thiếu/sai |
| --- | --- | --- | --- | --- |
| `paper_id` | string | Có | DOI hoặc URL ổn định, document ID | Bỏ record rỗng; deduplicate không phân biệt hoa/thường |
| `title` | string | Có | Tiêu đề bài báo | Strip HTML/XML; bỏ record rỗng |
| `summary` | string | Có | Abstract/description | Strip markup; bỏ nếu dưới 100 ký tự |
| `published` | `YYYY-MM-DD` | Có theo quality gate | Ngày xuất bản | Parse UTC; giá trị lỗi thành rỗng và gate FAIL |
| `authors_joined` | string | Không | Danh sách tác giả nối bằng dấu phẩy | List rỗng trở thành chuỗi rỗng |
| `categories_joined` | string | Không | Danh sách chủ đề nối bằng dấu phẩy | List rỗng trở thành chuỗi rỗng |
| `age_days` | integer | Có theo freshness gate | Số ngày từ published đến run date | Không parse được thành null và gate FAIL |
| `text_for_embedding` | string | Có | Văn bản đưa vào MiniLM | Tạo lại từ title/authors/summary |
| `abs_url`, `pdf_url` | string | Không | Liên kết nguồn/ PDF | Chuẩn hóa khoảng trắng; cho phép rỗng |

### Quy tắc cleaning

| Quy tắc | Quality dimension | Số record bị tác động trong snapshot | Cách xác minh |
| --- | --- | ---: | --- |
| Bỏ title rỗng hoặc summary dưới 100 ký tự | Completeness/validity | 0 | Raw 24 → clean 24; minimum summary 826 ký tự |
| Loại HTML/XML khỏi title và summary | Validity | 24 | Đối chiếu raw/clean; raw có markup ở 24 record |
| Deduplicate `paper_id` và cặp title-summary | Uniqueness | 0 | 24 raw ID duy nhất, 24 clean ID duy nhất |
| Chuẩn hóa ngày và tính `age_days` | Freshness | 24 | `freshness_report.json` |

`paper_id` ưu tiên DOI đã chuyển lowercase, nếu không có thì dùng URL. `text_for_embedding` có mẫu `Title: ... | Authors: ... | Summary: ...`. `age_days` là chênh lệch giữa ngày chạy UTC và ngày xuất bản đã chuẩn hóa.

## 6. Evaluation setup

| Thành phần | Cấu hình thực tế |
| --- | --- |
| Số câu hỏi | 7 |
| `question_type` | `factual` |
| Ground-truth document ID | `paper_id` của clean record; 3 ID duy nhất trong 7 câu |
| Embedding model | `sentence-transformers/all-MiniLM-L6-v2` |
| Vector store/collection | Chroma cosine; `papers-baseline`, `papers-corrupted`, `papers-repaired` |
| Retrieval `top_k` | 4 |
| LLM provider/model | Gemini / `gemini-2.5-flash`; kết quả hiện tại dùng heuristic fallback judge |
| Test set dùng chung | `data/eval/test_set.json`; SHA-256 `036377B42E442681192F0C6DAA4EC21CA6DA9419EF923116012F8060C3BBAA43` |

Test set được tạo trước corruption và chỉ được đọc lại ở cả ba lần đánh giá. Giữ nguyên câu hỏi, ground truth và document IDs giúp chênh lệch metrics phản ánh thay đổi corpus/index thay vì thay đổi độ khó. Nếu ground-truth ID thiếu ở baseline hoặc repaired corpus, pipeline dừng; khi corruption cố ý xóa ID, câu hỏi vẫn được giữ và retrieval hit của câu tương ứng trở thành false. Repair phải dựng lại ID đó từ raw snapshot, không được âm thầm xóa câu hỏi hay thay ID. Validator C2 tại `script/validate_checkpoint_c2.py` đã PASS; evidence nằm ở `data/results/checkpoint_c2_validation.json` và `data/reports/checkpoint_c2_report.md`.

## 7. Kết quả baseline

### Artifact checklist

| Artifact | Đường dẫn | Trạng thái | Ghi chú |
| --- | --- | --- | --- |
| Raw response/records | `data/raw/` | Có | HTTP snapshot và 24 parsed records |
| Cleaned dataset | `data/clean/papers_clean.csv`, `.json` | Có | 24 records |
| Embedding manifest/index | `data/embeddings/papers_embeddings.json`, `data/chroma/` | Có | MiniLM + Chroma |
| Evaluation set | `data/eval/test_set.json` | Có | 7 frozen questions; C2 validator PASS |
| Baseline metrics/answers | `data/results/baseline_*.json` | Có | 7 samples |
| Quality/freshness | `data/quality/` | Có | 9/9 checks PASS, freshness PASS |
| Baseline report | `data/reports/phase1_report.md` | Có | Sinh tự động |

### Baseline metrics

| Metric | Giá trị | Diễn giải |
| --- | ---: | --- |
| `retrieval_hit_rate` | 1.0000 | Cả 7 câu đều truy xuất được ground-truth document trong top 4 |
| `mean_token_f1` | 1.0000 | Câu trả lời rule-based khớp hoàn toàn ground truth hiện tại |
| `judge_accuracy` | 1.0000 | 7/7 mẫu được heuristic judge đánh giá đúng |
| `mean_judge_score` | 5.0000 | Điểm trung bình tối đa theo fallback judge |
| Ragas | N/A | Chưa bật `RUN_RAGAS=1` |

## 8. Data quality và freshness

### Quality checks

| Check | Dimension | Ngưỡng | Kết quả baseline | Bằng chứng |
| --- | --- | --- | --- | --- |
| Row count | Volume | > 0 | PASS: 24 | `baseline_quality.json` |
| `paper_id`, title, summary, embedding text, published | Completeness | 100% non-blank | PASS: 24/24 mỗi cột | `baseline_quality.json` |
| `paper_id` uniqueness | Uniqueness | 0 duplicate | PASS: 0 | `baseline_quality.json` |
| Summary length | Validity | >= 100 ký tự | PASS: min 826 | `baseline_quality.json` |
| Publication freshness | Freshness | `age_days <= 180`, không null | PASS: max 175, stale 0 | `baseline_quality.json` |

### Freshness

| Thuộc tính | Giá trị |
| --- | --- |
| Freshness được đo tại | `papers_clean` bằng `published` và `age_days` |
| Timestamp mới nhất | 2026-08-01 |
| Ngưỡng freshness | 180 ngày |
| Trạng thái baseline | PASS/Fresh |
| Lý do | 24/24 có ngày hợp lệ, 0 stale, maximum age 175 ngày |

## 9. Corruption scenarios và repair

| Corruption | Cách tạo | Record bị tác động | Quality signal kỳ vọng | Tác động thực tế | Cách repair |
| --- | --- | ---: | --- | --- | --- |
| Blank summary | Đặt summary của frozen document thành rỗng | 1 | Completeness/validity FAIL | `summary_completeness`, `summary_min_length` FAIL | Re-clean raw snapshot |
| Stale date | Đổi published thành `2000-01-01`, age 9714 | 1 | Freshness FAIL | 1 stale row, max age 9714 | Khôi phục ngày từ raw |
| Add noise | Chèn 3479 ký tự noise vào embedding text | 2 | Semantic rank giảm | F1/hit rate giảm trong trạng thái tổng hợp | Tạo lại embedding text chuẩn |
| Duplicate | Nhân đôi record, giữ nguyên ID | 1 | Uniqueness FAIL | 1 duplicate row | Deduplicate khi re-clean |
| Drop ground-truth record | Xóa một frozen document | 1 | Retrieval miss | Hit rate giảm 1.0000 → 0.5714 | Dựng lại record từ raw |

Corruption log tại `data/results/corruption_log.json` có trạng thái đầy đủ: 5 scenarios, paper IDs, số dòng và tham số thay đổi; cả ba frozen ground-truth IDs đều overlap với corruption.

Repair không sửa trực tiếp file lỗi và không fetch API hiện tại. `corruption_flow.py` đọc immutable snapshot `data/raw/crossref_records.json`, chạy lại cùng `build_clean_dataframe`, rebuild collection `papers-repaired`, rồi đánh giá lại trên chính `data/eval/test_set.json`. Cách này phục hồi provenance và tránh source drift.

## 10. So sánh baseline, corrupted và repaired

| Metric/signal | Baseline | Corrupted | Repaired | Thay đổi do corruption | Mức phục hồi | Nhận xét |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `retrieval_hit_rate` | 1.0000 | 0.5714 | 1.0000 | -0.4286 | +0.4286 (100%) | Ground-truth bị xóa/noise làm retrieval miss |
| `mean_token_f1` | 1.0000 | 0.3099 | 1.0000 | -0.6901 | +0.6901 (100%) | Sai/mất context làm đáp án lệch ground truth |
| `judge_accuracy` | 1.0000 | 0.2857 | 1.0000 | -0.7143 | +0.7143 (100%) | Heuristic judge chỉ chấp nhận 2/7 câu corrupted |
| `mean_judge_score` | 5.0000 | 2.1429 | 5.0000 | -2.8571 | +2.8571 (100%) | Phục hồi về mức baseline |
| Quality checks | 9/9 PASS | 5/9 PASS | 9/9 PASS | 4 checks chuyển FAIL | 4/4 phục hồi | Bắt đúng blank, duplicate, short summary, stale |
| Freshness | PASS | FAIL | PASS | 1 stale row, max age 9714 | Phục hồi hoàn toàn | Raw date được khôi phục |

1. Xóa một frozen document, thêm noise và làm rỗng summary → quality/freshness chuyển FAIL → hit rate giảm 0.4286 và F1 giảm 0.6901.
2. Re-clean từ raw snapshot và rebuild index → 9/9 quality checks cùng freshness trở lại PASS → toàn bộ RAG metrics trở lại đúng baseline.

## 11. Vấn đề tích hợp quan trọng

- **Triệu chứng:** Luồng C4 lỗi `WinError 10013` khi `SentenceTransformer` gửi HEAD request tới Hugging Face dù model đã có trọng số trong cache.
- **Nguyên nhân:** Transformers kiểm tra metadata/adapter online khi khởi tạo; socket bị sandbox chặn. Đây không phải lỗi data contract hoặc ChromaDB.
- **Cách xử lý:** Cho phép tải MiniLM ở lần đầu, sau đó đặt `HF_HUB_OFFLINE=1` và `TRANSFORMERS_OFFLINE=1` để dùng cache. Judge được chạy ở heuristic fallback nhằm tránh phụ thuộc LLM bên ngoài trong lần xác minh.
- **Cách xác minh:** Chạy lại `script/run_corruption_flow.py`; kết quả `1.0000 → 0.5714 → 1.0000` và `PASS → FAIL → PASS`, báo cáo sinh lúc 03:01:01 UTC.

## 12. Giới hạn và hướng cải thiện

| Giới hạn hiện tại | Ảnh hưởng | Hướng cải thiện có thể kiểm chứng |
| --- | --- | --- |
| Judge dùng heuristic fallback, Ragas chưa chạy | Chưa có đánh giá ngữ nghĩa độc lập; baseline F1 1.0 có thể lạc quan | Cấu hình judge hợp lệ, bật `RUN_RAGAS=1`, so sánh thêm faithfulness/context recall |
| Test set chỉ có 7 câu trên 3 tài liệu và dùng tiêu đề chính xác | Phạm vi đánh giá hẹp, exact lookup làm baseline dễ | Mở rộng frozen set lên 10 câu đa dạng/paraphrase, giữ nguyên IDs và đo lại ba trạng thái |
| MiniLM cần tải/cache lần đầu | Tái hiện offline trên máy mới có thể thất bại | Tài liệu hóa bước pre-cache/model path và kiểm thử trên môi trường sạch |

## 13. Checklist trước khi nộp

- [x] Thông tin nhóm và repository chính xác theo dữ liệu hiện có.
- [x] Phân công khớp với module, artifact và kết quả thực tế.
- [x] Lệnh baseline và corruption flow đã được chạy lại ngày 2026-08-06.
- [x] Baseline, corrupted và repaired dùng cùng `data/eval/test_set.json`.
- [x] Bảng metrics khớp với các file trong `data/results/`.
- [x] Quality/freshness conclusions khớp với `data/quality/`.
- [x] Các đường dẫn báo cáo và artifact truy cập được.
- [ ] Tất cả thành viên hoàn thành báo cáo vai trò riêng.
- [x] Báo cáo không chứa nội dung `.env`, API key, token hoặc secret.
