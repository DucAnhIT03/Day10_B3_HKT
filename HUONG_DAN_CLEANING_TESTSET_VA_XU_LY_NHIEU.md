# Hướng dẫn làm sạch dữ liệu, bộ đánh giá và xử lý dữ liệu nhiễu

Tài liệu này mô tả cách dự án lấy dữ liệu Crossref, làm sạch dữ liệu cho hệ thống RAG, đóng băng bộ câu hỏi đánh giá, tạo lỗi có kiểm soát, phục hồi dữ liệu và sử dụng dashboard. Tên trường dữ liệu, tên metric và lệnh được giữ nguyên để khớp với mã nguồn; phần giải thích được viết hoàn toàn bằng tiếng Việt.

## 1. Tổng quan luồng dữ liệu

```text
Crossref API
  → lưu phản hồi HTTP thô
  → chuyển thành PaperRecord
  → làm sạch và chuẩn hóa
  → tạo text_for_embedding
  → lập chỉ mục ChromaDB
  → đóng băng bộ câu hỏi
  → đánh giá trạng thái đối chứng
  → gây nhiễu có kiểm soát
  → đánh giá trạng thái bị nhiễu
  → phục hồi từ dữ liệu thô đã lưu
  → đánh giá lại và so sánh
```

Ba trạng thái được dùng trong thí nghiệm:

| Tên kỹ thuật | Cách gọi trong giao diện | Ý nghĩa |
|---|---|---|
| `Baseline` | Đối chứng | Dữ liệu sạch ban đầu |
| `Corrupted` | Bị nhiễu | Dữ liệu đã bị làm hỏng có kiểm soát |
| `Repaired` | Đã phục hồi | Dữ liệu được dựng lại từ ảnh chụp dữ liệu thô |

## 2. Thu thập dữ liệu Crossref

Mã nguồn chính nằm trong `src/ingestion/crossref.py`.

Pipeline gọi endpoint `https://api.crossref.org/works` theo từ khóa cấu hình, mặc định là `machine learning`. Chỉ bản ghi có tiêu đề và có nội dung tóm tắt từ `abstract` hoặc `description` mới được chuyển thành `PaperRecord`.

Khi Crossref trả về lỗi tạm thời như HTTP `429` hoặc `503`, chương trình thử lại theo cơ chế backoff. Điều này tránh làm pipeline thất bại chỉ vì giới hạn tần suất hoặc dịch vụ tạm gián đoạn.

Hai ảnh chụp dữ liệu nguồn được lưu riêng:

- `data/raw/crossref_response.json`: phản hồi HTTP nguyên bản để kiểm toán nguồn.
- `data/raw/crossref_records.json`: danh sách đã parse về cấu trúc phẳng `PaperRecord`.
- `data/raw/crossref_provenance.json`: URL request thật, thời điểm lấy, HTTP status, số bản ghi và SHA-256 của hai file nguồn.

Không nên bỏ qua hai file này. Chúng là bằng chứng về đầu vào thật sự của lần chạy và là nguồn duy nhất dùng để phục hồi ở pha sau.

## 3. Dữ liệu được làm sạch như thế nào

Mã nguồn chính nằm trong `src/ingestion/cleaning.py`.

### 3.1 Loại bản ghi không dùng được

Một bản ghi bị loại nếu gặp một trong các điều kiện sau:

- Không có `title`.
- Không có `paper_id`.
- `summary` sau khi bỏ thẻ và chuẩn hóa có ít hơn 100 ký tự.

Ngưỡng 100 ký tự giúp loại các tóm tắt quá ngắn, vì chúng thường không cung cấp đủ ngữ nghĩa cho truy xuất vector hoặc trả lời câu hỏi.

### 3.2 Làm sạch văn bản

Tiêu đề, tóm tắt và các trường văn bản được xử lý theo thứ tự:

1. Giải mã HTML entity, ví dụ `&lt;` thành `<`.
2. Xóa comment XML/HTML.
3. Xóa các thẻ như `<jats:p>`, `<b>` và các thẻ tương tự.
4. Giải mã entity còn lại.
5. Gộp khoảng trắng thừa về một khoảng trắng.

Nhờ vậy, nội dung dùng cho embedding không còn markup gây nhiễu.

### 3.3 Chuẩn hóa tác giả và thể loại

Tác giả từ Crossref thường có dạng dict lồng nhau, ví dụ `given` và `family`. Pipeline ghép các phần này thành tên đầy đủ, loại giá trị rỗng và loại trùng không phân biệt hoa thường.

- Danh sách tác giả được giữ ở `authors`.
- Chuỗi tác giả cách nhau bằng dấu phẩy được lưu ở `authors_joined`.
- Danh sách thể loại được giữ ở `categories`.
- Chuỗi thể loại cách nhau bằng dấu phẩy được lưu ở `categories_joined`.

