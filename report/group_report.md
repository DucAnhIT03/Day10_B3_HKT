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

Nhóm đã tích hợp ingestion, cleaning, frozen evaluation set và observability vào baseline pipeline. C2 hiện dùng 24 bản ghi sạch và 10 câu hỏi trên 4 tài liệu ground truth. C3 đã được chạy lại sau khi merge Thành viên 3: cả 10/10 câu retrieval hit, `mean_token_f1 = 1.0000`, 9/9 quality checks PASS và freshness PASS. Các metrics ba trạng thái `1.0000 → 0.5714 → 1.0000` cùng quality `PASS → FAIL → PASS` trong phần C4 bên dưới vẫn thuộc lần chạy trước trên test set 7 câu; nhóm phải chạy lại corruption/repair sau khi tích hợp Thành viên 4. LLM judge hiện dùng heuristic fallback và Ragas chưa bật.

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
| Evaluation | Clean data và frozen test | Tạo 10 câu summary/authors/date; hit rate, token F1, judge | `data/eval/test_set.json`, `data/results/*metrics.json` | Tạ Long Khánh; Nguyễn Huy Tỏa tích hợp |
| Observability | Cleaned/corrupted/repaired DataFrame | Completeness, uniqueness, validity, freshness; tổng hợp Markdown | `data/quality/*.json`, `data/reports/phase1_report.md`, `corruption_report.md` | Phan Văn Hiếu |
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
| Số câu hỏi | 10 |
| `question_type` | `summary`, `authors`, `date` |
| Ground-truth document ID | `paper_id` của clean record; 4 ID duy nhất trong 10 câu |
| Embedding model | `sentence-transformers/all-MiniLM-L6-v2` |
| Vector store/collection | Chroma cosine; `papers-baseline`, `papers-corrupted`, `papers-repaired` |
| Retrieval `top_k` | 4 |
| LLM provider/model | Gemini / `gemini-2.5-flash`; kết quả hiện tại dùng heuristic fallback judge |
| Test set dùng chung | `data/eval/test_set.json`; SHA-256 `3DA6E5856BF4B648107AD40075AEB540A0FF6124C365147450D4C21BFC3D09E5` |

Test set được tạo trước corruption và chỉ được đọc lại ở cả ba lần đánh giá. Giữ nguyên câu hỏi, ground truth và document IDs giúp chênh lệch metrics phản ánh thay đổi corpus/index thay vì thay đổi độ khó. Nếu ground-truth ID thiếu ở baseline hoặc repaired corpus, pipeline dừng; khi corruption cố ý xóa ID, câu hỏi vẫn được giữ và retrieval hit của câu tương ứng trở thành false. Repair phải dựng lại ID đó từ raw snapshot, không được âm thầm xóa câu hỏi hay thay ID. Validator C2 tại `script/validate_checkpoint_c2.py` đã PASS; evidence nằm ở `data/results/checkpoint_c2_validation.json` và `data/reports/checkpoint_c2_report.md`.

## 7. Kết quả baseline

### Artifact checklist

| Artifact | Đường dẫn | Trạng thái | Ghi chú |
| --- | --- | --- | --- |
| Raw response/records | `data/raw/` | Có | HTTP snapshot và 24 parsed records |
| Cleaned dataset | `data/clean/papers_clean.csv`, `.json` | Có | 24 records |
| Embedding manifest/index | `data/embeddings/papers_embeddings.json`, `data/chroma/` | Có | MiniLM + Chroma |
| Evaluation set | `data/eval/test_set.json` | Có | 10 frozen questions; C2 validator PASS |
| Baseline metrics/answers | `data/results/baseline_*.json` | Có | 10 samples trên frozen test set hiện tại |
| Quality/freshness        | `data/quality/`                      | Có | Baseline PASS; corrupted FAIL; repaired PASS |
| Baseline report          | `data/reports/phase1_report.md`      | Có | Có bảng metrics, quality checks, freshness và diễn giải metric |

### Baseline metrics

Các giá trị dưới đây được tái sinh sau khi tích hợp Thành viên 2–3 trên frozen test set 10 câu hiện tại.

