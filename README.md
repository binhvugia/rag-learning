# Simple RAG: hỏi đáp tài liệu PDF bằng LLM chạy trên máy

Bạn đặt câu hỏi bằng tiếng Việt hoặc tiếng Anh về một bộ tài liệu PDF. Hệ thống tìm các đoạn liên quan trong tài liệu, rồi cho một LLM trả lời **chỉ dựa trên các đoạn đó**, kèm tên file và số trang làm nguồn. Nếu tài liệu không có thông tin, hệ thống trả lời là không biết thay vì tự bịa.

- Tự viết bằng Python, **không dùng LangChain hay LlamaIndex**, để thấy rõ từng bước của RAG (Retrieval-Augmented Generation).
- Chạy hoàn toàn **trên máy cá nhân**: model chạy bằng [Ollama](https://ollama.com), vector lưu trong [Chroma](https://www.trychroma.com). Không gửi dữ liệu ra ngoài.
- Chạy được bằng **Docker** với **giao diện web**: hỏi đáp, API JSON, thêm tài liệu mới, xem và so sánh cách cắt chunk, thống kê chunk đã được dùng.
- Mọi tham số nằm trong `config.yaml`, mỗi lần chạy đều ghi log vào `runs/`, mỗi chunk có `chunk_id` cố định.
- Có bộ câu hỏi test để đo độ chính xác khi thay đổi tham số.
- Đọc được PDF scan và ảnh chụp (OCR), mặc định đang tắt vì bộ tài liệu hiện tại không có trang scan.

Đây là project học tập. Mọi tài liệu dùng trong project đều là tài liệu công khai, không có dữ liệu khách hàng.

## Mục lục

1. [Ví dụ](#ví-dụ)
2. [Chạy thử nhanh](#chạy-thử-nhanh): bằng Docker (khuyên dùng) hoặc bằng Python
3. [Giao diện web](#giao-diện-web)
4. [Cách hoạt động](#cách-hoạt-động)
5. [Kết quả đánh giá](#kết-quả-đánh-giá)
6. [Cấu trúc thư mục](#cấu-trúc-thư-mục)
7. [Hướng dẫn chi tiết](#hướng-dẫn-chi-tiết): cấu hình, log, chunk_id, Docker, OCR
8. [Bộ tài liệu](#bộ-tài-liệu)
9. [Giới hạn và hướng phát triển](#giới-hạn-và-hướng-phát-triển)

## Ví dụ

Kết quả chạy thật (rút gọn) với một câu hỏi tiếng Việt trên tài liệu tiếng Anh:

```text
> python query.py "Một subnet /26 có bao nhiêu host sử dụng được?"

Một subnet /26 có 62 host sử dụng được [1].

Sources:
  [1] networking_basics_subnetting.pdf, page 2  (score 0.69)
  [2] networking_basics_subnetting.pdf, page 1  (score 0.67)
  ...
```

Và với một câu hỏi mà tài liệu không có câu trả lời:

```text
> python query.py "What is the name of the CEO of Northwind Coffee Co.?"

I don't know based on the provided documents.
```

`[1]` là số thứ tự của đoạn tài liệu mà model đã dùng. `score` cho biết đoạn đó giống câu hỏi đến mức nào (từ 0 đến 1, càng lớn càng giống).

## Chạy thử nhanh

**Cần có:** [Ollama](https://ollama.com), RAM tối thiểu 8 GB (nên có 16 GB), khoảng 6 GB ổ cứng cho model, và [Docker Desktop](https://www.docker.com/products/docker-desktop/) (cách 1) hoặc Python 3.10 trở lên (cách 2).

Tải model (làm một lần, Ollama phải đang chạy):

```bash
ollama pull bge-m3          # model embedding: biến chữ thành vector, hỗ trợ tiếng Việt
ollama pull qwen2.5:7b      # model trả lời. Máy yếu: dùng qwen2.5:3b và sửa llm_model trong config.yaml
```

Repo đã có sẵn 14 PDF trong `docs/` và index Chroma trong `chroma_db/` (974 chunk), nên **không cần embed lại**.

### Cách 1: Docker và giao diện web (khuyên dùng)

```bash
git clone https://github.com/binhvugia/rag-learning.git
cd rag-learning
docker compose build              # lần đầu mất vài phút
docker compose run --rm seed      # chép index chroma_db/ trong repo vào Docker volume, làm một lần
docker compose up -d              # bật Chroma server và trang web
```

Mở **http://localhost:8501/ask** để hỏi. Các trang khác xem ở [Giao diện web](#giao-diện-web).

Hỏi bằng dòng lệnh trong Docker:

```bash
docker compose run app python query.py "How many weeks of FMLA leave can an employee take?"
```

Tắt: `docker compose down`. Những lần sau chỉ cần `docker compose up -d`.

### Cách 2: Python trên máy (không dùng Docker)

```bash
git clone https://github.com/binhvugia/rag-learning.git
cd rag-learning
python -m venv venv
venv\Scripts\activate       # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
python query.py "How many days of annual leave does a full-time employee get from the third year?"
```

Trên Windows PowerShell, nếu lệnh `activate` báo lỗi "running scripts is disabled", chạy lệnh này trước:
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`

Cách 2 dùng thư mục `chroma_db/` trên máy, độc lập với index trong Docker volume của cách 1. Tài liệu thêm qua trang web (cách 1) chỉ có trong Docker, cho tới khi chạy `docker compose run --rm export` để chép ra `chroma_db/`.

### Các lệnh khác

Thêm `docker compose run app` phía trước nếu chạy bằng Docker.

```bash
python query.py                       # hỏi liên tục, Enter dòng trống để thoát
python query.py -v "..."              # in thêm các đoạn tài liệu tìm được và điểm của chúng
python chunk_viewer.py                # giao diện web khi chạy không Docker (http://localhost:8501)
python download_docs.py               # tải lại các PDF trong docs_sources.yaml
python ingest.py                      # đọc PDF, cắt thành chunk (chạy lại khi đổi tài liệu hoặc chunk_size/overlap)
python embed_store.py                 # tạo vector và lưu vào Chroma, khoảng 8 phút trên CPU
python evaluate.py                    # chạy bộ câu hỏi test và chấm điểm
python run_experiments.py             # chạy test với 5 bộ tham số, tự điền bảng kết quả bên dưới (khoảng 1 giờ)
python check_progress.py              # xem tiến độ của evaluate.py / run_experiments.py đang chạy
python inspect_chunk.py northwind_employee_handbook_p1_c0   # xem một bản ghi được lưu trong Chroma
```

## Giao diện web

Chạy bằng `docker compose up -d` (hoặc `python chunk_viewer.py`), mở http://localhost:8501. Thanh menu có 5 mục, mục đang mở được in đậm:

| Trang | Địa chỉ | Dùng để |
|---|---|---|
| **Hỏi đáp** | `/ask` | Gõ câu hỏi, nhận câu trả lời. Bên dưới là bảng nguồn: file, trang, số thứ tự chunk, score, bấm "Xem nội dung" để mở đoạn văn. Mỗi câu hỏi được ghi log vào `runs/`. Trang hiển thị thời gian trả lời ước chừng, tính từ các câu đã hỏi |
| **Tài liệu** | `/docs` | Danh sách file trong `docs/` (số trang, dung lượng, số chunk trong index). Ô **thêm PDF mới**: file được lưu vào `docs/` và thêm thẳng vào index Mặc định, không phải build lại toàn bộ |
| **So sánh cách cắt giữa các index** | `/compare` | Chọn file và trang, chọn cách chia chunk (Mặc định, 300/30, 500/50, 1000/100 hoặc tất cả), xem trang đó bị cắt thành bao nhiêu chunk, cắt ở đâu, overlap nằm đâu |
| **Tìm chunk** | `/` | Chọn index, lọc theo file và trang, tìm theo từ khoá hoặc theo nghĩa. Bấm một chunk để xem metadata, vector, chunk liền trước và liền sau, và những câu hỏi đã lấy chunk đó |
| **Chunk đã được dùng (log)** | `/usage` | Đọc log trong `runs/`: các lần chạy (thời gian dạng `14:31:26 07/12/2026`), mỗi tài liệu và mỗi chunk được lấy ra bao nhiêu lần. Bấm một lần chạy để xem từng câu hỏi, các chunk được lấy và câu trả lời |

Tên index trên web: **Mặc định** là index chính `pdf_chunks` (chunk 500 / overlap 50) dùng để hỏi đáp. **300/30**, **500/50**, **1000/100** (chunk/overlap) là 3 index thử nghiệm do `evaluate.py` tạo trong `eval_db/` để so sánh cách cắt chunk.

**API JSON** cho chương trình khác: `GET /api/ask?q=câu hỏi` hoặc `POST /api/ask` với body `{"question": "..."}`. Trả về câu trả lời, các nguồn (chunk_id, file, trang, số thứ tự chunk, score, nội dung), thời gian và thư mục log. Ví dụ trong PowerShell:

```powershell
Invoke-RestMethod -Uri http://localhost:8501/api/ask -Method Post -ContentType "application/json; charset=utf-8" -Body '{"question": "How many weeks of FMLA leave can an employee take?"}'
```

Sau khi chạy `embed_store.py` hoặc `evaluate.py`, mở `/reload` để trang đọc lại index. Trang web chỉ mở cho chính máy đang chạy (`127.0.0.1`).

## Cách hoạt động

RAG có hai giai đoạn:

- **Indexing** (chuẩn bị, chạy một lần): đọc PDF → cắt thành các đoạn khoảng 500 ký tự, mỗi đoạn có `chunk_id` → biến mỗi đoạn thành một vector (dãy 1024 số thể hiện nghĩa của đoạn) → lưu vào Chroma.
- **Querying** (mỗi lần hỏi): biến câu hỏi thành vector bằng **cùng model** → tìm 4 đoạn có vector gần nhất → đưa 4 đoạn đó cùng prompt và câu hỏi cho LLM → LLM trả lời và ghi nguồn → ghi log vào `runs/`.

```mermaid
flowchart LR
    subgraph IDX["Indexing: ingest.py + embed_store.py"]
        A["14 PDF trong docs/"] -->|"pypdf, chunk 500/50"| C["974 chunk + chunk_id"]
        C -->|"bge-m3"| D[("Chroma server<br/>volume rag-chroma-data")]
    end
    subgraph QRY["Querying: /ask, /api/ask, query.py"]
        Q["Câu hỏi"] -->|"bge-m3"| R["Top-4 chunk"]
        R -->|"prompt v2"| L["qwen2.5:7b"] --> ANS["Trả lời + nguồn"]
        ANS --> LOG["Log runs/ và trang /usage"]
    end
    D -.-> R
```

Ollama (chạy `bge-m3` và `qwen2.5:7b`) chạy trên máy. Trong Docker có Chroma server (cổng 8000, chỉ service này mở index) và trang web (cổng 8501); các script trong Docker đọc và ghi index qua Chroma server.

Giải thích từng bước của luồng RAG: [notes/so-do-luong-rag.md](notes/so-do-luong-rag.md). Mỗi chunk trong Chroma lưu những gì: [notes/ban-ghi-chroma.md](notes/ban-ghi-chroma.md).

## Kết quả đánh giá

Bộ test có 10 câu hỏi (`questions.json`), mỗi câu kèm đáp án và trang tài liệu chứa đáp án:

- **direct** (5 câu): đáp án nằm trọn trong một đoạn. Có 1 câu hỏi bằng tiếng Việt.
- **multi** (3 câu): phải ghép thông tin từ 2 đoạn trở lên.
- **not_in_docs** (2 câu): tài liệu không có thông tin, hệ thống phải trả lời là không biết.

`evaluate.py` tự chấm mỗi câu theo hai tiêu chí:

- **Truy xuất đúng:** trong các đoạn tìm được có đoạn thuộc đúng trang chứa đáp án không. Chỉ tính cho 8 câu có đáp án trong tài liệu.
- **Trả lời đúng:** câu trả lời có chứa các ý chính của đáp án không. Với 2 câu not_in_docs: có nói là không biết không.

Câu sai được xếp vào một trong hai loại lỗi:

- **Lỗi truy xuất:** không tìm được đoạn chứa đáp án, nên model không có thông tin để trả lời. Sửa bằng cách đổi chunk_size, overlap, top_k hoặc model embedding.
- **Lỗi sinh:** đã tìm đúng đoạn nhưng model trả lời sai, thiếu ý hoặc tự bịa. Sửa bằng cách đổi prompt hoặc model LLM.

### Kết quả

> Đo ngày 2026-12-07 trên **14 tài liệu**, prompt v2, `qwen2.5:7b`, temperature 0, bằng `python run_experiments.py`. Log đầy đủ của từng dòng (theo thứ tự trong bảng): `runs/2026-12-07_11-31-51`, `11-43-28`, `11-54-39`, `12-00-57`, `12-04-12`.

| chunk_size / overlap | top_k | Truy xuất đúng (/8) | Trả lời đúng (/10) | Ghi chú |
|---|---|---|---|---|
| 500 / 50 | 4 | 8/8 | 9/10 | Cấu hình mặc định. Lỗi truy xuất: 0, lỗi sinh: 1 (câu sai: 6) |
| 300 / 30 | 4 | 8/8 | 9/10 | Lỗi truy xuất: 0, lỗi sinh: 1 (câu sai: 6) |
| 1000 / 100 | 4 | 8/8 | 10/10 | Lỗi truy xuất: 0, lỗi sinh: 0 |
| 500 / 50 | 2 | 6/8 | 8/10 | Lỗi truy xuất: 2, lỗi sinh: 0 (câu sai: 6, 7) |
| 500 / 50 | 8 | 8/8 | 10/10 | Lỗi truy xuất: 0, lỗi sinh: 0 |

**Nhận xét:**

- **Điểm giống hệt phiên bản 3 tài liệu ở cả 5 cấu hình, nhưng đó là do bộ test, không phải do hệ thống chịu được dữ liệu lớn.** Cả 10 câu test đều hỏi về 3 tài liệu giả lập có tên riêng rất đặc trưng (Northwind, AquaPure), nên đoạn của 11 tài liệu mới ít khi chen vào: với top_k 4, chỉ 1–5 trên 40 đoạn lấy về thuộc tài liệu mới. Với top_k 8, con số này tăng lên 20/80 (25%); ví dụ câu 7 kéo cả đoạn của tài liệu FMLA và OSHA tiếng Việt vào context. Bộ test hiện tại **chưa đo được** 11 tài liệu mới.
- **Câu 6: chấm truy xuất theo trang đã che một lỗi truy xuất, và `chunk_id` giúp nhìn ra.** Đáp án nằm ở 2 đoạn: `northwind_employee_handbook_p1_c1` ("2 times the normal rate on public holidays") và `..._p2_c2` ("Training courses 15,000 THB per year"). Ở 500/50 top_k 4, 4 đoạn lấy về là `p1_c0`, `p3_c0`, `p2_c0`, `p1_c1`: có trang 2 nên `evaluate.py` chấm "truy xuất đúng, lỗi sinh", nhưng thực ra **thiếu đoạn `p2_c2` chứa một nửa đáp án**. Khi chunk 1000 (cả mục nằm trong một đoạn) hoặc top_k 8 (lấy được `p2_c2`), câu 6 đúng. Điều này xác nhận nguyên nhân đã nghi ngờ ở phiên bản đầu. Ngoài ra model vẫn trả lời "I don't know" cho cả câu thay vì trả lời phần đã biết (2 times), dù prompt v2 yêu cầu trả lời một phần: model 7B chưa làm theo quy tắc này.
- **top_k 2** gây lỗi truy xuất ở câu 6 và 7 như trước: 2 đoạn lấy về không có `p2_c2`.
- **Prompt v2 hết lỗi chèn tiếng Trung (0/50 câu trả lời), nhưng sinh ra lỗi mới: trả lời sai ngôn ngữ.** Câu hỏi tiếng Anh bị trả lời bằng tiếng Việt ở 4/9 câu tiếng Anh với 500/50 top_k 4 và 1000/100, 3 câu với top_k 8, 2 câu với top_k 2, 1 câu với 300/30; có câu trộn cả hai ("Northwind contribuất 3% của lương..."). `evaluate.py` chỉ tìm từ khoá nên vẫn chấm đúng, vì vậy điểm 9–10/10 đang **lạc quan**. Nguyên nhân nghi ngờ: câu mẫu tiếng Việt trong quy tắc 4 của `prompt_v2.txt`.
- **Tốc độ:** trung bình 19 giây/câu với top_k 2, 29 giây với top_k 4, 43 giây với top_k 8; chunk 1000 mất 38 giây. Context càng dài, model càng chậm.
- **Kết luận:** với bộ test hiện tại, 1000/100 + top_k 4 và 500/50 + top_k 8 cùng đạt 10/10. 1000/100 nhanh hơn (38 so với 43 giây) và ít đoạn của tài liệu khác chen vào hơn (5/40 so với 20/80). Bước tiếp theo: (1) thêm câu hỏi test cho 11 tài liệu mới, (2) chấm truy xuất theo `chunk_id` thay vì theo trang, (3) thêm kiểm tra ngôn ngữ vào phần chấm tự động và sửa lỗi ngôn ngữ (prompt v3, hoặc thêm lời nhắc ngôn ngữ ngay cạnh câu hỏi).

Chi tiết từng câu (câu trả lời, đoạn tìm được, điểm) nằm trong các file `results_*.csv`.

### Phân tích lỗi từ log: prompt v1 và v2

Log trong `runs/` giúp phát hiện một lỗi sinh mà bộ test chưa có câu nào bắt được. Cùng câu hỏi tiếng Việt *"Người lao động có quyền gì khi OSHA kiểm tra nơi làm việc?"*:

| Lần chạy | Prompt | Truy xuất | Câu trả lời |
|---|---|---|---|
| `runs/2026-12-07_10-39-36` | v1 | Đúng: đoạn [1] là mục "Rights of Workers during an Inspection" (score 0.75) | Trả lời đúng 3 ý, sau đó tự thêm *"I don't know based on the provided documents."* và một câu bằng **tiếng Trung** |
| `runs/2026-12-07_10-43-35` | v2 | Giống lần trên | Trả lời đúng 3 ý, hoàn toàn bằng tiếng Việt, không có câu thừa |

Nguyên nhân: model `qwen2.5:7b` phải xử lý 3 ngôn ngữ cùng lúc (prompt tiếng Anh, câu hỏi tiếng Việt, đoạn tài liệu tiếng Anh và tiếng Việt). Nó coi việc dịch là "ngoài tài liệu" và áp dụng máy móc luật "nói không biết" của prompt v1. Prompt v2 nói rõ dịch là được phép, chỉ trả lời bằng ngôn ngữ của câu hỏi, và chỉ nói "không biết" khi không đoạn nào liên quan. Đây mới là kết quả trên một câu hỏi; cần chạy `python evaluate.py --prompt-version v1` và `--prompt-version v2` trên cả bộ test để so sánh đầy đủ.

## Cấu trúc thư mục

| File | Vai trò |
|---|---|
| `config.yaml` | **Mọi tham số**: chunk_size, overlap, top_k, model embedding, model LLM, temperature, phiên bản prompt, đường dẫn, Chroma server, OCR |
| `config.py` | Đọc và kiểm tra `config.yaml`, mở kết nối tới Chroma (`chroma_client()`) |
| `prompts/` | System prompt (chỉ dẫn gửi cho LLM) theo phiên bản: `prompt_v1.txt`, `prompt_v2.txt` (đang dùng) |
| `llm.py` | Gọi Ollama API (embedding và chat), chỉ dùng thư viện chuẩn của Python |
| `ingest.py` | Đọc PDF và ảnh trong `docs/`, cắt chunk theo từng trang, gán `chunk_id` → `chunks.jsonl` |
| `ocr.py` | Đọc chữ từ ảnh và trang PDF scan bằng vision model (Ollama) hoặc Tesseract, có cache |
| `embed_store.py` | Tạo embedding cho từng chunk và lưu vào Chroma |
| `query.py` | Hỏi đáp: tìm top-k → ghép prompt → gọi LLM → in câu trả lời và nguồn |
| `run_log.py` | Ghi log mỗi lần chạy ra `runs/<thời gian>/` |
| `chunk_viewer.py` | Giao diện web: hỏi đáp, API, tài liệu, so sánh index, tìm chunk, chunk đã được dùng |
| `evaluate.py` | Chạy bộ câu hỏi test, tự chấm truy xuất và câu trả lời, xuất file CSV |
| `run_experiments.py` | Chạy `evaluate.py` với 5 bộ tham số và tự điền bảng kết quả trong README |
| `check_progress.py` | Xem tiến độ của `evaluate.py` / `run_experiments.py` đang chạy |
| `inspect_chunk.py` | Mở một bản ghi trong Chroma (`collection.get`) và in mọi trường |
| `download_docs.py` | Tải các PDF công khai trong `docs_sources.yaml` về `docs/` |
| `docs_sources.yaml` | Danh sách tài liệu: link, ngôn ngữ, chủ đề, giấy phép |
| `questions.json` | 10 câu hỏi test kèm đáp án và nguồn mong đợi |
| `Dockerfile`, `docker-compose.yml`, `.dockerignore` | Chạy project bằng Docker: Chroma server, trang web, mọi script |
| `docs/` | 14 PDF dùng làm dữ liệu |
| `chroma_db/` | Index chính (974 chunk), để chạy ngay không cần embed và để `seed` vào Docker |
| `notes/` | Sơ đồ luồng RAG và ghi chú về bản ghi Chroma |
| `results_*.csv` | Kết quả `evaluate.py` với từng bộ tham số |
| `runs/` | Log mỗi lần chạy `query.py`, `evaluate.py` và mỗi câu hỏi trên web |

Các thư mục `eval_db/` (index thử nghiệm), `ocr_cache/` và file `chunks.jsonl` được tạo ra khi chạy, không có trên GitHub.

## Hướng dẫn chi tiết

### Cấu hình: `config.yaml`

Mọi tham số ảnh hưởng tới kết quả nằm trong `config.yaml`, không nằm trong code:

| Tham số | Mặc định | Ý nghĩa | Đổi xong cần chạy lại |
|---|---|---|---|
| `chunk_size` / `overlap` | 500 / 50 | Độ dài mỗi đoạn (ký tự) và phần lặp lại giữa hai đoạn liền nhau | `ingest.py` + `embed_store.py` |
| `top_k` | 4 | Số đoạn lấy ra cho mỗi câu hỏi | không cần |
| `embedding_model` | `bge-m3` | Model biến chữ thành vector | `embed_store.py` (`query.py` dừng lại nếu index dùng model khác) |
| `llm_model` | `qwen2.5:7b` | Model viết câu trả lời | không cần |
| `temperature` | 0 | Độ ngẫu nhiên khi sinh chữ. 0 = chạy lại cho cùng kết quả | không cần |
| `prompt_version` | `v2` | Dùng file `prompts/prompt_v2.txt` | không cần |

Hiện có 2 phiên bản prompt. `prompt_v1.txt` là bản đầu tiên. `prompt_v2.txt` là bản đang dùng, sửa lỗi model chèn tiếng Trung và thêm câu "không biết" thừa (xem [Phân tích lỗi từ log](#phân-tích-lỗi-từ-log-prompt-v1-và-v2)). Muốn thử prompt mới thì tạo file `prompts/prompt_v3.txt`, giữ nguyên các bản cũ để so sánh, rồi chạy `python evaluate.py --prompt-version v3`.

`evaluate.py` nhận `--chunk-size`, `--overlap`, `--top-k`, `--prompt-version` để ghi đè tạm thời. Muốn dùng hẳn một file cấu hình khác: `RAG_CONFIG=exp.yaml python evaluate.py` (PowerShell: `$env:RAG_CONFIG="exp.yaml"`).

### Log mỗi lần chạy: `runs/<thời gian>/`

Mỗi lần chạy `query.py` (cả phiên hỏi liên tục), mỗi lần chạy `evaluate.py` và **mỗi câu hỏi trên trang web** tạo một thư mục, ví dụ `runs/2026-12-07_14-31-26/` (năm-tháng-ngày_giờ-phút-giây, giờ Việt Nam, để thư mục tự xếp theo thời gian). Trường `kind` trong `config.yaml` của log cho biết nguồn: `query`, `evaluate` hoặc `web`. Trang `/usage` hiển thị thời gian dạng `14:31:26 07/12/2026`.

| File | Nội dung |
|---|---|
| `config.yaml` | Cấu hình thực tế đã dùng (kể cả tham số ghi đè từ dòng lệnh), lệnh đã chạy, thông tin index |
| `prompt.txt` | System prompt đã gửi cho LLM |
| `log.jsonl` | Mỗi câu hỏi một dòng JSON: câu hỏi, các đoạn tìm được (`chunk_id`, file, trang, `distance`, `score = 1 − distance`, nội dung), câu trả lời, thời gian. `evaluate.py` ghi thêm đáp án mong đợi và kết quả chấm |
| `summary.json`, `results_*.csv` | Chỉ có ở `evaluate.py`: tổng kết và bảng kết quả |

### chunk_id

Mỗi đoạn có một id cố định dạng `<tên file>_p<trang>_c<số thứ tự trong trang>`, ví dụ `northwind_employee_handbook_p2_c3` là đoạn thứ 4 (đếm từ 0) của trang 2 trong file `northwind_employee_handbook.pdf`. Chạy lại `ingest.py` với cùng file và cùng `chunk_size` / `overlap` thì luôn ra cùng id, nên so sánh được log giữa các lần chạy. Nếu hai file trùng tên khi bỏ đuôi (`a.pdf` và `a.png`), `ingest.py` dừng lại và báo đổi tên.

Mỗi bản ghi trong Chroma lưu những gì và từng trường dùng để làm gì: [notes/ban-ghi-chroma.md](notes/ban-ghi-chroma.md)

### Chạy bằng Docker

Mọi script chạy được trong Docker, không cần cài Python hay venv. Cần [Docker Desktop](https://www.docker.com/products/docker-desktop/) và Ollama đang chạy trên máy (container gọi tới Ollama qua `host.docker.internal:11434`).

**Lần đầu** (build image mất vài phút, rồi chép index `chroma_db/` có sẵn trong repo vào Docker volume):

```bash
docker compose build
docker compose run --rm seed
docker compose up -d
```

**Những lần sau:** `docker compose up -d`

Các trang web: xem [Giao diện web](#giao-diện-web).

**Chạy script:** `docker compose run app python <file>.py ...`

```bash
docker compose run app python download_docs.py
docker compose run app python ingest.py
docker compose run app python embed_store.py
docker compose run app python query.py "How many weeks of FMLA leave can an employee take?"
docker compose run app python query.py                  # hỏi liên tục
docker compose run app python inspect_chunk.py northwind_employee_handbook_p1_c0
docker compose run app python evaluate.py --prompt-version v2
docker compose run app python run_experiments.py
```

Container `app` dùng thẳng thư mục project (`.:/app`), nên sửa code không cần build lại, và các kết quả (`runs/`, `results_*.csv`, README) nằm ngay trên máy. Riêng index nằm trong Docker volume (xem bên dưới). Chỉ cần `--build` lại khi đổi `requirements.txt`.

**Index nằm trong Docker, không nằm trên máy.** Chroma server lưu index trong Docker volume `rag-chroma-data` (xem trong Docker Desktop → Volumes), và mọi script trong Docker đọc/ghi index qua server (`CHROMA_HOST=chroma`). Thư mục `chroma_db/` trên máy chỉ còn là bản để đưa lên GitHub, Docker không đọc hay ghi vào nó:

| Lệnh | Tác dụng |
|---|---|
| `docker compose run --rm seed` | Chép `chroma_db/` (bản trong repo) vào volume. Làm một lần lúc đầu, hoặc khi muốn quay về bản trong repo |
| `docker compose run --rm export` | Chép index trong volume ra `chroma_db/`, ví dụ sau khi chạy `embed_store.py` trong Docker và muốn commit lên GitHub |

Trước `seed` và `export`, chạy `docker compose down` để Chroma server không ghi dở. **Không dùng `docker compose down -v`**: `-v` xoá luôn volume, mất index trong Docker (tạo lại bằng `seed` hoặc `embed_store.py`).

Chạy trên Windows (không Docker) thì `chroma_host` trong `config.yaml` để trống và các script mở thẳng thư mục `chroma_db/` như cũ. `evaluate.py` luôn dùng `eval_db/` riêng.

**Xem log:**

- **Docker Desktop → Containers → `rag-learning-ocr`**: bấm vào từng container (`chroma-1`, `viewer-1`, `app-run-...`) → tab **Logs**. Mỗi lần `docker compose run` tạo một container `app-run-...` riêng và giữ lại sau khi chạy xong, nên xem lại được log của từng lần chạy. Dọn bằng `docker container prune`.
- Dòng lệnh: `docker compose logs -f chroma viewer`.
- Docker giữ tối đa 3 file × 10 MB log cho mỗi container. Log chi tiết của từng câu hỏi (config, đoạn truy xuất, câu trả lời) vẫn nằm trong `runs/` như khi chạy không Docker.

**Tắt:** `docker compose down`

### Đọc dữ liệu từ ảnh (OCR)

OCR đang **tắt** (`ocr: enabled: false` trong `config.yaml`), vì 14 tài liệu hiện tại đều là PDF có chữ, chỉ có 2 trang toàn ảnh trang trí. Muốn dùng OCR: đổi thành `enabled: true`, tải model OCR, bỏ ảnh (`.jpg`, `.png`, ...) hoặc PDF scan vào `docs/` rồi chạy lại `ingest.py` và `embed_store.py`. Trang PDF có ít hơn 20 ký tự text được coi là trang scan và tự động chạy OCR. Đoạn đọc bằng OCR được đánh dấu `[OCR]` trong phần nguồn.

```bash
ollama pull qwen2.5vl:7b                            # model OCR, chỉ cần khi có PDF scan hoặc ảnh
python ocr.py anh_ghi_chep.jpg                      # thử OCR riêng một file, in ra chữ đọc được
python ocr.py tai_lieu_scan.pdf --engine tesseract
```

Hai engine, chọn bằng `ocr.engine` trong `config.yaml`:

| Engine | Ưu điểm | Nhược điểm |
|---|---|---|
| `ollama` (mặc định, `qwen2.5vl:7b`) | Đọc tốt chữ viết tay và tiếng Việt có dấu, không cần cài thêm chương trình | Chậm hơn, không có độ tin cậy, đôi khi tự "sửa" chữ |
| `tesseract` | Nhanh, có độ tin cậy (%), rất chính xác với chữ in | Gần như không đọc được chữ viết tay; cần cài [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) (chọn Vietnamese) và `pip install pytesseract` |

Với Tesseract, `ocr.py` làm đủ các bước tiền xử lý OCR cổ điển: xoay theo EXIF, chuyển ảnh xám, phóng to ảnh nhỏ, lọc trung vị khử nhiễu, tăng tương phản, nhị phân hóa Otsu và tự phát hiện trang bị xoay 90°/180°/270°. Kết quả OCR được lưu trong `ocr_cache/`, nên chạy lại không phải OCR lại.

## Bộ tài liệu

14 tài liệu công khai, **không dùng dữ liệu khách hàng**. Danh sách đầy đủ (link, giấy phép) ở `docs_sources.yaml`.

| Chủ đề | Tài liệu | Ngôn ngữ |
|---|---|---|
| Nhân sự | Northwind Employee Handbook (tự tạo), DOL: Employee's Guide to FMLA | en |
| An toàn lao động | OSHA 3021 Workers' Rights | en |
| An toàn lao động | OSHA 3520 *Những điều cần biết về OSHA*, OSHA 3453-B *Tóm lược về OSHA* | **vi** |
| Bảo mật dữ liệu | FTC: Protecting Personal Information, FTC: Data Breach Response | en |
| An ninh mạng | NIST CSF 2.0, NIST SP 1299 (CSF 2.0 Overview) | en |
| Mạng máy tính | Networking Basics: Subnetting (tự tạo) | en |
| Hướng dẫn sản phẩm | AquaPure X200 User Manual (tự tạo), Raspberry Pi 5 Product Brief | en |
| AI | Lewis et al. 2020 (bài báo RAG), Vaswani et al. 2017 (Transformer) | en |

Ba tài liệu "tự tạo" (Northwind, AquaPure, Networking Basics) là tài liệu mẫu về một công ty và sản phẩm giả lập, viết riêng cho project để kiểm tra RAG. Cả 14 file đều có trong repo. Tài liệu tự tạo và tài liệu của chính phủ Mỹ là public domain. Raspberry Pi Product Brief (© Raspberry Pi Ltd) và hai bài báo arXiv thuộc bản quyền của tác giả / công ty, được đưa vào chỉ cho mục đích học tập; link gốc nằm trong `docs_sources.yaml`.

## Giới hạn và hướng phát triển

**Giới hạn hiện tại:**

- **Chia chunk theo ký tự:** có thể cắt ngang giữa câu hoặc giữa bảng. Overlap 50 ký tự chỉ giảm được một phần vấn đề.
- **Chia theo từng trang:** đoạn văn kéo dài qua hai trang bị tách thành hai chunk riêng.
- **Bảng bị làm phẳng:** pypdf đọc bảng thành một dòng chữ liền, nên mất cấu trúc hàng và cột.
- **OCR có thể sai:** chữ viết tay xấu, ảnh mờ hoặc nghiêng làm sai chữ, nên truy xuất kém hơn. Vision model không xoay ảnh tự động, nên chụp thẳng.
- **OCR mất bố cục:** bảng và nhiều cột trong ảnh bị đọc thành dòng chữ liền.
- **Không có ngưỡng distance:** luôn lấy đủ top-k, kể cả khi các đoạn không liên quan. Việc từ chối trả lời hoàn toàn dựa vào prompt.
- **top-k cố định:** câu hỏi cần nhiều đoạn có thể bị thiếu thông tin.
- **Chỉ tìm theo nghĩa (vector):** tìm từ khóa chính xác (mã sản phẩm, số hiệu) có thể kém. Hybrid search (BM25 + vector) sẽ tốt hơn.
- **Không có re-ranking và không nhớ hội thoại:** mỗi câu hỏi được xử lý độc lập.
- **LLM vẫn có thể bịa:** prompt giảm nguy cơ này nhưng không loại bỏ hoàn toàn. Cần kiểm tra trích dẫn.
- **Tạo lại toàn bộ index** mỗi lần chạy `embed_store.py`. Riêng thêm PDF qua trang Tài liệu thì chỉ embed file mới, nhưng chưa có xoá hay sửa một file đã có trong index.
- **Lỗi ngôn ngữ của prompt v2:** câu hỏi tiếng Anh đôi khi được trả lời bằng tiếng Việt (xem phần Kết quả).
- **Bộ test chỉ hỏi về 3 tài liệu mẫu**, chưa đo 11 tài liệu công khai mới.
- **Giao diện web không có đăng nhập**, chỉ dùng trên máy cá nhân.

**Hướng phát triển:** thêm câu hỏi test cho 11 tài liệu mới, chấm truy xuất theo `chunk_id` thay vì theo trang, prompt v3 sửa lỗi ngôn ngữ, chia chunk theo câu hoặc đoạn văn (chunk 1000/100 đang cho kết quả tốt nhất), thêm ngưỡng distance, hybrid search, re-ranking, xoá/cập nhật tài liệu trên giao diện web, triển khai lên server có đăng nhập, và so sánh với bản dùng LlamaIndex hoặc LangChain.