Nếu `primary_category` rỗng nhưng `categories` có dữ liệu, thể loại đầu tiên được chọn làm thể loại chính.

### 3.4 Chuẩn hóa ngày và tính độ tươi mới

`published` và `updated` được chuyển về `YYYY-MM-DD`. Ngày không parse được được để rỗng thay vì tạo giá trị sai.

`age_days` được tính như sau:

```text
age_days = ngày chạy pipeline theo UTC - ngày xuất bản
```

Trường này được dùng để kiểm tra độ tươi mới. Ngưỡng hiện tại của dự án là 180 ngày.

### 3.5 Tạo nội dung cho embedding

Mỗi bài báo có một trường `text_for_embedding` theo mẫu cố định:

```text
Title: [title] | Authors: [authors_joined] | Summary: [summary]
```

Tiêu đề cung cấp chủ đề chính, tác giả hỗ trợ câu hỏi thực thể, còn tóm tắt cung cấp ngữ nghĩa chi tiết. Chuỗi này được đưa vào mô hình `sentence-transformers/all-MiniLM-L6-v2` để tạo vector 384 chiều.

### 3.6 Xử lý trùng lặp và lưu kết quả

Dữ liệu được sắp xếp ổn định theo ngày xuất bản và `paper_id`, sau đó loại trùng theo:

1. `paper_id`, không phân biệt hoa thường.
2. Cặp `title` và `summary`.

Kết quả được lưu ở:

- `data/clean/papers_clean.csv`
- `data/clean/papers_clean.json`

## 4. Bộ câu hỏi đánh giá đóng băng

Mã nguồn chính nằm trong `src/evaluation/testset.py`. File kết quả là `data/eval/test_set.json`.

### 4.1 Cách tạo bộ câu hỏi

Hàm tạo test set chỉ dùng dữ liệu sạch có đủ `paper_id`, `title` và `summary`. Dữ liệu được sắp xếp theo `paper_id`, sau đó chọn một tập con xác định. Vì không chọn ngẫu nhiên, cùng một ảnh chụp dữ liệu sạch sẽ tạo ra cùng một bộ câu hỏi.

Các dạng câu hỏi gồm:

- Hỏi trọng tâm chính của bài báo.
- Hỏi tác giả của bài báo.
- Hỏi ngày xuất bản.
- Hỏi thể loại của bài báo khi dữ liệu có sẵn.

Pipeline hiện tạo 7 câu hỏi, nằm trong yêu cầu từ 5 đến 10 câu. Mỗi câu tuân thủ schema:

```json
{
  "id": "q1",
  "question_type": "factual",
  "question": "Câu hỏi có đáp án trực tiếp trong dữ liệu",
  "ground_truth": "Đáp án chuẩn trích từ dữ liệu sạch",
  "ground_truth_doc_ids": ["paper_id_chứa_đáp_án"]
}
```

Nội dung câu hỏi và đáp án hiện giữ ngôn ngữ của dữ liệu khoa học nguồn. Không dịch trực tiếp file đã đóng băng sau khi có baseline, vì việc đó sẽ thay đổi bài kiểm tra và làm mất tính so sánh của thí nghiệm.

Dashboard sử dụng `data/eval/test_set_vi.json` để hiển thị câu hỏi, đáp án chuẩn và các câu trả lời phổ biến bằng tiếng Việt. File này chỉ là bản dịch giao diện, có hash tham chiếu về `test_set.json` và không được dùng để tính retrieval hay Token F1. Nguyên văn tiếng Anh vẫn có thể mở trong giao diện khi cần kiểm tra nguồn.

### 4.2 Vì sao phải đóng băng trước khi đánh giá

Baseline, dữ liệu bị nhiễu và dữ liệu đã phục hồi phải thi trên cùng một đề. Nếu tạo lại câu hỏi sau mỗi trạng thái, độ khó, tài liệu đáp án hoặc cách diễn đạt có thể thay đổi. Khi đó chênh lệch metric không còn phản ánh tác động của chất lượng dữ liệu mà phản ánh việc đề kiểm tra đã đổi.

Bộ câu hỏi đóng băng bảo đảm:

- Cùng câu hỏi.
- Cùng đáp án chuẩn.
- Cùng `ground_truth_doc_ids`.
- Cùng cách tính metric.

### 4.3 Nếu tài liệu đáp án bị thiếu ở pha sau

Không xóa câu hỏi và không thay `ground_truth_doc_ids` để làm đẹp kết quả. Cần xử lý theo thứ tự:

