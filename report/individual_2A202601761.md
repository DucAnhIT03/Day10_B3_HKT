# Báo cáo cá nhân — Vũ Đăng Huy

## 1. Thông tin

| Trường | Nội dung |
|---|---|
| Họ tên | Vũ Đăng Huy |
| MSSV | 2A202601761 |
| Vai trò | Controlled corruption & repair owner |
| Module | `src/ingestion/corruption.py` phối hợp `src/pipelines/corruption_flow.py` |
| Artifact chính | `data/clean/papers_corrupted.csv`, `data/results/corruption_log.json` |
| Ngày xác nhận | 2026-08-06 |

## 2. Phạm vi và kết quả bàn giao

Tôi triển khai corruption deterministic, có audit log và bắt buộc overlap với frozen ground-truth IDs. Log ghi 5 kịch bản, 3 DOI mục tiêu, số dòng trước/sau, thay đổi trước/sau và assertion an toàn. Dữ liệu lỗi là bản dẫn xuất có kiểm soát từ snapshot Crossref thật, không được đánh dấu là observed source data.

## 3. Các kịch bản đã thực hiện

| Kịch bản | Đối tượng | Tác động |
|---|---|---|
| Blank summary | `10.1093/sleep/zsag091.0346` | 2491 → 0 ký tự |
| Stale date | cùng DOI | 2026-05-08 → 2000-01-01, age 90 → 9714 |
| Add noise | cùng DOI và `10.1111/exsy.70341` | thêm marker và 3479 ký tự nhiễu |
| Duplicate | `10.1111/exsy.70341` | giữ nguyên ID, append 1 dòng |
| Drop ground truth | `10.1007/s10278-026-02086-9` | xóa 1 tài liệu của q1 |

Tổng input/output là 24/24 vì duplicate +1 và drop −1. Assertions `at_least_three_scenarios=true` và `ground_truth_overlap=true` đều được ghi trong log.

## 4. Quyết định kỹ thuật và lỗi đã xử lý

- **Quyết định:** target corruption lấy theo `ground_truth_doc_ids` thay vì chọn ngẫu nhiên. Nếu lỗi không chạm tài liệu được hỏi, metrics có thể không thay đổi và thí nghiệm mất ý nghĩa.
- **Lỗi:** corruption có thể vô tình làm mất toàn bộ dataset hoặc không tạo FAIL. Code yêu cầu tối thiểu 3 target, ghi log trước khi flow đánh giá và cuối flow kiểm tra corrupted quality/freshness phải FAIL.
- **Xác minh:** corrupted quality fail summary completeness, uniqueness, summary_min_length, freshness; retrieval 0.5714; repaired quality PASS và retrieval 1.0000.

## 5. Repair và hiểu biết end-to-end

Repair không cố “che” ô lỗi trong `papers_corrupted.csv`. Flow đọc `data/raw/crossref_records.json`, chạy lại cleaning chuẩn, build collection repaired và evaluate trên chính frozen set. Cách này loại bỏ summary/date/noise/duplicate/drop do corruption và giữ tính tái lập kể cả khi API Crossref thay đổi sau đó.

## 6. Phân tích kết quả

Tác động mạnh nhất lên retrieval là drop ground-truth record vì candidate không còn tài liệu đúng. Add noise làm thay đổi khoảng cách embedding; blank summary cũng làm giảm nội dung trả lời. Stale date và duplicate được quality monitor phát hiện rõ dù không nhất thiết làm mọi câu hỏi thất bại.

## 7. Hướng cải thiện và cam kết

Có thể thêm corruption cho encoding, markup hỏng và metadata sai kiểu; mỗi kịch bản cần seed, overlap check và expected signal riêng. Tôi đã đối chiếu log với CSV/JSON và không đưa API key/token vào artifact.

