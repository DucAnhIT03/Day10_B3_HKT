# Báo cáo nhóm — Day 10: Data Pipeline & Data Observability

## 1. Thông tin bài nộp

| Thông tin | Nội dung |
|---|---|
| Khóa/lớp | K3 — Day 10 |
| Tên nhóm | Day10_B3_HKT |
| Repository | https://github.com/DucAnhIT03/Day10_B3_HKT |
| Ngày hoàn thành | 2026-08-06 |

### Thành viên và phân công

| STT | Họ và tên | MSSV | Phần việc sở hữu |
|---:|---|---|---|
| 1 | Nguyễn Đức Anh | 2A202601063 | Ingestion Crossref — `src/ingestion/crossref.py` |
| 2 | Phan Văn Hiếu | 2A202601227 | Observability — `src/observability/quality.py`, `reporting.py` |
| 3 | Nguyễn Huy Tỏa | 2A202601697 | Integration & comparison — `src/pipelines/phase1.py`, `corruption_flow.py` |
| 4 | Tạ Long Khánh | 2A202601197 | Cleaning & frozen test set — `cleaning.py`, `testset.py` |
| 5 | Vũ Đăng Huy | 2A202601761 | Controlled corruption & repair — `corruption.py` |

## 2. Tóm tắt kết quả

Nhóm xây dựng đầy đủ luồng dữ liệu Crossref → raw snapshot → cleaning → embedding/ChromaDB → evaluation → observability → controlled corruption → repair. Dữ liệu nguồn là response thật từ Crossref REST API, được lưu nguyên bản cùng bản ghi phẳng và provenance để audit. Sau cleaning, corpus có 24 bài báo, mọi bản ghi đều có `paper_id`, tiêu đề, tóm tắt, ngày xuất bản và `text_for_embedding`; bộ đánh giá frozen có 7 câu hỏi factual dùng chung cho cả ba trạng thái. Baseline đạt retrieval hit rate 1.0000 và mean Token F1 1.0000; quality và freshness đều PASS. Corruption có chủ đích gồm xóa tóm tắt, đổi ngày về 2000, chèn nhiễu, nhân đôi ID và xóa một tài liệu ground truth. Các thay đổi này làm retrieval hit rate giảm còn 0.5714, Token F1 còn 0.3099, quality/freshness chuyển FAIL. Repair dựng lại từ `data/raw/crossref_records.json`, không gọi lại API, phục hồi toàn bộ chỉ số về baseline và đưa quality/freshness về PASS. LLM judge và Ragas không được bật vì không có credential trong môi trường chạy; vì vậy hai chỉ số judge được ghi `null/N/A`, không sinh điểm giả. Giới hạn chính còn lại là đánh giá ngữ nghĩa phụ thuộc chất lượng embedding và chưa có judge LLM thật.

## 3. Kiến trúc và luồng dữ liệu

```text
Crossref API (response thật)
  -> data/raw/crossref_response.json + crossref_records.json + provenance
  -> cleaning: chuẩn hóa text/list/date, lọc bản ghi không hợp lệ
  -> data/clean/papers_clean.csv/.json
  -> MiniLM-L6-v2 (384 chiều) + ChromaDB
  -> test_set.json frozen (7 câu hỏi) + evaluate_pipeline
  -> baseline metrics/answers + quality/freshness reports
  -> corruption theo đúng ground-truth IDs
  -> corrupted index/evaluation/quality
  -> repair lại từ raw snapshot
  -> repaired index/evaluation + corruption_report.md
```

| Khối | Input | Xử lý chính | Output | Owner |
|---|---|---|---|---|
| Ingestion | Crossref `/works`, query và filter | HTTP retry/backoff; giữ raw bytes; parse title/abstract/author/date | `data/raw/crossref_response.json`, `crossref_records.json`, `crossref_provenance.json` | Nguyễn Đức Anh |
| Cleaning | `crossref_records.json` | bỏ markup; lọc title/summary; flatten authors/categories; tính `age_days` | `data/clean/papers_clean.csv/.json` | Tạ Long Khánh |
| Embedding/index | Clean dataframe | `all-MiniLM-L6-v2`, 384 chiều; Chroma cosine; metadata có `paper_id` | `data/embeddings/`, `data/chroma/` | Nguyễn Huy Tỏa phối hợp |
| Evaluation | Clean index và frozen set | retrieval, answer trace, Token F1, optional LLM judge | `data/results/*metrics.json`, `*answers.json` | Tạ Long Khánh + Nguyễn Huy Tỏa |
| Observability | Clean/corrupted/repaired dataframe | completeness, uniqueness, summary length, freshness | `data/quality/*.json` | Phan Văn Hiếu |
| Corruption/repair | Clean data + frozen IDs | 5 kịch bản có log; repair từ raw snapshot | `papers_corrupted.csv`, `corruption_log.json`, repaired artifacts | Vũ Đăng Huy |
| Orchestration | settings và artifacts C2 | chạy tuần tự C3/C4, dựng reports, chặn khi gate lỗi | `phase1_report.md`, `corruption_report.md` | Nguyễn Huy Tỏa |