| Metric | Giá trị | Diễn giải |
| --- | ---: | --- |
| `retrieval_hit_rate` | 1.0000 | Cả 10 câu đều truy xuất được ground-truth document trong top 4 |
| `mean_token_f1` | 1.0000 | Câu trả lời rule-based khớp hoàn toàn ground truth hiện tại |
| `judge_accuracy` | 1.0000 | 10/10 mẫu được heuristic judge đánh giá đúng |
| `mean_judge_score` | 5.0000 | Điểm trung bình tối đa theo fallback judge |
| Ragas | N/A | Chưa bật `RUN_RAGAS=1` |

## 8. Data quality và freshness

### Phần thực hiện của Phan Văn Hiếu

Phan Văn Hiếu phụ trách module Observability gồm `src/observability/quality.py` và
`src/observability/reporting.py`. Phần triển khai nhận các DataFrame ở ba trạng thái
baseline, corrupted và repaired để thực hiện các quality gate có tính xác định, theo dõi
độ tươi mới của dữ liệu và xuất bằng chứng JSON/Markdown. Hai hàm
`run_data_quality_checks` và `build_freshness_report` ghi kết quả vào `data/quality/`;
`generate_phase1_report` và `generate_corruption_report` tổng hợp chất lượng dữ liệu,
freshness và RAG metrics thành báo cáo có thể audit trong `data/reports/`.

### Quality checks

| Check        | Quality dimension | Ngưỡng/kỳ vọng | Kết quả baseline      | Bằng chứng |
| ------------ | ----------------- | ------------------ | ----------------------- | ------------ |
| `row_count` | Volume | Số dòng `> 0` | PASS — 24 records | `data/quality/baseline_quality.json` |
| `paper_id_completeness` | Completeness | 100% không rỗng | PASS — 24/24 | `data/quality/baseline_quality.json` |
| `title_completeness` | Completeness | 100% không rỗng | PASS — 24/24 | `data/quality/baseline_quality.json` |
| `summary_completeness` | Completeness | 100% không rỗng | PASS — 24/24 | `data/quality/baseline_quality.json` |
| `text_for_embedding_completeness` | Completeness | 100% không rỗng | PASS — 24/24 | `data/quality/baseline_quality.json` |
| `published_completeness` | Completeness | 100% không rỗng | PASS — 24/24 | `data/quality/baseline_quality.json` |
| `paper_id_uniqueness` | Uniqueness | Không có ID trùng | PASS — 0 duplicate | `data/quality/baseline_quality.json` |
| `summary_min_length` | Validity | Summary dài tối thiểu 100 ký tự | PASS — ngắn nhất 826 ký tự | `data/quality/baseline_quality.json` |
| `publication_freshness` | Freshness | Mọi `age_days <= 180` | PASS — lớn nhất 175 ngày | `data/quality/baseline_quality.json` |

Ở trạng thái corrupted, module phát hiện đúng bốn quality gate bị lỗi:
`summary_completeness`, `paper_id_uniqueness`, `summary_min_length` và
`publication_freshness`. Sau khi repair từ raw snapshot, toàn bộ các gate trở lại PASS.

### Freshness

| Thuộc tính               | Giá trị                           |
| -------------------------- | ----------------------------------- |
| Freshness được đo tại | Trường `published` và `age_days` của cleaned DataFrame; artifact `data/quality/freshness_report.json` |
| Timestamp mới nhất       | `2026-08-01` |
| Ngưỡng freshness         | 180 ngày |
| Trạng thái baseline      | PASS/Fresh |
| Lý do                     | 24/24 ngày hợp lệ, không có dòng stale; `maximum_age_days = 175` |

Controlled corruption đổi ngày của một tài liệu thành `2000-01-01`, làm
`maximum_age_days` tăng lên 9.714 và freshness chuyển sang FAIL. Repair dựng lại dữ liệu
từ raw snapshot đã đưa số dòng stale về 0 và freshness trở lại PASS.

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

Bảng dưới đây thuộc lần chạy trước trên frozen test set 7 câu và phải được tái sinh sau khi tích hợp Thành viên 4.

