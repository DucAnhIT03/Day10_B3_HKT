# Ngày 10 - Quy trình và giám sát dữ liệu

## Mục tiêu bài lab

Bài thực hành mô phỏng quy trình xây dựng và vận hành luồng dữ liệu cho một hệ thống RAG sử dụng dữ liệu bài báo học thuật từ Crossref.

Học viên sẽ thực hiện toàn bộ vòng đời dữ liệu:

- Lấy dữ liệu từ nguồn bên ngoài và lưu lại các tệp dữ liệu thô để có thể truy vết.
- Làm sạch, chuẩn hóa và chuyển dữ liệu sang cấu trúc phù hợp để tạo vector biểu diễn.
- Tạo vector biểu diễn, nạp dữ liệu vào ChromaDB và dùng kho dữ liệu này để trả lời câu hỏi.
- Xây bộ câu hỏi đánh giá và đo chất lượng truy xuất/câu trả lời trên dữ liệu sạch.
- Chủ động tạo các lỗi như thiếu bản ghi, tóm tắt rỗng, văn bản nhiễu, ngày cũ và dữ liệu trùng.
- Đo ảnh hưởng của dữ liệu lỗi lên chất lượng tác tử bằng cùng một bộ câu hỏi đánh giá.
- Phục hồi dữ liệu từ nguồn thô, chạy đánh giá lại và so sánh ba trạng thái: đối chứng, bị nhiễu và đã phục hồi.
- Tạo báo cáo chất lượng, độ tươi mới và báo cáo so sánh để phát hiện vấn đề trước khi người dùng nhận câu trả lời sai.

Trọng tâm của bài không chỉ là làm cho ETL chạy được. Học viên phải **chứng minh bằng tệp minh chứng và chỉ số rằng chất lượng dữ liệu ảnh hưởng trực tiếp đến chất lượng của RAG/tác tử**, đồng thời cho thấy pipeline có thể phát hiện và phục hồi sau lỗi dữ liệu.

## Luồng thực hiện và đầu ra

Quy trình hoàn chỉnh đi theo luồng:

```text
Crossref API
    -> dữ liệu thô
    -> dữ liệu sạch
    -> vector biểu diễn + ChromaDB
    -> đánh giá RAG
    -> báo cáo chất lượng/độ tươi mới
    -> dữ liệu bị nhiễu
    -> đánh giá tác động
    -> phục hồi từ dữ liệu thô
    -> so sánh đối chứng/bị nhiễu/đã phục hồi
```

Kết thúc bài lab, học viên cần có:

- Quy trình đối chứng chạy từ đầu đến cuối trên dữ liệu sạch.
- Quy trình gây nhiễu tạo được dữ liệu lỗi có chủ đích.
- Quy trình phục hồi dựng lại dữ liệu và chạy đánh giá lại.
- Chỉ số và câu trả lời của tác tử ở cả ba trạng thái để đối chiếu.
- Báo cáo chất lượng, độ tươi mới và so sánh trong `data/`.

Xem yêu cầu chi tiết tại:

- [Hướng dẫn từng bước](Guide.md)
- [Hướng dẫn làm sạch, bộ đánh giá và xử lý dữ liệu nhiễu](HUONG_DAN_CLEANING_TESTSET_VA_XU_LY_NHIEU.md)
- [Rubric chấm điểm](Rubric.md)

## 1. Yêu cầu trước khi bắt đầu

