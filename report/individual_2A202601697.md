# Member Role Report — Day 10: Data Pipeline & Data Observability

## 1. Thông tin cá nhân

| Thông tin | Nội dung |
| --- | --- |
| Họ và tên | Nguyễn Huy Tỏa |
| MSSV | 2A202601697 |
| Khóa/Lớp | K3 |
| Tên nhóm | B3_HKT |
| Vai trò chính | Pipeline Integration & Comparison Owner |
| Repository | https://github.com/DucAnhIT03/Day10_B3_HKT |
| Ngày hoàn thành | 2026-08-06 |

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| --- | --- | --- | --- | --- |
| Baseline orchestration | `src/pipelines/phase1.py::main` | Settings, raw snapshot hoặc Crossref, clean/test/index/quality APIs | Clean artifacts, baseline metrics/answers, quality/freshness và `phase1_report.md` | Hoàn thành, đã chạy lại |
| Corruption/repair comparison | `src/pipelines/corruption_flow.py::main` | Baseline artifacts, frozen test set, corruption API, raw snapshot | Corrupted/repaired datasets, indexes, metrics và `corruption_report.md` | Hoàn thành, đã chạy lại |
| Reproducibility evidence | `script/run_phase1.py`, `script/run_corruption_flow.py` | Môi trường Python đã cài project | C3 đã chạy lại; C4 chờ tích hợp Thành viên 4 | Một phần |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --- | --- | --- |
| Kiểm tra data contracts | Ingestion, cleaning, test set, observability, corruption | Xác nhận raw/clean/eval schema và artifact paths khớp chữ ký mà pipeline gọi |
| Kiểm tra evidence | Reporting/observability | Đối chiếu metrics JSON với quality/freshness JSON và hai báo cáo Markdown |
| Chẩn đoán môi trường | Retrieval embeddings | Xử lý lỗi Hugging Face HEAD request bằng cache và offline mode |

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --- | --- | --- | --- |
| Điều phối baseline từ raw đến report | `src/pipelines/phase1.py` | 24 papers, 10 frozen questions; hit rate/F1 1.0000; quality/freshness PASS | Chạy `script/run_phase1.py`; đọc `phase1_report.md` |
| Bảo đảm frozen test set hợp lệ | `load_frozen_test_set` | Schema 5 trường, 5–10 samples, ground-truth IDs có trong baseline corpus | 10 samples, 4 doc IDs; SHA-256 `3DA6E5856BF4B648107AD40075AEB540A0FF6124C365147450D4C21BFC3D09E5` |
| Xác minh Checkpoint C2 độc lập | `script/validate_checkpoint_c2.py` | Kiểm tra đủ file, raw/clean/eval contracts và quan hệ ground-truth IDs | `checkpoint_c2_validation.json`, `checkpoint_c2_report.md`: PASS |
| Điều phối corruption và đánh giá lại | `src/pipelines/corruption_flow.py` | Corrupted hit rate 0.5714, F1 0.3099; quality/freshness FAIL | `corrupted_metrics.json`, `corrupted_quality.json` |
| Repair có provenance | `load_raw_records` → `build_clean_dataframe` | Repaired metrics trở lại 1.0000; gates trở lại PASS | `repaired_metrics.json`, `repaired_quality.json` |
| Sinh bảng so sánh ba trạng thái | `generate_corruption_report` | Báo cáo metrics RAG và observability nhất quán | `data/reports/corruption_report.md` |

Output quan trọng nhất của phần tích hợp là `data/reports/corruption_report.md`. Báo cáo này chỉ được sinh sau khi cùng một test set đã đánh giá lần lượt baseline, corrupted và repaired; nó cho thấy hit rate `1.0000 → 0.5714 → 1.0000`, F1 `1.0000 → 0.3099 → 1.0000` và quality `PASS → FAIL → PASS`.

### Quy trình hoàn thành Checkpoint C2