## 4. Cách tái hiện kết quả

### Cấu hình thực tế

| Cấu hình | Giá trị |
|---|---|
| `LLM_PROVIDER` | `gemini` (mặc định; không có key nên judge không chạy) |
| `LLM_MODEL` | `gemini-2.5-flash` |
| Embedding | `sentence-transformers/all-MiniLM-L6-v2` — 384 chiều |
| Crossref records | 24 raw items, 24 parsed, 24 clean |
| Retrieval `top_k` | 4 |
| Freshness threshold | 180 ngày |
| Frozen test set | 7 mẫu; SHA-256 `036377b42e442681192f0c6daa4ec21ca6da9419ef923116012f8060c3bbaa43` |
| Judge/Ragas | Không cấu hình; ghi `judge_mode=not_configured`, không tạo điểm giả |

Không ghi API key, token hoặc nội dung `.env` trong báo cáo. `.env.example` chỉ chứa placeholder.

### Lệnh chạy

```bash
uv sync
uv run python script/run_phase1.py
uv run python script/run_corruption_flow.py
python -m pytest -q
python -m ruff check streamlit_app.py src/core/config.py src/dashboard/data.py tests
```

Dashboard kiểm tra artifact bằng:

```bash
python -m streamlit run streamlit_app.py --server.port 8501
```

| Lệnh | Trạng thái | Thời điểm artifact | Bằng chứng |
|---|---|---|---|
| Baseline pipeline | Thành công | 2026-08-06 04:54:44–04:54:52 UTC | `data/results/baseline_metrics.json`, `data/quality/baseline_quality.json`, `data/reports/phase1_report.md` |
| Corruption flow | Thành công | 2026-08-06 04:55:08–04:55:17 UTC | `data/results/corruption_log.json`, `data/results/corrupted_metrics.json`, `repaired_metrics.json`, `data/reports/corruption_report.md` |
| Kiểm thử | 6 passed | Sau lần kiểm tra cuối | `tests/` |

## 5. Ingestion, cleaning và data contract

### Nguồn dữ liệu

| Thuộc tính | Giá trị |
|---|---|
| Source | Crossref REST API — `https://api.crossref.org/works` |
| Query | `agentic retrieval augmented generation large language model` |
| Filter | `from-pub-date:2026-02-07,has-abstract:true` |
| Thời điểm lấy | `2026-08-06T04:09:35.928760+00:00` |
| HTTP | 200, Crossref status `ok`, message type `work-list` |
| Số record | 24 raw items → 24 parsed records |
| Retry/backoff | Retry tối đa 5 lần cho 429/500/502/503/504 và lỗi request; tôn trọng `Retry-After`, fallback exponential backoff |

### Schema clean chính

| Trường | Bắt buộc | Ý nghĩa và xử lý |
|---|---|---|
| `paper_id` | Có | DOI hoặc URL, chuẩn hóa và loại bản ghi rỗng/trùng |
| `title` | Có | Chuỗi đã bỏ XML/HTML |
| `summary` | Có | Ưu tiên `abstract`, fallback `description`, bỏ nếu dưới 100 ký tự |
| `authors`, `authors_joined` | Không/chuỗi hiển thị | Flatten nested author dict và nối bằng dấu phẩy |
| `categories`, `categories_joined` | Không/chuỗi hiển thị | Chuẩn hóa list và nối bằng dấu phẩy |
| `published`, `updated` | Có/khuyến nghị | ISO `YYYY-MM-DD`; ngày lỗi thành rỗng |
| `age_days` | Có cho freshness | Số ngày từ ngày xuất bản đến ngày chạy UTC |
| `text_for_embedding` | Có | `Title: ... | Authors: ... | Summary: ...` |
| `abs_url`, `pdf_url`, `comment` | Không | Metadata nguồn, không dùng làm ground truth bắt buộc |

