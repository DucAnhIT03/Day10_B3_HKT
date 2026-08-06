# Báo cáo cá nhân — Tạ Long Khánh

## 1. Thông tin

| Trường | Nội dung |
|---|---|
| Họ tên | Tạ Long Khánh |
| MSSV | 2A202601197 |
| Vai trò | Cleaning & frozen test-set owner |
| Module | `src/ingestion/cleaning.py`, `src/evaluation/testset.py` |
| Artifact chính | `data/clean/papers_clean.csv/.json`, `data/eval/test_set.json` |
| Ngày xác nhận | 2026-08-06 |

## 2. Phạm vi và kết quả bàn giao

Tôi chuẩn hóa raw `PaperRecord` thành dataframe ổn định cho retrieval và xây bộ câu hỏi frozen từ chính dữ liệu sạch. Clean corpus có 24 bản ghi, tóm tắt ngắn nhất 826 ký tự, không trùng ID và toàn bộ trường bắt buộc đều đầy đủ. Test set có 7 mẫu `factual`, mỗi mẫu có `question`, `ground_truth` và một `ground_truth_doc_ids` trỏ về DOI thật.

## 3. Cách triển khai cleaning

`_clean_text` unescape HTML entity, xóa comment/XML/HTML tag và normalize whitespace. `_clean_list` xử lý list, dict author (`name` hoặc `given + family`), loại phần tử rỗng/trùng không phân biệt hoa thường. `_iso_date` chuyển ngày về `YYYY-MM-DD`; `age_days` lấy chênh lệch giữa ngày chạy UTC và published date. `text_for_embedding` dùng format ổn định: `Title: [title] | Authors: [authors] | Summary: [summary]`. Record thiếu title, paper ID hoặc summary dưới 100 ký tự bị loại.

## 4. Cách triển khai test set

`build_test_set` sort theo `paper_id` để deterministic, chọn tối đa 5 record đầu, sinh câu hỏi về focus, authors, published và categories; hiện snapshot tạo 7 câu. Pipeline validate 5–10 mẫu và kiểm tra mọi ground-truth ID có trong clean corpus trước khi evaluate. `test_set_vi.json` chỉ là bản dịch hiển thị giao diện, có hash tham chiếu và `used_for_metrics=false`; metric luôn dùng `test_set.json` tiếng Anh canonical.

## 5. Quyết định kỹ thuật và lỗi đã xử lý

- **Quyết định:** lọc summary dưới 100 ký tự trước embedding để tránh index tài liệu không đủ ngữ nghĩa; đồng thời không dịch ground truth canonical nhằm giữ reproducibility.
- **Lỗi:** nested author và tag JATS khiến text bẩn hoặc không thể nối trực tiếp. Tôi gom về list/string trước khi tạo CSV/JSON.
- **Xác minh:** `baseline_quality.json` ghi summary `minimum_chars=826`, `short_rows=0`; test contract và Streamlit tests đều PASS.

## 6. Hiểu biết end-to-end và phân tích

Clean dataframe là nguồn của embedding, quality checks và frozen questions. Khi corruption xóa summary hoặc document ground truth, retrieval/Token F1 giảm. Khi repair chạy lại cleaning từ raw snapshot, ngày, summary, authors và `text_for_embedding` được tái tạo nên metrics trở lại baseline.

## 7. Hướng cải thiện và cam kết

Có thể thêm kiểm tra ngôn ngữ, phát hiện HTML còn sót và sinh nhiều dạng câu hỏi hơn nhưng vẫn pin seed/hash. Tôi đã đối chiếu dữ liệu báo cáo với `papers_clean.json` và không ghi secret.