1. **Giữ bằng chứng nguồn:** `crossref_response.json` lưu response HTTP gốc để audit; `crossref_records.json` lưu 24 `PaperRecord` đã parse theo schema ổn định.
2. **Làm sạch và kiểm tra contract:** `build_clean_dataframe` strip HTML/XML, loại title rỗng/summary dưới 100 ký tự, chuẩn hóa authors/categories/ngày, tính `age_days`, tạo `text_for_embedding` và deduplicate `paper_id`. Snapshot hiện tại có 24/24 records hợp lệ ở cả CSV và JSON.
3. **Tạo bộ test xác định:** `build_test_set` sắp xếp clean records theo ngày và `paper_id`, chọn dữ liệu có câu trả lời trực tiếp rồi tạo tối đa 10 câu thuộc các loại `summary`, `authors`, `date`. Mỗi sample có đủ `id`, `question_type`, `question`, `ground_truth`, `ground_truth_doc_ids`.
4. **Đóng băng:** Sau khi tạo, pipeline không sinh lại test set trừ khi người chạy chủ động bật `REFRESH_TEST_SET`. File hiện tại có SHA-256 `3DA6E5856BF4B648107AD40075AEB540A0FF6124C365147450D4C21BFC3D09E5`.
5. **Validation tự động:** `validate_checkpoint_c2.py` kiểm tra năm artifact bắt buộc, schema, non-null/unique IDs, summary tối thiểu, ngày/age hợp lệ, template embedding text, tính nhất quán CSV–JSON và sự tồn tại của mọi ground-truth document.

Lệnh xác minh riêng cho checkpoint:

```powershell
.\.venv\Scripts\python.exe .\script\validate_checkpoint_c2.py
```

Kết quả: `Checkpoint C2 PASS: 24 raw records, 24 clean records, 10 frozen questions`. Evidence được lưu tại `data/results/checkpoint_c2_validation.json` và `data/reports/checkpoint_c2_report.md`.

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Các module riêng lẻ chỉ có ý nghĩa khi được gọi đúng thứ tự, dùng cùng data contracts, artifact paths và evaluation set. Phần tích hợp phải ngăn việc chạy C4 khi C3 chưa đủ artifact, tránh tạo lại test set giữa các trạng thái, bảo đảm corruption thực sự chạm ground-truth documents và repair có nguồn gốc từ snapshot ban đầu.

### Cách triển khai

Trong `phase1.py`, pipeline ưu tiên dùng raw snapshot đã có để tái hiện; chỉ fetch khi snapshot thiếu hoặc `REFRESH_SOURCE` được bật. Raw records được clean rồi lưu đồng thời CSV/JSON, build index MiniLM/Chroma, tạo test set nếu chưa có hoặc validate frozen set hiện hữu. Sau evaluation, pipeline chạy quality và freshness checks, sinh report và dừng với lỗi nếu baseline gate không PASS.

Trong `corruption_flow.py`, `_require_artifacts` kiểm tra evidence C3 trước khi chạy. Pipeline đọc clean baseline và frozen ground-truth IDs, gọi corruption, lưu rồi đọc lại CSV để bảo đảm đánh giá đúng persisted state. Sau corrupted evaluation/observability, repair luôn bắt đầu từ `crossref_records.json`, chạy lại cleaning chuẩn, rebuild collection riêng và đánh giá lại trên cùng `test_set.json`. Cuối cùng, report so sánh được sinh từ JSON của ba trạng thái; gate xác nhận corrupted phải FAIL còn repaired phải PASS.

### Input, output và contract

| Thành phần | Mô tả |
| --- | --- |
| Input | Raw list `PaperRecord`; clean JSON/CSV có `paper_id`, title, summary, published, joined fields, `age_days`, `text_for_embedding`; frozen evaluation JSON 5 trường |
| Output | Baseline/corrupted/repaired metrics và answers; quality/freshness JSON; embedding manifests; `phase1_report.md`, `corruption_report.md` |
| Module phụ thuộc | `ingestion.crossref`, `ingestion.cleaning`, `ingestion.corruption`, `evaluation.testset/metrics`, `retrieval.index`, `observability.quality/reporting` |
| Module sử dụng output | Reporting, báo cáo nhóm/cá nhân và người chấm C3/C4 |
| Điều kiện lỗi cần xử lý | Thiếu artifact C3; clean data rỗng; frozen ID thiếu; corruption không làm gate FAIL; repair không phục hồi gate; model embedding chưa cache |