### Quy tắc cleaning và số liệu

| Quy tắc | Số record bị tác động trong snapshot | Bằng chứng |
|---|---:|---|
| Lọc title rỗng | 0 | `papers_clean.json` có 24/24 title |
| Lọc summary rỗng hoặc `<100` ký tự | 0; summary ngắn nhất 826 ký tự | `baseline_quality.json` |
| Bỏ XML/HTML và unescape entity | 24 record được chuẩn hóa | `cleaning.py`, `papers_clean.csv` |
| Flatten authors/categories | 24 record đi qua contract | các cột `authors_joined`, `categories_joined` |
| Khử trùng ID/title-summary | 0 record còn trùng | uniqueness PASS |

## 6. Evaluation setup

| Thành phần | Cấu hình thực tế |
|---|---|
| Số câu hỏi | 7 |
| `question_type` | `factual` |
| Ground truth | Trích trực tiếp từ `papers_clean.json`; mỗi câu có một `ground_truth_doc_ids` |
| Embedding | `sentence-transformers/all-MiniLM-L6-v2` |
| Vector store | ChromaDB, các collection `papers-baseline`, `papers-corrupted`, `papers-repaired` |
| `top_k` | 4 |
| LLM judge | Không chạy do thiếu credential; `null/N/A` là giá trị trung thực |
| Bộ dùng chung | `data/eval/test_set.json`, giữ nguyên qua C3/C4; bản dịch UI `test_set_vi.json` không dùng tính metric |

Frozen set cần giữ nguyên để mọi thay đổi quan sát được đến từ corpus/index/repair thay vì thay đổi câu hỏi hoặc đáp án. Nếu tài liệu trong `ground_truth_doc_ids` bị thiếu, pipeline baseline dừng với lỗi contract; corruption flow cố ý đo trường hợp đó và repaired flow dựng lại từ raw snapshot.

## 7. Kết quả baseline

| Artifact | Trạng thái |
|---|---|
| Raw response/records/provenance | Có — `data/raw/` |
| Cleaned CSV/JSON | Có — `data/clean/` |
| Embedding manifests | Có — `data/embeddings/` |
| Chroma index | Có khi chạy cục bộ; thư mục DB lớn không nên commit |
| Frozen evaluation | Có — `data/eval/test_set.json` |
| Metrics/answers | Có — `data/results/baseline_*` |
| Quality/freshness | Có — `data/quality/` |
| Baseline report | Có — `data/reports/phase1_report.md` |

| Metric | Giá trị | Diễn giải |
|---|---:|---|
| `retrieval_hit_rate` | 1.0000 | 7/7 câu truy xuất được tài liệu ground truth |
| `mean_token_f1` | 1.0000 | Đáp án baseline trùng token với ground truth trong bộ đo |
| `judge_accuracy` | N/A | Không có LLM judge credential |
| `mean_judge_score` | N/A | Không tạo heuristic/fake score |
| Ragas | N/A | Chưa bật `RUN_RAGAS=1` |

## 8. Data quality và freshness

Baseline có 9/9 check PASS: row count 24; completeness cho ID/title/summary/embedding text/published là 24/24; duplicate ID 0; summary ngắn 0 (min 826); freshness stale 0. Freshness threshold là 180 ngày, bản ghi mới nhất `2026-08-01`, cũ nhất `2026-02-12`, tuổi lớn nhất 175 ngày.

| Check | Baseline observed | Trạng thái |
|---|---|---|
| Row count | 24 | PASS |
| Completeness (5 trường) | 24/24 mỗi trường | PASS |
| ID uniqueness | 0 duplicate / 24 | PASS |
| Summary minimum | 0 short; min 826 | PASS |
| Publication freshness | 0 stale; max 175 ngày | PASS |

## 9. Corruption scenarios và repair

| Kịch bản | Record tác động | Thay đổi thực tế | Signal |
|---|---:|---|---|
| Blank Summary | 1 | summary 2491 → 0 ký tự | summary completeness/min length FAIL |
| Stale Date | 1 | `2026-05-08` → `2000-01-01`; age 90 → 9714 | freshness FAIL |
| Add Noise | 2 | thêm marker `[CORRUPTED-NOISE]` và 3479 ký tự nhiễu | semantic retrieval giảm |
| Duplicate Records | 1 | nhân đôi ID `10.1111/exsy.70341` | uniqueness FAIL |
| Drop Ground Truth | 1 | xóa tài liệu `10.1007/s10278-026-02086-9` | mất candidate cho câu hỏi q1 |