- **Python 3.11, 3.12 hoặc 3.13** (theo `pyproject.toml` và `uv.lock`)
- Khuyến nghị dùng [uv](https://docs.astral.sh/uv/getting-started/installation/) để cài đúng thư viện từ file khóa phiên bản
- Internet để lấy dữ liệu từ Crossref và tải mô hình biểu diễn lần đầu
- Khóa API của ít nhất một nhà cung cấp LLM nếu chạy các bước có gọi LLM

Nếu máy có nhiều phiên bản Python, hãy chọn Python trong khoảng 3.11-3.13 trước khi cài thư viện.

## 2. Cài môi trường

### Cách A - Dùng uv (khuyến nghị)

Tại thư mục gốc của dự án:

```bash
uv sync
```

`uv sync` tạo môi trường `.venv`, cài dự án và các thư viện theo `uv.lock`.

### Cách B - Dùng pip

Tạo và kích hoạt môi trường ảo.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

> Không chỉ chạy `pip install -r requirements.txt`: lệnh đó cài các thư viện nhưng không cài gói nằm trong `src/`. `pip install -e .` cài cả dự án và các thư viện cần thiết.

## 3. Cấu hình `.env`

Tạo `.env` từ file mẫu.

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

macOS/Linux:

```bash
cp .env.example .env
```

Mặc định dự án dùng Gemini:

```dotenv
LLM_PROVIDER=gemini
LLM_MODEL=gemini-2.5-flash
GOOGLE_API_KEY=dien_khoa_cua_ban_tai_day
```

Dự án cũng hỗ trợ `openai`, `anthropic`, `openrouter`, `ollama` và endpoint tùy chỉnh tương thích OpenAI. Chỉ điền thông tin xác thực của nhà cung cấp bạn sử dụng.

Không commit `.env`, khóa API hoặc bí mật lên GitHub.

## 4. Hiểu mã khởi đầu trước khi lập trình

Các thư mục chính:

| Thư mục              | Chức năng                                       |
| ---------------------- | ------------------------------------------------- |
| `src/core/`          | Cấu hình, đường dẫn và tiện ích dùng chung |
| `src/ingestion/`     | Lấy dữ liệu Crossref, làm sạch và gây nhiễu |
| `src/retrieval/`     | Vector biểu diễn, ChromaDB, nhà cung cấp LLM và tác tử |
| `src/evaluation/`    | Tạo bộ câu hỏi và tính chỉ số |
| `src/observability/` | Kiểm tra chất lượng, độ tươi mới và tạo báo cáo |
| `src/pipelines/`     | Điều phối quy trình đối chứng và gây nhiễu |
| `script/`            | Hai điểm vào để chạy pipeline |
| `data/`              | Tệp minh chứng sinh ra khi chạy bài thực hành |

Mã khởi đầu cố ý chứa `TODO(student)` và `NotImplementedError`. Đây là trạng thái mong đợi, không phải lỗi cài đặt.

Tìm tất cả phần cần hoàn thành:

```bash
rg -n "TODO\(student\)|NotImplementedError" src
```

Nếu chưa cài `rg`, dùng một trong các lệnh sau.

Windows PowerShell:

```powershell
Get-ChildItem src -Recurse -Filter *.py | Select-String -Pattern 'TODO\(student\)|NotImplementedError'
```

macOS/Linux:

```bash
grep -RInE 'TODO\(student\)|NotImplementedError' src
```

Hoặc dùng chức năng tìm kiếm của VS Code với từ khóa `TODO(student)`.

## 5. Thứ tự thực hiện

### Pha 1 - Đối chứng với dữ liệu sạch

1. Hoàn thiện bước lấy dữ liệu Crossref trong `src/ingestion/crossref.py`.
2. Hoàn thiện bước làm sạch trong `src/ingestion/cleaning.py`.
3. Tạo bộ câu hỏi đánh giá trong `src/evaluation/testset.py`.
4. Hoàn thiện kiểm tra chất lượng/độ tươi mới và báo cáo trong `src/observability/`.
5. Ghép các bước trong `src/pipelines/phase1.py`.
6. Chạy trạng thái đối chứng:

```bash
uv run python script/run_phase1.py
```

Nếu dùng pip và đã kích hoạt `.venv`:

```bash
python script/run_phase1.py
```

### Pha 2 - Gây nhiễu, phục hồi và so sánh

Chỉ bắt đầu pha này sau khi trạng thái đối chứng chạy thành công.

1. Hoàn thiện logic gây nhiễu trong `src/ingestion/corruption.py`.
2. Ghép các bước gây nhiễu, đánh giá, phục hồi và so sánh trong `src/pipelines/corruption_flow.py`.
3. Chạy quy trình:

```bash
uv run python script/run_corruption_flow.py
```

Nếu dùng pip:

```bash
python script/run_corruption_flow.py
```

## 6. Kiểm tra kết quả

Sau trạng thái đối chứng, tối thiểu cần kiểm tra:

- `data/raw/`: phản hồi thô, bản ghi và manifest nguồn gốc từ Crossref
- `data/clean/`: dữ liệu CSV/JSON đã làm sạch
- `data/embeddings/`: file cấu hình của vector biểu diễn
- `data/eval/`: bộ câu hỏi đánh giá
- `data/results/baseline_metrics.json`: chỉ số của trạng thái đối chứng
- `data/quality/`: báo cáo chất lượng và độ tươi mới
- `data/reports/phase1_report.md`: báo cáo đối chứng

Sau quy trình gây nhiễu, kiểm tra thêm:

- dữ liệu và chỉ số của trạng thái bị nhiễu/đã phục hồi trong `data/`
- `data/results/corruption_log.json`
- `data/reports/corruption_report.md`

Các chỉ số trọng tâm:

- `retrieval_hit_rate`
- `mean_token_f1`
- `judge_accuracy`
- `mean_judge_score`
- trạng thái chất lượng dữ liệu và độ tươi mới

Mục tiêu không chỉ là pipeline chạy xong, mà phải có bằng chứng cho thấy dữ liệu nhiễu làm thay đổi chất lượng tác tử và bước phục hồi giúp lấy lại chất lượng.

## 7. Lỗi cài đặt thường gặp

| Triệu chứng                                         | Nguyên nhân thường gặp                          | Cách kiểm tra/xử lý                                                             |
| ----------------------------------------------------- | ---------------------------------------------------- | ----------------------------------------------------------------------------------- |
| `requires a different Python`                       | Python nằm ngoài khoảng 3.11-3.13                 | Chạy`python --version`, chọn Python phù hợp rồi tạo lại `.venv`          |
| `No module named 'pipelines'` | Mới cài `requirements.txt`, chưa cài dự án | Trong `.venv`, chạy `python -m pip install -e .` |
| `GOOGLE_API_KEY is required` | Nhà cung cấp mặc định là Gemini nhưng chưa có khóa | Điền `GOOGLE_API_KEY` hoặc đổi `LLM_PROVIDER` sang nhà cung cấp đã cấu hình |
| `NotImplementedError: Student task...` | Chạm tới phần mã khởi đầu chưa hoàn thiện | Mở đúng file được ghi trong traceback và hoàn thành `TODO(student)` |
| Crossref trả `429`/`503` | Bị giới hạn tần suất hoặc lỗi tạm thời | Kiểm tra cơ chế thử lại/backoff trong `src/ingestion/crossref.py` |
| Chạy quy trình gây nhiễu nhưng thiếu tệp đối chứng | Chưa chạy xong Pha 1 | Chạy đối chứng và kiểm tra `data/results/baseline_metrics.json` trước |

## 8. Checklist trước khi nộp

- [ ] Cài đặt được trên môi trường sạch bằng một trong hai cách ở trên
- [ ] Quy trình đối chứng chạy từ đầu đến cuối
- [ ] Quy trình gây nhiễu chạy sau đối chứng
- [ ] Có đầy đủ dữ liệu thô, dữ liệu sạch, vector biểu diễn, bộ đánh giá, kiểm tra chất lượng và báo cáo
- [ ] Chỉ số/báo cáo khớp với tệp minh chứng thực tế
- [ ] Chứng minh được ba trạng thái đối chứng/bị nhiễu/đã phục hồi bằng số liệu
- [ ] Không có khóa API hoặc `.env` trong Git
- [ ] Đã đối chiếu [Rubric.md](Rubric.md)

## 9. Bảng điều khiển và kiểm thử tự động

Sau khi chạy đối chứng và quy trình gây nhiễu, mở bảng điều khiển minh chứng:

```bash
python -m streamlit run streamlit_app.py
```

Bảng điều khiển đọc trực tiếp các tệp minh chứng trong `data/` và cung cấp:

- bảng so sánh Đối chứng - Bị nhiễu - Đã phục hồi;
- kiểm tra chất lượng/độ tươi mới theo từng trạng thái;
- trình duyệt bộ đánh giá đã đóng băng và câu trả lời;
- trình duyệt kho dữ liệu sạch/bị nhiễu/đã phục hồi;
- nhật ký kiểm toán dữ liệu nhiễu và các báo cáo đã tạo.

Chạy kiểm thử hợp đồng dữ liệu và kiểm thử nhanh giao diện:

```bash
python -m pytest -q
```

Các mẫu `report/group_report.md` và `report/individual_report.md` vẫn cần được nhóm điền thông tin thành viên, phân công và phần nhận xét cá nhân trước khi nộp.