### Cách xác minh

```powershell
.\.venv\Scripts\python.exe .\script\validate_checkpoint_c2.py
.\.venv\Scripts\python.exe .\script\run_phase1.py
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
.\.venv\Scripts\python.exe .\script\run_corruption_flow.py
```

- **Kết quả mong đợi:** Baseline PASS; corrupted FAIL và metrics giảm; repaired PASS và metrics phục hồi.
- **Kết quả thực tế:** C2 PASS với 24 clean papers và 10 questions; C3 hiện có hit rate/F1 1.0000 và quality/freshness PASS. Các metrics ba trạng thái `1.0000 → 0.5714 → 1.0000` vẫn là kết quả C4 cũ trên 7 câu và phải chạy lại sau khi tích hợp Thành viên 4.
- **Artifact/log:** `data/results/*.json`, `data/quality/*.json`, `data/reports/phase1_report.md`, `data/reports/corruption_report.md`.

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** Repair cần khôi phục corpus sau corruption nhưng Crossref là nguồn thay đổi theo thời gian.
- **Các phương án đã cân nhắc:** Fetch lại API tại thời điểm repair; chỉnh trực tiếp các hàng lỗi; hoặc dựng lại từ raw snapshot đã audit ở C2.
- **Phương án đã chọn:** Đọc `data/raw/crossref_records.json` và chạy lại `build_clean_dataframe`.
- **Lý do:** Fetch mới gây source drift và làm phép so sánh không công bằng; chỉnh trực tiếp có thể bỏ sót lỗi hoặc che triệu chứng. Re-clean snapshot giữ provenance, data contract và khả năng tái hiện.
- **Bằng chứng quyết định phù hợp:** Repaired corpus có 24 rows, 9/9 checks PASS, freshness PASS và toàn bộ metrics bằng baseline.

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** `[WinError 10013] An attempt was made to access a socket in a way forbidden by its access permissions` khi Hugging Face gửi HEAD request cho `adapter_config.json`.
- **Lệnh hoặc bước tái hiện:** Chạy `.\.venv\Scripts\python.exe .\script\run_corruption_flow.py` trong môi trường chặn socket.
- **Nguyên nhân gốc:** `SentenceTransformer` vẫn kiểm tra metadata online khi khởi tạo, ngay cả sau khi trọng số chính đã được tải vào cache.
- **Cách xử lý:** Cho phép tải/cache MiniLM lần đầu, sau đó đặt `HF_HUB_OFFLINE=1` và `TRANSFORMERS_OFFLINE=1`. Lần xác minh dùng heuristic fallback judge để không phụ thuộc LLM ngoài.
- **Cách xác minh sau khi sửa:** C4 kết thúc exit code 0 trong 37,4 giây và sinh `corruption_report.md` lúc 2026-08-06 03:01:01 UTC.
- **Điều học được:** Reproducibility không chỉ là code và dữ liệu; dependency/model cache và chế độ mạng cũng phải được ghi rõ.

## 7. Hiểu biết về luồng end-to-end

1. Crossref trả HTTP JSON; pipeline giữ nguyên response để audit và parse thành `PaperRecord`. Cleaning bỏ dữ liệu không hợp lệ, strip markup, chuẩn hóa tác giả/category/ngày, tạo `paper_id`, `age_days` và `text_for_embedding`. MiniLM biến text thành vector 384 chiều và ChromaDB lưu vector cùng metadata.
2. Mỗi câu hỏi có ground truth text và `ground_truth_doc_ids`. Retrieval hit kiểm tra ID đúng có nằm trong top 4; token F1 và judge so đáp án với ground truth.
3. Quality checks kiểm tra volume, completeness, uniqueness và validity ở mức dataset. Freshness tập trung vào độ tuổi/ngày xuất bản và cảnh báo corpus stale theo ngưỡng 180 ngày.
4. Dùng cùng frozen test set giữ độ khó và mục tiêu không đổi, nên chênh lệch metrics mới có thể quy cho corruption/repair.
5. Repair thành công khi corpus được dựng lại từ raw snapshot, quality/freshness trở lại PASS và repaired metrics phục hồi so với baseline. Evidence nằm trong clean, quality, results và reports artifacts.