1. Ghi nhận đây là lỗi toàn vẹn dữ liệu và để retrieval miss xuất hiện trong metric.
2. Kiểm tra quality report và corruption log để tìm nguyên nhân.
3. Phục hồi tài liệu từ `data/raw/crossref_records.json`.
4. Chạy lại cleaning và dựng lại toàn bộ index ChromaDB.
5. Đánh giá lại bằng chính test set cũ.

Nếu tài liệu nguồn thật sự không còn hợp lệ và không thể phục hồi, cần tạo một phiên bản test set mới có mã phiên bản riêng. Kết quả cũ vẫn phải được giữ để truy vết; tuyệt đối không sửa âm thầm bộ đã đóng băng.

## 5. Khi dữ liệu bị nhiễu, hệ thống xử lý thế nào

Mã gây nhiễu nằm trong `src/ingestion/corruption.py`. Luồng đánh giá và phục hồi nằm trong `src/pipelines/corruption_flow.py`.

### 5.1 Các lỗi được tạo có kiểm soát

Lần chạy hiện tại tạo 5 kịch bản:

| Kịch bản | Cách gây lỗi | Tác động dự kiến |
|---|---|---|
| Xóa tóm tắt | Gán `summary` thành rỗng | Giảm completeness và mất ngữ nghĩa trả lời |
| Làm cũ ngày xuất bản | Đổi ngày mới thành `2000-01-01` | Làm kiểm tra freshness thất bại |
| Chèn nhiễu nội dung | Thêm marker và văn bản không liên quan vào `text_for_embedding` | Làm vector lệch khỏi nội dung thật |
| Tạo bản ghi trùng | Nhân đôi bản ghi, giữ nguyên ID | Làm uniqueness thất bại và gây thiên lệch index |
| Xóa tài liệu đáp án | Loại một bản ghi thuộc `ground_truth_doc_ids` | Làm retrieval không thể tìm thấy đáp án đó |

Ba tài liệu trong bộ đáp án chuẩn đã bị tác động, vì vậy thí nghiệm đo được thay đổi thật thay vì chỉ làm hỏng các bài báo không bao giờ được hỏi.

### 5.2 Phát hiện lỗi

Sau khi dữ liệu bị nhiễu được lập chỉ mục lại, pipeline chạy hai nhóm kiểm tra:

- Chất lượng: số dòng, completeness, uniqueness, độ dài summary và các điều kiện hợp lệ.
- Độ tươi mới: số bản ghi quá cũ và tuổi lớn nhất.

Trạng thái bị nhiễu hiện chỉ đạt 5/9 phép kiểm tra chất lượng, có một bản ghi quá cũ với tuổi 9.714 ngày; cả quality và freshness đều `FAIL`.

### 5.3 Ảnh hưởng đến RAG

Kết quả hiện tại:

| Chỉ số | Đối chứng | Bị nhiễu | Đã phục hồi |
|---|---:|---:|---:|
| `retrieval_hit_rate` | 1,0000 | 0,5714 | 1,0000 |
| `mean_token_f1` | 1,0000 | 0,3099 | 1,0000 |
| Chất lượng dữ liệu | ĐẠT | KHÔNG ĐẠT | ĐẠT |
| Độ tươi mới | ĐẠT | KHÔNG ĐẠT | ĐẠT |

Kịch bản ảnh hưởng trực tiếp và nghiêm trọng nhất đến retrieval là xóa tài liệu nằm trong `ground_truth_doc_ids`, vì tài liệu đúng không còn tồn tại trong index. Chèn nhiễu vào `text_for_embedding` cũng tác động mạnh vì vector được tạo từ nội dung sai, làm tài liệu đúng bị đẩy xuống khỏi top-k.

### 5.4 Cách phục hồi

Repair không sửa trực tiếp file CSV bị nhiễu. Pipeline thực hiện:

1. Đọc `data/raw/crossref_records.json`.
2. Chạy lại đúng logic cleaning chuẩn.
3. Ghi dữ liệu đã phục hồi.
4. Dựng lại index ChromaDB từ đầu.
5. Chạy lại bộ câu hỏi đã đóng băng.
6. So sánh với đối chứng và trạng thái bị nhiễu.

Không fetch lại Crossref khi repair vì API có thể đã thay đổi dữ liệu hoặc thứ tự bản ghi. Dùng ảnh chụp raw cũ giúp cùng một đầu vào tạo ra cùng một kết quả, không phụ thuộc mạng, tránh rate limit và bảo đảm kiểm toán được.

## 6. Ý nghĩa các metric

### `retrieval_hit_rate`

Chỉ số này đo thành phần truy xuất. Một câu được tính là trúng khi ít nhất một `ground_truth_doc_ids` xuất hiện trong các tài liệu top-k lấy từ ChromaDB.

Nó không trực tiếp đo độ hay của câu trả lời LLM. Retrieval có thể tìm đúng nhưng LLM vẫn trả lời thiếu, dài dòng hoặc diễn đạt khác đáp án chuẩn.