| Metric/signal | Baseline | Corrupted | Repaired | Thay đổi do corruption | Mức phục hồi | Nhận xét |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `retrieval_hit_rate` | 1.0000 | 0.5714 | 1.0000 | -0.4286 | +0.4286 (100%) | Ground-truth bị xóa/noise làm retrieval miss |
| `mean_token_f1` | 1.0000 | 0.3099 | 1.0000 | -0.6901 | +0.6901 (100%) | Sai/mất context làm đáp án lệch ground truth |
| `judge_accuracy` | 1.0000 | 0.2857 | 1.0000 | -0.7143 | +0.7143 (100%) | Heuristic judge chỉ chấp nhận 2/7 câu corrupted |
| `mean_judge_score` | 5.0000 | 2.1429 | 5.0000 | -2.8571 | +2.8571 (100%) | Phục hồi về mức baseline |
| Quality checks | 9/9 PASS | 5/9 PASS | 9/9 PASS | 4 checks chuyển FAIL | 4/4 phục hồi | Bắt đúng blank, duplicate, short summary, stale |
| Freshness | PASS | FAIL | PASS | 1 stale row, max age 9714 | Phục hồi hoàn toàn | Raw date được khôi phục |

1. Xóa summary, tạo duplicate, làm stale ngày xuất bản và gây nhiễu/xóa tài liệu thuộc frozen ground truth → quality và freshness chuyển PASS thành FAIL → `retrieval_hit_rate` giảm từ 1,0000 xuống 0,5714 và `mean_token_f1` giảm từ 1,0000 xuống 0,3099.
2. Dựng lại cleaned data từ `data/raw/crossref_records.json` → quality và freshness phục hồi từ FAIL thành PASS → `retrieval_hit_rate` và `mean_token_f1` cùng trở lại 1,0000.

Không kết luận corruption “có tác động” nếu số liệu không cho thấy thay đổi. Nếu kết quả khác kỳ vọng, mô tả giả thuyết và cách nhóm đã kiểm tra.

## 11. Vấn đề tích hợp quan trọng

- **Triệu chứng:** Luồng C4 lỗi `WinError 10013` khi `SentenceTransformer` gửi HEAD request tới Hugging Face dù model đã có trọng số trong cache.
- **Nguyên nhân:** Transformers kiểm tra metadata/adapter online khi khởi tạo; socket bị sandbox chặn. Đây không phải lỗi data contract hoặc ChromaDB.
- **Cách xử lý:** Cho phép tải MiniLM ở lần đầu, sau đó đặt `HF_HUB_OFFLINE=1` và `TRANSFORMERS_OFFLINE=1` để dùng cache. Judge được chạy ở heuristic fallback nhằm tránh phụ thuộc LLM bên ngoài trong lần xác minh.
- **Cách xác minh:** Chạy lại `script/run_corruption_flow.py`; kết quả `1.0000 → 0.5714 → 1.0000` và `PASS → FAIL → PASS`, báo cáo sinh lúc 03:01:01 UTC.

## 12. Giới hạn và hướng cải thiện

| Giới hạn hiện tại | Ảnh hưởng | Hướng cải thiện có thể kiểm chứng |
| --- | --- | --- |
| Judge dùng heuristic fallback, Ragas chưa chạy | Chưa có đánh giá ngữ nghĩa độc lập; baseline F1 1.0 có thể lạc quan | Cấu hình judge hợp lệ, bật `RUN_RAGAS=1`, so sánh thêm faithfulness/context recall |
| Test set có 10 câu trên 4 tài liệu và chứa DOI/tiêu đề chính xác | Phạm vi đánh giá vẫn hẹp, exact lookup có thể làm baseline dễ | Tạo phiên bản đánh giá mới có paraphrase sau khi hoàn tất thí nghiệm frozen hiện tại |
| MiniLM cần tải/cache lần đầu | Tái hiện offline trên máy mới có thể thất bại | Tài liệu hóa bước pre-cache/model path và kiểm thử trên môi trường sạch |

## 13. Checklist trước khi nộp

- [x] Thông tin nhóm và repository chính xác theo dữ liệu hiện có.
- [x] Phân công khớp với module, artifact và kết quả thực tế.
- [x] Baseline C3 đã chạy lại sau khi tích hợp Thành viên 3 và PASS trên 10 câu.
- [ ] Chạy lại corruption flow sau khi tích hợp phiên bản cuối của Thành viên 4.
- [ ] Baseline, corrupted và repaired được tái sinh trên test set 10 câu hiện tại.
- [ ] Bảng metrics được cập nhật theo test set hiện tại.
- [x] Quality/freshness conclusions khớp với `data/quality/`.
- [x] Các đường dẫn báo cáo và artifact truy cập được.
- [ ] Tất cả thành viên hoàn thành báo cáo vai trò riêng.
- [x] Báo cáo không chứa nội dung `.env`, API key, token hoặc secret.