## 8. Phân tích kết quả

### Metrics chính

| Metric/signal | Baseline | Corrupted | Repaired | Nhận xét cá nhân |
| --- | ---: | ---: | ---: | --- |
| `retrieval_hit_rate` | 1.0000 | 0.5714 | 1.0000 | Giảm 0.4286 rồi phục hồi hoàn toàn |
| `mean_token_f1` | 1.0000 | 0.3099 | 1.0000 | Giảm mạnh nhất theo độ lớn tuyệt đối: 0.6901 |
| `judge_accuracy` | 1.0000 | 0.2857 | 1.0000 | Chỉ 2/7 câu corrupted được fallback judge xem là đúng |
| `mean_judge_score` | 5.0000 | 2.1429 | 5.0000 | Phục hồi toàn bộ 2.8571 điểm đã mất |
| Quality checks | 9/9 PASS | 5/9 PASS | 9/9 PASS | Bốn gate phát hiện blank/duplicate/short/stale |
| Freshness status | PASS | FAIL | PASS | Stale rows `0 → 1 → 0` |

### Kết luận từ số liệu

1. Drop frozen document kết hợp blank summary/noise → completeness, uniqueness, validity và freshness FAIL → hit rate giảm 42,86 điểm phần trăm và F1 giảm 69,01 điểm phần trăm.
2. Re-clean immutable raw snapshot và rebuild Chroma → quality/freshness PASS trở lại → hit rate, F1, judge accuracy và judge score đều bằng baseline.

Corruption ảnh hưởng rõ nhất đến retrieval là `drop_ground_truth_record`, vì tài liệu đúng không còn là ứng viên trong index. Noise có thể hạ semantic rank, nhưng tài liệu bị xóa chắc chắn không thể được retrieval trả về.

Kết quả baseline F1 bằng 1.0 cao hơn kỳ vọng ban đầu. Kiểm tra `test_set.py` và `qa.py` cho thấy câu hỏi chứa tiêu đề chính xác; `lookup` đưa exact title lên đầu, còn câu trả lời được trích đúng trường metadata dùng để tạo ground truth. Vì vậy đây là kết quả hợp lệ với test hiện tại nhưng cho thấy evaluation set còn dễ.

## 9. Điều học được và hướng cải thiện

### Ba điều quan trọng nhất

1. Orchestration phải kiểm tra prerequisites và persisted artifacts, không chỉ truyền object trong bộ nhớ giữa các hàm.
2. Observability giúp xác định loại hỏng dữ liệu trước khi nhìn thấy sự giảm chất lượng RAG; mỗi corruption cần một signal có thể đo.
3. Corruption chỉ làm metrics thay đổi rõ khi overlap với documents mà frozen test thực sự hỏi; data lỗi ngoài phạm vi eval có thể không xuất hiện trong agent metrics.

### Nếu có thêm thời gian

Mở rộng test set lên 10 câu gồm paraphrase không chứa nguyên tiêu đề, nhiều loại câu hỏi và nhiều ground-truth documents hơn. Giữ bộ này frozen, bật LLM judge/Ragas rồi chạy lại cả ba trạng thái; cải thiện được đo bằng độ phủ document, context recall/precision, faithfulness và mức sụt/phục hồi metrics ổn định qua nhiều corruption targets.

## 10. Cam kết của thành viên

- [x] Nội dung báo cáo phản ánh đúng phạm vi tích hợp và bằng chứng đã kiểm chứng.
- [x] Tôi có thể giải thích luồng end-to-end, không chỉ hai pipeline phụ trách.
- [x] Mọi kết luận về kết quả đều có artifact hoặc metric để đối chiếu.
- [x] Tôi chỉ ghi thành công cho hai flow đã chạy lại và có exit code 0.
- [x] Báo cáo không chứa `.env`, API key, token hoặc secret.
- [x] Báo cáo này có phân tích riêng theo vai trò tích hợp, không sao chép nguyên báo cáo nhóm.

**Họ và tên:** Nguyễn Huy Tỏa

**Ngày xác nhận:** 2026-08-06