Log tại `data/results/corruption_log.json` xác nhận 5 kịch bản và overlap với 3 frozen ground-truth IDs. Output vẫn 24 dòng vì một dòng bị xóa bù cho một dòng duplicate. Repair đọc `data/raw/crossref_records.json`, chạy lại `build_clean_dataframe`, rebuild Chroma và đánh giá lại; không gọi API sống nên reproducible và không bị dữ liệu nguồn thay đổi giữa chừng.

## 10. So sánh baseline, corrupted và repaired

| Metric/signal | Baseline | Corrupted | Repaired | Nhận xét |
|---|---:|---:|---:|---|
| `retrieval_hit_rate` | 1.0000 | 0.5714 | 1.0000 | giảm 0.4286, phục hồi hoàn toàn |
| `mean_token_f1` | 1.0000 | 0.3099 | 1.0000 | giảm 0.6901, phục hồi hoàn toàn |
| `judge_accuracy` | N/A | N/A | N/A | judge chưa cấu hình |
| `mean_judge_score` | N/A | N/A | N/A | không sinh điểm giả |
| Quality status | PASS | FAIL | PASS | summary, uniqueness, length, freshness fail ở corrupted |
| Freshness status | PASS | FAIL | PASS | stale 0 → 1 → 0; max age 175 → 9714 → 175 |

Hai chuỗi nguyên nhân–bằng chứng:

1. Xóa tài liệu ground truth và chèn nhiễu vào tài liệu frozen → quality/uniqueness/freshness bị phát hiện và vector rank bị xáo trộn → retrieval hit rate giảm 42.86 điểm phần trăm, Token F1 giảm 69.01 điểm phần trăm.
2. Rebuild từ raw snapshot bất biến → summary/date/ID/text được khôi phục và quality/freshness về PASS → repaired retrieval và Token F1 trở lại 1.0000.

Corruption nghiêm trọng nhất với retrieval là `drop_ground_truth_record`, vì tài liệu liên quan không còn trong candidate corpus. Add noise làm giảm độ gần ngữ nghĩa; blank summary, stale date và duplicate chủ yếu tạo tín hiệu observability hoặc làm yếu câu trả lời.

## 11. Vấn đề tích hợp quan trọng

- **Triệu chứng:** môi trường không có credential LLM nhưng evaluation vẫn cần chạy được.
- **Nguyên nhân:** judge là thành phần tùy chọn; gán điểm heuristic sẽ làm sai bằng chứng chất lượng.
- **Cách xử lý:** `metrics.py` trả `judge_mode=not_configured`, `judge_samples=0`, `judge_accuracy=null`, `mean_judge_score=null`; pipeline vẫn tính retrieval/Token F1.
- **Xác minh:** các file `baseline_metrics.json`, `corrupted_metrics.json`, `repaired_metrics.json` đều ghi cùng trạng thái này và báo cáo hiển thị N/A.

## 12. Giới hạn và hướng cải thiện

| Giới hạn | Ảnh hưởng | Hướng cải thiện đo được |
|---|---|---|
| Chưa có LLM judge/Ragas credential | Không có điểm đánh giá ngữ nghĩa độc lập | cấu hình provider riêng, chạy lại với `judge_samples=7`, lưu latency/cost |
| Crossref là nguồn sống | Fetch mới có thể thay đổi record | pin raw snapshot, hash provenance và chỉ refresh có chủ ý |
| Controlled corruption là dữ liệu mô phỏng | Không đại diện toàn bộ lỗi sản xuất | bổ sung lỗi markup, encoding, metadata drift từ incident thật |
| Chroma DB lớn | Không phù hợp commit trực tiếp | giữ manifest và hướng dẫn rebuild; ignore `data/chroma/*` |

## 13. Checklist trước khi nộp

- [x] Thông tin nhóm, MSSV và phân công đã điền.
- [x] Baseline, corrupted và repaired dùng cùng `data/eval/test_set.json`.
- [x] Bảng metrics khớp JSON sinh ra.
- [x] Quality/freshness khớp `data/quality/`.
- [x] Raw snapshot có provenance và hash.
- [x] Có 5 báo cáo cá nhân trong `report/`.
- [x] Không ghi API key/token/.env vào source, report hoặc log.
- [x] Đã kiểm tra các mẫu secret trong toàn bộ lịch sử commit; không phát hiện khóa thực.
- [x] Database Chroma lớn được loại khỏi nội dung cần commit; có thể rebuild bằng pipeline.