### `mean_token_f1`

Token F1 đo độ chồng lấp từ vựng giữa câu trả lời dự đoán và `ground_truth`. Điểm có thể thấp dù retrieval đúng vì:

- LLM diễn đạt đồng nghĩa nhưng dùng từ khác.
- Câu trả lời có thêm giải thích.
- Cách chuẩn hóa dấu câu và token khác nhau.
- Đáp án đúng về nghĩa nhưng không trùng hoàn toàn bề mặt từ.

Trong lần chạy hiện tại, hệ thống chưa có API key LLM nên `judge_mode` là `not_configured`, `judge_samples` bằng 0 và các điểm judge được để `null`. Hệ thống không tự tạo điểm giả. Muốn có kết quả bộ chấm LLM thật, cần cấu hình `.env` rồi chạy lại pipeline.

Câu trả lời không dùng dữ liệu mẫu. Mỗi answer artifact ghi thêm `answer_mode`, `answer_source_doc_id` và `answer_source_field`, nhờ đó có thể truy ngược câu trả lời về trường cụ thể của bài báo Crossref đã lưu. Riêng dữ liệu trong `papers_corrupted.*` là dữ liệu sai có chủ đích theo yêu cầu thí nghiệm; mọi thay đổi đều xuất phát từ bản ghi Crossref thật và được ghi trong `corruption_log.json`.

## 7. Hướng dẫn sử dụng

### 7.1 Cài môi trường

Cách khuyến nghị:

```powershell
uv sync
```

Hoặc dùng pip trong môi trường ảo:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

### 7.2 Cấu hình LLM

```powershell
Copy-Item .env.example .env
```

Mở `.env`, chọn provider và chỉ điền API key cần dùng. Không commit `.env` hoặc khóa thật lên Git.

### 7.3 Chạy pipeline đối chứng

```powershell
uv run python script/run_phase1.py
```

Nếu dùng pip:

```powershell
python script/run_phase1.py
```

### 7.4 Chạy gây nhiễu và phục hồi

```powershell
uv run python script/run_corruption_flow.py
```

Nếu dùng pip:

```powershell
python script/run_corruption_flow.py
```

### 7.5 Mở giao diện

```powershell
python -m streamlit run streamlit_app.py
```

Giao diện gồm năm màn hình:

- **Tổng quan:** so sánh chỉ số của ba trạng thái.
- **Chất lượng dữ liệu:** xem từng quality check và freshness check.
- **Đánh giá:** xem câu hỏi, đáp án chuẩn, câu trả lời và metric theo từng trạng thái.
- **Kho dữ liệu:** lọc và kiểm tra dữ liệu sạch, bị nhiễu hoặc đã phục hồi.
- **Kiểm toán:** kiểm tra sự tồn tại của artifact, corruption log và tải báo cáo.

### 7.6 Chạy kiểm thử

```powershell
python -m pytest -q
```

Các test kiểm tra hợp đồng artifact C2-C4, tính nhất quán của metric, độ an toàn của `.env.example` và smoke test cho các màn hình Streamlit.

## 8. Các file đầu ra quan trọng

| Nhóm | File |
|---|---|
| Dữ liệu thô | `data/raw/crossref_response.json` |
| Dữ liệu thô đã parse | `data/raw/crossref_records.json` |
| Minh chứng nguồn gốc | `data/raw/crossref_provenance.json` |
| Dữ liệu sạch | `data/clean/papers_clean.csv`, `data/clean/papers_clean.json` |
| Bộ đánh giá | `data/eval/test_set.json` |
| Kết quả đối chứng | `data/results/baseline_metrics.json`, `data/results/baseline_answers.json` |
| Dữ liệu bị nhiễu | `data/clean/papers_corrupted.csv` |
| Nhật ký gây nhiễu | `data/results/corruption_log.json` |
| Báo cáo chất lượng | `data/quality/` |
| Báo cáo đối chứng | `data/reports/phase1_report.md` |
| Báo cáo so sánh | `data/reports/corruption_report.md` |

## 9. Checklist trước khi nộp

- Chạy `python -m pytest -q` và bảo đảm tất cả test đạt.
- Chạy lại cả hai pipeline nếu raw snapshot hoặc logic cleaning thay đổi.
- Kiểm tra đủ artifact C2, C3 và C4 trên màn hình **Kiểm toán**.
- Không sửa `data/eval/test_set.json` sau khi đã tạo baseline, trừ khi chủ động tạo phiên bản thí nghiệm mới.
- Không commit `.env`, API key hoặc credential.
- Điền thông tin còn thiếu trong `report/group_report.md` và `report/individual_report.md` trước khi nộp.
