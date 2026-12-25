# Simple RAG: hỏi đáp tài liệu PDF và Word bằng LLM chạy trên máy

Bạn đặt câu hỏi bằng tiếng Việt hoặc tiếng Anh về một bộ tài liệu PDF và Word (`.docx`). Hệ thống tìm các đoạn liên quan trong tài liệu, rồi cho một LLM trả lời **chỉ dựa trên các đoạn đó**, kèm tên file và số trang làm nguồn. Nếu tài liệu không có thông tin, hệ thống trả lời là không biết thay vì tự bịa.

- Tự viết bằng Python, **không dùng LangChain hay LlamaIndex**, để thấy rõ từng bước của RAG (Retrieval-Augmented Generation).
- Chạy hoàn toàn **trên máy cá nhân**: model chạy bằng [Ollama](https://ollama.com), vector lưu trong [Chroma](https://www.trychroma.com). Không gửi dữ liệu ra ngoài.
- Chạy được bằng **Docker** với **giao diện web**: hỏi đáp, API JSON, thêm tài liệu mới, xem và so sánh cách cắt chunk, thống kê chunk đã được dùng.
- Mọi tham số nằm trong `config.yaml`, mỗi lần chạy đều ghi log vào `runs/`, mỗi chunk có `chunk_id` cố định.
- Có bộ câu hỏi kiểm thử (golden set, 21 câu) và một lệnh `python run_eval.py` đo cả phần tìm kiếm (hit@k, MRR...) lẫn phần trả lời (chấm từ khoá, kiểm tra ngôn ngữ, LLM-as-a-judge), xuất `results/report.md` và `results/results.csv`.
- Đọc được PDF scan và ảnh chụp (OCR), mặc định đang tắt vì bộ tài liệu hiện tại không có trang scan.

Đây là project học tập. Mọi tài liệu dùng trong project đều là tài liệu công khai, không có dữ liệu khách hàng.

## Mục lục

1. [Ví dụ](#ví-dụ)
2. [Chạy thử nhanh](#chạy-thử-nhanh): bằng Docker (khuyên dùng) hoặc bằng Python
3. [Giao diện chat](#giao-diện-chat-streamlit), [API](#api-fastapi) và [trang xem chunk](#giao-diện-web)
4. [Cách hoạt động](#cách-hoạt-động)
5. [Kết quả đánh giá](#kết-quả-đánh-giá): baseline trên golden set 21 câu, so sánh tham số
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

**Cần có:** [Ollama](https://ollama.com), RAM tối thiểu 8 GB (nên có 16 GB), khoảng 6 GB ổ cứng cho model, Python 3.11 trở lên (cách 1) hoặc [Docker Desktop](https://www.docker.com/products/docker-desktop/) (cách 2).

Tải model (làm một lần, Ollama phải đang chạy):

```bash
ollama pull bge-m3          # model embedding: biến chữ thành vector, hỗ trợ tiếng Việt
ollama pull qwen2.5:7b      # model trả lời. Máy yếu: dùng qwen2.5:3b và sửa llm_model trong config.yaml
```

Repo có sẵn 14 PDF và 3 file Word trong `docs/`. Index **không** nằm trong repo, nên lần đầu phải tạo bằng `ingest.py` rồi `embed_store.py` (1076 chunk, khoảng 10 phút trên CPU).

### Cách 1: Python trên máy, có giao diện chat (khuyên dùng)

```bash
git clone https://github.com/binhvugia/rag-learning.git
cd rag-learning
python -m venv venv
venv\Scripts\activate       # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
python ingest.py            # lần đầu: đọc tài liệu, chia thành chunk
python embed_store.py       # lần đầu: tạo index chroma_db/
python serve.py             # bật API và giao diện chat
```

Mở **http://localhost:8502** và hỏi thử: *How many weeks of FMLA leave can an employee take?* Dừng bằng Ctrl+C. Những lần sau chỉ cần `activate` rồi `python serve.py`.

Hỏi bằng dòng lệnh, không cần giao diện (tắt `serve.py` trước, vì mỗi lúc chỉ một chương trình được mở `chroma_db/`):

```bash
python query.py "How many days of annual leave does a full-time employee get from the third year?"
```

Trên Windows PowerShell, nếu lệnh `activate` báo lỗi "running scripts is disabled", chạy lệnh này trước:
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`

### Cách 2: Docker, có trang xem chunk

```bash
git clone https://github.com/binhvugia/rag-learning.git
cd rag-learning
docker compose build              # lần đầu mất vài phút
docker compose up -d              # bật Chroma server và trang web
docker compose run --rm app python ingest.py        # lần đầu: chia tài liệu thành chunk
docker compose run --rm app python embed_store.py   # lần đầu: tạo index trong Docker volume
```

Mở **http://localhost:8501/ask** để hỏi. Các trang khác xem ở [Giao diện web](#giao-diện-web). Tắt: `docker compose down`. Những lần sau chỉ cần `docker compose up -d`. API và giao diện chat chưa có trong Docker.

Hai cách dùng hai index riêng: cách 1 dùng thư mục `chroma_db/`, cách 2 dùng Docker volume. Tài liệu thêm qua trang web của cách 2 chỉ có trong Docker, cho tới khi chạy `docker compose run --rm export` để chép ra `chroma_db/`.

### Địa chỉ và cổng (`.env`)

Mặc định không cần làm gì. Khi Ollama ở máy khác hoặc cổng đã bị chiếm, chép `.env.example` thành `.env` rồi sửa:

| Biến | Mặc định | Dùng cho |
|---|---|---|
| `OLLAMA_URL` | `http://127.0.0.1:11434` | mọi script gọi model |
| `CHROMA_HOST`, `CHROMA_PORT` | trống, `8000` | trống = mở thư mục `chroma_db/`; có giá trị = dùng Chroma server |
| `API_HOST`, `API_PORT` | `127.0.0.1`, `8001` | `api.py` |
| `API_URL` | `http://127.0.0.1:8001` | `app.py`, `measure_latency.py`: tìm API ở đâu. Đổi `API_PORT` thì đổi cả biến này |
| `UI_PORT` | `8502` | giao diện chat khi chạy bằng `serve.py` |

Dùng `127.0.0.1`, không dùng `localhost`: trên Windows, `localhost` có thể làm mỗi lần gọi chậm thêm khoảng 2 giây.

Biến đặt sẵn trong hệ thống được ưu tiên hơn `.env`. Những gì ảnh hưởng tới **kết quả** (chunk, model, prompt) nằm trong `config.yaml` và được đưa lên git; những gì thuộc về **từng máy** nằm trong `.env` và không được đưa lên git.

### Các lệnh khác

Thêm `docker compose run app` phía trước nếu chạy bằng Docker.

```bash
python query.py                       # hỏi liên tục, Enter dòng trống để thoát
python query.py -v "..."              # in thêm các đoạn tài liệu tìm được và điểm của chúng
python chunk_viewer.py                # giao diện web khi chạy không Docker (http://localhost:8501)
python download_docs.py               # tải lại các PDF trong docs_sources.yaml
python ingest.py                      # đọc PDF, cắt thành chunk (chạy lại khi đổi tài liệu hoặc chunk_size/overlap)
python embed_store.py                 # tạo vector và lưu vào Chroma, khoảng 8 phút trên CPU
python run_eval.py                    # đánh giá đầy đủ một lệnh: trả lời + truy xuất + LLM judge -> results/report.md, results/results.csv
python run_eval.py --repeat 3         # chạy cùng cấu hình 3 lần để xem điểm có ổn định không
python evaluate.py                    # chỉ hỏi bộ câu test và chấm bằng từ khoá + ngôn ngữ (--ids 6 19 để chạy vài câu)
python eval_retrieval.py              # chỉ đo phần tìm kiếm: hit@1, hit@k, recall@k, MRR, precision@k, câu trượt
python eval_generation.py             # LLM chấm câu trả lời (correct, faithful), so với điểm chấm tay
python run_experiments.py             # tuần 3: 9 thí nghiệm chunking trong experiments.yaml -> results/experiments.csv / .md
python compare_retrieval.py --best    # tuần 3: top_k 2/4/6/8 và vector / BM25 / hybrid / rerank -> results/retrieval_methods_*.md
python run_experiments.py --file experiments_answer.yaml --only prompt_v5   # tuần 3: thí nghiệm phần trả lời (prompt, kiểm tra ngôn ngữ, tách câu hỏi, rerank) -> results/experiments_answer.md
python query.py -v "..."              # truy xuất theo config.yaml: retrieval vector|bm25|hybrid, rerank, decompose, language_guard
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

API đầy đủ hơn (schema rõ ràng, lọc theo tài liệu, streaming): xem [API (FastAPI)](#api-fastapi).

Sau khi chạy `embed_store.py` hoặc `evaluate.py`, mở `/reload` để trang đọc lại index. Trang web chỉ mở cho chính máy đang chạy (`127.0.0.1`).

## Giao diện chat (Streamlit)

```bash
python serve.py                   # bật cả API lẫn giao diện -> http://localhost:8502
```

Hoặc chạy riêng ở hai cửa sổ: `python api.py` và `streamlit run app.py`.

- Câu trả lời hiện dần. Dưới mỗi câu là nguồn (file + trang, hoặc file + mục với Word); bấm vào để đọc đoạn gốc. Câu mà tài liệu không có thì không hiện nguồn.
- **Hỏi nối tiếp được**, ví dụ "còn nhân viên thử việc thì sao?". LLM viết lại thành câu đủ nghĩa (`prompts/rewrite_v2.txt`) trước khi tìm, và giao diện hiện câu đã viết lại để bạn kiểm tra. Câu đầu tiên không bị viết lại.
- Thanh bên: trạng thái hệ thống, chọn tài liệu để tìm, số đoạn đưa cho mô hình, xoá hội thoại.
- Nút **Đúng / Sai** ghi vào `feedback.jsonl` (chỉ để trên máy): câu hỏi, câu viết lại, chunk đã dùng, câu trả lời, đánh giá.

`app.py` chỉ gọi API qua HTTP, không import code RAG. Đổi địa chỉ API bằng biến môi trường `API_URL`.

### Thời gian từng bước

<!-- latency:start -->
| Bước | p50 (giây) | Chậm nhất (giây) |
|---|---|---|
| Embedding câu hỏi (bge-m3) | 2.09 | 2.12 |
| Tìm kiếm trong Chroma | 0.00 | 0.01 |
| Rerank | tắt | tắt |
| LLM viết câu trả lời | 16.73 | 18.97 |
| **Tới chữ đầu tiên** (tính từ lúc gửi) | 12.20 | 17.67 |
| **Tổng** | 18.83 | 21.10 |

Đo ngày 25/12/2026 trên 5 câu, qwen2.5:7b, top_k 4, prompt v5; không tính câu đầu tiên. LLM chiếm 88% tổng thời gian.
<!-- latency:end -->

## API (FastAPI)

`api.py` dùng cùng pipeline và `config.yaml` với `query.py`. Tắt `chunk_viewer.py` trước khi chạy không Docker, vì mỗi lúc chỉ một chương trình được mở thư mục `chroma_db/`.

```bash
python api.py                     # cổng 8001 (8000 là của Chroma server, 8501 của trang web, 8502 của giao diện chat)
```

Mở http://localhost:8001/docs để xem schema và gọi thử ngay trên trình duyệt.

| Endpoint | Việc |
|---|---|
| `GET /health` | Chroma và Ollama có sẵn sàng không, thiếu model nào. Luôn trả 200; đọc `status` |
| `GET /documents` | Các file trong index và số chunk |
| `POST /ask` | `{"question", "top_k", "sources", "history"}` → `{"answer", "sources", "answered", "rewritten_question", "language", "seconds", "steps"}` |
| `POST /ask/stream` | Cùng request, câu trả lời gửi từng phần (Server-Sent Events) |
| `POST /feedback` | Lưu đánh giá đúng / sai của một câu trả lời |

- `question`: 1–1000 ký tự. `top_k`: 1–20, mặc định theo `config.yaml`. `sources`: danh sách tên file, bỏ trống = tìm trong mọi file.
- `history`: các lượt trước, `[{"question", "answer"}]`, cũ trước mới sau. Có `history` thì câu hỏi được viết lại trước khi tìm; `rewritten_question` là câu đã tìm (`null` nếu giữ nguyên).
- Mỗi nguồn trả về có `file`, `page` (PDF) hoặc `section` (Word), `chunk_id`, `score`, `text`.
- `answered: false` nghĩa là câu trả lời là "không biết": các nguồn chỉ là đoạn gần nhất, không phải bằng chứng.
- **Lọc theo tài liệu** được áp dụng *trước* khi cắt top-k, ở cả vector lẫn BM25. Lọc sau thì có thể không còn chunk nào.

| Mã lỗi | Khi nào |
|---|---|
| 422 | Câu hỏi rỗng hoặc dài hơn 1000 ký tự, `top_k` ngoài khoảng, tên trường sai |
| 404 | `sources` có file không nằm trong index |
| 503 | Chưa có index, Ollama không chạy, thiếu model, hoặc chờ quá `api_timeout` giây (`config.yaml`, mặc định 120) |

Thông báo lỗi ngắn, không kèm traceback; chi tiết nằm trong log của uvicorn. Mỗi câu hỏi được ghi vào `runs/<giờ bật API>/log.jsonl` (loại `api`): thời gian, câu hỏi, bộ lọc, chunk đã lấy, số giây từng bước.

### Streaming và `language_guard`

`/ask/stream` gửi 5 loại sự kiện: `question` (`{"rewritten_question"}`, chỉ khi câu hỏi được viết lại), `token` (`{"text"}`, nhiều lần), `replace` (`{"answer"}`), `done` (mọi trường của `/ask` trừ `answer`) và `error` (`{"detail"}`).

`language_guard` cần cả câu trả lời mới kiểm tra được, trong khi người dùng đã thấy chữ. Cách xử lý:

1. Chữ được gửi đi ngay khi model viết ra.
2. Nếu gặp chữ Trung / Nhật / Hàn thì ngừng gửi tiếp, nhưng vẫn đọc hết câu trả lời.
3. Cuối cùng kiểm tra ngôn ngữ như `/ask`. Nếu sai thì hỏi lại model và gửi `replace`: client phải **thay** toàn bộ chữ đã hiện bằng `answer` này.

Đánh đổi: người dùng có thể thấy câu trả lời sai ngôn ngữ trong vài giây trước khi nó được thay. Bù lại, đa số câu trả lời đúng ngôn ngữ thì hiện ra ngay.

Server chờ có chữ đầu tiên rồi mới bắt đầu stream, nên Ollama tắt vẫn trả 503. Nếu Ollama hỏng giữa chừng thì mã 200 đã gửi đi rồi, nên lỗi được báo bằng sự kiện `error`.

## Cách hoạt động

RAG có hai giai đoạn:

- **Indexing** (chuẩn bị, chạy một lần): đọc PDF → cắt thành các đoạn khoảng 500 ký tự, mỗi đoạn có `chunk_id` → biến mỗi đoạn thành một vector (dãy 1024 số thể hiện nghĩa của đoạn) → lưu vào Chroma.
- **Querying** (mỗi lần hỏi): biến câu hỏi thành vector bằng **cùng model** → tìm 4 đoạn có vector gần nhất → đưa 4 đoạn đó cùng prompt và câu hỏi cho LLM → LLM trả lời và ghi nguồn → ghi log vào `runs/`.

```mermaid
flowchart LR
    subgraph IDX["Indexing: ingest.py + embed_store.py"]
        A["14 PDF + 3 DOCX trong docs/"] -->|"pypdf / python-docx, chunk 500/50"| C["1076 chunk + chunk_id"]
        C -->|"bge-m3"| D[("Chroma server<br/>volume rag-chroma-data")]
    end
    subgraph QRY["Querying: /ask, /api/ask, query.py"]
        Q["Câu hỏi"] -->|"bge-m3"| R["Top-4 chunk"]
        R -->|"prompt v5"| L["qwen2.5:7b"] --> ANS["Trả lời + nguồn"]
        ANS --> LOG["Log runs/ và trang /usage"]
    end
    D -.-> R
```

Ollama (chạy `bge-m3` và `qwen2.5:7b`) chạy trên máy. Trong Docker có Chroma server (cổng 8000, chỉ service này mở index) và trang web (cổng 8501); các script trong Docker đọc và ghi index qua Chroma server.

Giải thích từng bước của luồng RAG: [notes/so-do-luong-rag.md](notes/so-do-luong-rag.md). Mỗi chunk trong Chroma lưu những gì: [notes/ban-ghi-chroma.md](notes/ban-ghi-chroma.md).

## Kết quả đánh giá

### Tuần 3: chọn cấu hình bằng thí nghiệm

Thí nghiệm "mỗi lần đổi một thứ" trên bộ dev (`eval/dev.jsonl`), rồi chạy bộ test (`eval/test.jsonl`, chưa dùng để chỉnh) cho baseline và cấu hình được chọn. Cách chạy:

```bash
python run_experiments.py                                   # chunking: experiments.yaml -> results/experiments.md
python compare_retrieval.py --best                          # top_k, BM25, hybrid, rerank -> results/retrieval_methods_*.md
python run_experiments.py --file experiments_answer.yaml    # phần trả lời: prompt, kiểm tra ngôn ngữ, tách câu hỏi, rerank, bộ test
```

Kết quả trên **bộ test** (10 câu):

| Cấu hình | Đúng (từ khoá) | Giám khảo correct | Ngôn ngữ đúng | hit@1 | MRR | s/câu |
|---|---|---|---|---|---|---|
| Baseline: prompt v2, vector, 500/50, k 4 | 0.60 | 0.85 | 0.80 | 0.50 | 0.67 | 15 |
| Prompt v5 + kiểm tra ngôn ngữ bằng code + rerank | **0.80** | **0.90** | **1.00** | **0.88** | **0.94** | 25 |

Giữ chunk fixed 500/50 (không cách chia nào hơn quá một câu). Không giữ hybrid và tách câu hỏi (chưa tốt hơn trên câu trả lời). Chi tiết, bảng từng thí nghiệm và lý do: [notes/thu-nghiem-tuan3.md](notes/thu-nghiem-tuan3.md). Muốn thử rerank: đặt `rerank: true` trong `config.yaml`, cần `pip install -r requirements-rerank.txt` và tải model khoảng 2,3 GB lần đầu.

### Tuần 4: cấu hình đang dùng

Đo trên đủ 21 câu dev, mỗi cấu hình 2 lần, có chấm tay các câu mà từ khoá và giám khảo khác nhau:

| Cấu hình | Đúng nội dung | Đúng và đúng ngôn ngữ câu hỏi | s/câu |
|---|---|---|---|
| Baseline v2 | 18/21 | 10/21 | 18–23 |
| **Prompt v5 + `language_guard` (đang dùng)** | 18/21 | **18/21** | 20–22 |
| Như trên + rerank | 19/21 | 19/21 | 33–36 |
| Như trên + decompose_v2 (không rerank) | 17/21 | 17/21 | 30–33 |

Rerank tắt mặc định vì chỉ hơn 1 câu mà chậm thêm khoảng 14 giây/câu. Lý do đầy đủ: mục 8 của [notes/thu-nghiem-tuan3.md](notes/thu-nghiem-tuan3.md).

### Baseline tuần 2: golden set 21 câu

Bộ câu hỏi kiểm thử `eval/questions.jsonl` (mỗi dòng một câu: câu hỏi, đáp án mong đợi, nguồn đúng gồm file + trang, loại câu, từ khoá chấm):

- **direct** (12 câu): đáp án nằm ở một chỗ.
- **multi** (6 câu): phải ghép từ 2 đoạn trở lên; câu 21 cần 2 tài liệu khác nhau (NIST và FTC).
- **not_in_docs** (3 câu): tài liệu không có, hệ thống phải nói không biết.

Một nguồn có thể ghi thêm các trang khác cũng chứa đáp án (`"alt"`), để không chấm trượt oan khi đáp án xuất hiện ở nhiều chỗ.

**Cách chạy đánh giá:**

```bash
python run_eval.py --repeat 3      # khoảng 30–45 phút; kết quả trong results/report.md và results/results.csv
```

Mỗi lần lặp gồm 3 bước, cũng chạy riêng được:

| Bước | Script | Đo gì |
|---|---|---|
| 1. Trả lời | `evaluate.py` | Hỏi 21 câu; chấm bằng từ khoá; kiểm tra câu trả lời đúng ngôn ngữ câu hỏi |
| 2. Truy xuất | `eval_retrieval.py` | hit@1, hit@k, recall@k, MRR, precision@k, danh sách câu trượt, distance của đoạn top-1 |
| 3. Giám khảo LLM | `eval_generation.py` | `correct` (so với đáp án), `faithful` (so với các đoạn đã lấy), tỉ lệ khớp với điểm chấm tay trong `eval/human_labels.csv` |

Giám khảo trả về JSON `{"reason", "correct", "faithful"}`, lý do viết trước điểm. JSON được ép theo schema của Ollama, kiểm tra bằng pydantic, sai thì hỏi lại tối đa 2 lần, vẫn sai thì ghi `judge_error`. Có hai prompt để so sánh: `prompts/judge_zero_shot.txt` và `prompts/judge_few_shot.txt` (3 ví dụ tự đặt).

**Điểm baseline** (chunk 500/50, top_k 4, bge-m3, qwen2.5:7b, temperature 0, prompt v4; log `runs/2026-12-10_10-46-45` và `runs/2026-12-09_17-14-17`):

| Phần | Chỉ số | Giá trị |
|---|---|---|
| Truy xuất (18 câu có nguồn) | hit@1 · hit@4 · recall@4 · MRR · precision@4 | 0.611 · 0.944 · 0.944 · 0.769 · 0.444 |
| Trả lời, chấm từ khoá | Đúng | 18/21 (direct 12/12, multi 3/6, not_in_docs 3/3) |
| Trả lời, chấm tay | correct · faithful | 18/21 · 20/21 |
| Ngôn ngữ | Trả lời đúng ngôn ngữ của câu hỏi | 21/21 |
| Giám khảo LLM (qwen2.5:7b) | Khớp với chấm tay: correct · faithful (zero-shot và few-shot như nhau) | 86% · 90% |
| Độ ổn định | 3 lần chạy cùng cấu hình (`results/report.md`) | Điểm tự động giống hệt; giám khảo dao động 0.05–0.10 |

Câu sai: 6, 19, 21, đều là câu tổng hợp. Phân tích theo nguyên nhân (chunk cắt rời đáp án, k nhỏ, một tài liệu chiếm hết top-k, prompt) và 3 hướng cải thiện cho tuần 3: [notes/phan-tich-loi-baseline.md](notes/phan-tich-loi-baseline.md).

Tăng `top_k` lên 8 (`eval_retrieval.py --top-k 8`): hit@8 = 1.0, recall@8 = 0.972 nhưng precision@8 giảm còn 0.361; câu 21 vẫn không lấy được đoạn FTC.

### Tuần 1: bộ 10 câu, so sánh tham số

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

Chi tiết từng câu (câu trả lời, đoạn tìm được, điểm) nằm trong các file `results/results_*.csv`.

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
| `prompts/` | System prompt theo phiên bản: `prompt_v1.txt` đến `prompt_v5.txt` (đang dùng: v5); prompt của giám khảo `judge_zero_shot.txt`, `judge_few_shot.txt` |
| `llm.py` | Gọi Ollama API (embedding, chat, chat từng phần), chỉ dùng thư viện chuẩn của Python |
| `ingest.py` | Đọc PDF, Word và ảnh trong `docs/`, cắt chunk theo từng trang (Word: theo từng mục) (`chunk_text`: cắt đều; `chunk_recursive`: cắt ở cuối đoạn / câu / từ, chọn bằng `chunker` trong `config.yaml`), gán `chunk_id` → `chunks.jsonl` |
| `ocr.py` | Đọc chữ từ ảnh và trang PDF scan bằng vision model (Ollama) hoặc Tesseract, có cache |
| `embed_store.py` | Tạo embedding cho từng chunk và lưu vào Chroma |
| `query.py` | Hỏi đáp: tìm top-k → ghép prompt → gọi LLM → in câu trả lời và nguồn |
| `run_log.py` | Ghi log mỗi lần chạy ra `runs/<thời gian>/` |
| `chunk_viewer.py` | Giao diện web: hỏi đáp, API, tài liệu, so sánh index, tìm chunk, chunk đã được dùng |
| `app.py`, `.streamlit/config.toml` | Giao diện chat bằng Streamlit, gọi `api.py` qua HTTP |
| `api.py` | API bằng FastAPI: `/ask`, `/ask/stream`, `/documents`, `/health`, `/feedback` |
| `measure_latency.py` | Đo thời gian từng bước của 5 câu hỏi qua API → `results/latency.md` |
| `run_eval.py` | Đánh giá đầy đủ bằng một lệnh (gọi 3 script bên dưới), lặp lại nhiều lần, xuất `results/report.md` và `results/results.csv` |
| `evaluate.py` | Hỏi bộ câu test, chấm câu trả lời bằng từ khoá và kiểm tra ngôn ngữ, xuất file CSV |
| `eval_retrieval.py` | Đo phần tìm kiếm: hit@1, hit@k, recall@k, MRR, precision@k, câu trượt, distance top-1 |
| `eval_generation.py` | LLM-as-a-judge: chấm `correct` và `faithful`, so với điểm chấm tay |
| `eval/questions.jsonl` | Golden set 21 câu (đang dùng) |
| `eval/dev.jsonl`, `eval/test.jsonl` | Bộ dev (21 câu, dùng để thử nghiệm tuần 3) và bộ test (giữ lại, chỉ chạy cuối cùng) |
| `eval/human_labels.csv` | Điểm chấm tay 21 câu trả lời của baseline, dùng để kiểm tra giám khảo LLM |
| `run_experiments.py`, `experiments.yaml` | Thí nghiệm chunking (tuần 3): chạy `eval_retrieval.py` cho từng thí nghiệm trong `experiments.yaml`, ghi `results/experiments.csv` và `results/experiments.md` |
| `retrievers.py` | Các cách tìm chunk: vector, BM25 (`rank_bm25`), hybrid (RRF), reranker cross-encoder |
| `compare_retrieval.py` | So sánh top_k 2/4/6/8 và 5 cách truy xuất trên bộ dev: điểm, thời gian mỗi câu, câu được sửa / bị làm hỏng |
| `compare_full_dev.py` | Tuần 4: so 4 cấu hình trên đủ 21 câu dev, từng câu được cứu / bị hỏng, dùng điểm chấm tay trong `results/hand_grades_week4.csv` → `results/full_dev_compare.md` |
| `check_progress.py` | Xem tiến độ của `evaluate.py` / `run_experiments.py` đang chạy |
| `inspect_chunk.py` | Mở một bản ghi trong Chroma (`collection.get`) và in mọi trường |
| `download_docs.py` | Tải các PDF công khai trong `docs_sources.yaml` về `docs/` |
| `docs_sources.yaml` | Danh sách tài liệu: link, ngôn ngữ, chủ đề, giấy phép |
| `questions.json` | Bộ 10 câu cũ của tuần 1 (`evaluate.py --questions questions.json`) |
| `Dockerfile`, `docker-compose.yml`, `.dockerignore` | Chạy project bằng Docker: Chroma server, trang web, mọi script |
| `serve.py` | Bật `api.py` và `app.py` cùng lúc |
| `envfile.py`, `.env.example` | Địa chỉ và cổng lấy từ biến môi trường hoặc `.env` |
| `requirements.txt` | Thư viện để chạy, đã ghim phiên bản. `requirements-dev.txt`: thêm pytest. `requirements-rerank.txt`: thêm reranker (kéo theo PyTorch) |
| `docs/` | 14 PDF và 3 file Word dùng làm dữ liệu |
| `tests/` | pytest: cắt chunk, đọc DOCX, API, giao diện chat, lọc theo tài liệu, gọi Ollama (`python -m pytest`, không cần Ollama hay index) |
| `eval/dev_docx.jsonl` | 4 câu dev về DOCX, tách khỏi `dev.jsonl` để 21 câu cũ vẫn so được với số tuần 3. `eval/dev25.jsonl` = cả hai bộ gộp lại |
| `chroma_db/` | Index chính (1076 chunk) khi chạy không dùng Docker. Không đưa lên GitHub: tạo bằng `ingest.py` + `embed_store.py` |
| `notes/` | Sơ đồ luồng RAG, ghi chú về bản ghi Chroma, phân tích lỗi, thử nghiệm tuần 3 (`tuan3-chunking-truy-xuat.md`, tổng kết `thu-nghiem-tuan3.md`) |
| `experiments_answer.yaml` | Thí nghiệm phần trả lời tuần 3 (baseline v2, kiểm tra ngôn ngữ, prompt v5, tách câu hỏi, rerank, hybrid, gộp, bộ test) |
| `results/` | Mọi bảng kết quả: `results_*.csv` của `evaluate.py`, `eval_retrieval.py` (`results_retrieval_*`), `eval_generation.py` (`results_judge_*`); `report.md` và `results.csv` của lần chạy `run_eval.py` gần nhất |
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
| `prompt_version` | `v5` | Dùng file `prompts/prompt_v5.txt`. Từ v3, code tự xác định ngôn ngữ trả lời theo câu hỏi và hỏi lại nếu câu trả lời lẫn chữ Trung | không cần |

Hiện có 5 phiên bản prompt. `prompt_v1.txt` là bản đầu tiên. `prompt_v2.txt` sửa lỗi chèn tiếng Trung và câu "không biết" thừa (xem [Phân tích lỗi từ log](#phân-tích-lỗi-từ-log-prompt-v1-và-v2)), nhưng vẫn có lúc lẫn tiếng Trung ở câu hỏi về thuật ngữ AI. `prompt_v3.txt`: code ghi thêm dòng `Answer language: English/Vietnamese` cạnh câu hỏi và hỏi lại nếu câu trả lời có chữ Trung. `prompt_v5.txt` (đang dùng): bỏ ví dụ trùng chủ đề với bộ câu hỏi, đọc hết các đoạn trước khi nói "không biết". `prompt_v4.txt`: thêm prompt riêng bằng tiếng Việt cho câu hỏi tiếng Việt, ví dụ mẫu, và một bước dịch cuối nếu vẫn còn chữ Trung. Muốn thử prompt mới thì tạo file `prompts/prompt_v5.txt`, giữ nguyên các bản cũ để so sánh, rồi chạy `python run_eval.py --prompt-version v5`.

`evaluate.py` nhận `--chunk-size`, `--overlap`, `--top-k`, `--prompt-version` để ghi đè tạm thời. Muốn dùng hẳn một file cấu hình khác: `RAG_CONFIG=exp.yaml python evaluate.py` (PowerShell: `$env:RAG_CONFIG="exp.yaml"`).

### Log mỗi lần chạy: `runs/<thời gian>/`

Mỗi lần chạy `query.py` (cả phiên hỏi liên tục), mỗi lần chạy `evaluate.py` và **mỗi câu hỏi trên trang web** tạo một thư mục, ví dụ `runs/2026-12-07_14-31-26/` (năm-tháng-ngày_giờ-phút-giây, giờ Việt Nam, để thư mục tự xếp theo thời gian). Trường `kind` trong `config.yaml` của log cho biết nguồn: `query`, `evaluate`, `web`, `api`, `eval_retrieval`, `judge` (giám khảo LLM) hoặc `run_eval`. Trang `/usage` hiển thị thời gian dạng `14:31:26 07/12/2026`.

| File | Nội dung |
|---|---|
| `config.yaml` | Cấu hình thực tế đã dùng (kể cả tham số ghi đè từ dòng lệnh), lệnh đã chạy, thông tin index |
| `prompt.txt` | System prompt đã gửi cho LLM |
| `log.jsonl` | Mỗi câu hỏi một dòng JSON: câu hỏi, các đoạn tìm được (`chunk_id`, file, trang, `distance`, `score = 1 − distance`, nội dung), câu trả lời, thời gian. `evaluate.py` ghi thêm đáp án mong đợi và kết quả chấm |
| `summary.json`, `results_*.csv` | Chỉ có ở các script đánh giá: tổng kết và bảng kết quả (`run_eval` có thêm `report.md`, `results.csv`); bản chính nằm trong `results/` |

### chunk_id

Mỗi đoạn có một id cố định dạng `<tên file>_p<trang>_c<số thứ tự trong trang>`, ví dụ `northwind_employee_handbook_p2_c3` là đoạn thứ 4 (đếm từ 0) của trang 2 trong file `northwind_employee_handbook.pdf`. Chạy lại `ingest.py` với cùng file và cùng `chunk_size` / `overlap` thì luôn ra cùng id, nên so sánh được log giữa các lần chạy. Nếu hai file trùng tên khi bỏ đuôi (`a.pdf` và `a.png`), `ingest.py` dừng lại và báo đổi tên.

Mỗi bản ghi trong Chroma lưu những gì và từng trường dùng để làm gì: [notes/ban-ghi-chroma.md](notes/ban-ghi-chroma.md)

### File Word (.docx)

File Word không lưu số trang: trang bị ngắt ở đâu tuỳ font, máy in và phiên bản Word. Vì vậy `ingest.load_docx()` cắt theo **mục** (phần nằm giữa hai heading) và nguồn được ghi bằng đường dẫn heading:

```text
[1] policy.docx, section "2. Quyền lợi > 2.1 Nghỉ phép"  (policy_s3_c0, score 0.71)
```

- **Metadata:** chunk của DOCX có `section` và `section_no`, không có `page`. Chunk của PDF giữ nguyên như cũ.
- **chunk_id:** `<tên file>_s<số thứ tự mục>_c<số thứ tự trong mục>`, cố định giữa các lần chạy khi file không đổi. Thêm một heading ở giữa file thì số của các mục phía sau tăng lên.
- **Không cắt đôi hàng của bảng hay câu** (`docx_chunker: recursive` trong `config.yaml`; PDF vẫn cắt đều 500 ký tự). Cắt đều làm tên hàng nằm ở một chunk, giá trị ở chunk sau, và LLM lấy nhầm giá trị của hàng khác.
- **Chunk không cắt ngang heading.** Tên mục nằm ở đầu chunk đầu tiên của mục nên tìm theo tên mục được. Các chunk sau chỉ có tên mục trong metadata; ghép tên mục vào mọi chunk trước khi embed là một thí nghiệm nên đo riêng.
- **Bảng** nằm đúng vị trí trong mục, mỗi hàng một dòng, lặp lại tên cột: `Thâm niên: Từ 3 năm | Số ngày: 15.` Nhờ vậy chunk chỉ có nửa sau của bảng vẫn hiểu được.
- **Giới hạn:** heading phải dùng style Heading (hoặc có outline level). Chữ in đậm giả làm heading được coi là đoạn thường. Không đọc header/footer, text box, hình ảnh và số tự động của danh sách. Mục lục được bỏ qua.

Thêm hoặc đổi file trong `docs/` thì chạy lại `ingest.py` và `embed_store.py`. Index trong `eval_db/` tự build lại vì dấu vân tay của `docs/` đã đổi.

```bash
python eval_retrieval.py --questions eval/dev.jsonl        # 21 câu cũ, giờ có thêm chunk DOCX cạnh tranh
python eval_retrieval.py --questions eval/dev_docx.jsonl   # 4 câu về DOCX
pip install -r requirements-dev.txt && python -m pytest    # test, khoảng 10-20 giây
```

`pypdf` được ghim đúng phiên bản trong `requirements.txt`, vì phiên bản khác tách chữ khác và làm đổi nội dung chunk.

### Chạy bằng Docker

Mọi script chạy được trong Docker, không cần cài Python hay venv. Cần [Docker Desktop](https://www.docker.com/products/docker-desktop/) và Ollama đang chạy trên máy (container gọi tới Ollama qua `host.docker.internal:11434`).

**Lần đầu** (build image mất vài phút, rồi tạo index trong Docker volume):

```bash
docker compose build
docker compose up -d
docker compose run --rm app python ingest.py
docker compose run --rm app python embed_store.py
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

Container `app` dùng thẳng thư mục project (`.:/app`), nên sửa code không cần build lại, và các kết quả (`runs/`, `results/`, README) nằm ngay trên máy. Riêng index nằm trong Docker volume (xem bên dưới). Chỉ cần `--build` lại khi đổi `requirements.txt`.

**Index nằm trong Docker, không nằm trên máy.** Chroma server lưu index trong Docker volume `rag-chroma-data` (xem trong Docker Desktop → Volumes), và mọi script trong Docker đọc/ghi index qua server (`CHROMA_HOST=chroma`). Thư mục `chroma_db/` trên máy chỉ còn là bản để đưa lên GitHub, Docker không đọc hay ghi vào nó:

| Lệnh | Tác dụng |
|---|---|
| `docker compose run --rm seed` | Chép `chroma_db/` trên máy vào volume (ví dụ khi đã tạo index bằng Python trên máy, không muốn embed lại trong Docker) |
| `docker compose run --rm export` | Chép index trong volume ra `chroma_db/` trên máy, ví dụ để dùng với cách 2 |

Trước `seed` và `export`, chạy `docker compose down` để Chroma server không ghi dở. **Không dùng `docker compose down -v`**: `-v` xoá luôn volume, mất index trong Docker (tạo lại bằng `seed` hoặc `embed_store.py`).

Chạy trên Windows (không Docker) thì `chroma_host` trong `config.yaml` để trống và các script mở thẳng thư mục `chroma_db/` như cũ. `evaluate.py` luôn dùng `eval_db/` riêng.

**Xem log:**

- **Docker Desktop → Containers → `rag-learning-ocr`**: bấm vào từng container (`chroma-1`, `viewer-1`, `app-run-...`) → tab **Logs**. Mỗi lần `docker compose run` tạo một container `app-run-...` riêng và giữ lại sau khi chạy xong, nên xem lại được log của từng lần chạy. Dọn bằng `docker container prune`.
- Dòng lệnh: `docker compose logs -f chroma viewer`.
- Docker giữ tối đa 3 file × 10 MB log cho mỗi container. Log chi tiết của từng câu hỏi (config, đoạn truy xuất, câu trả lời) vẫn nằm trong `runs/` như khi chạy không Docker.

**Tắt:** `docker compose down`

### Đọc dữ liệu từ ảnh (OCR)

OCR đang **tắt** (`ocr: enabled: false` trong `config.yaml`), vì 14 PDF hiện tại đều có chữ, chỉ có 2 trang toàn ảnh trang trí. Muốn dùng OCR: đổi thành `enabled: true`, tải model OCR, bỏ ảnh (`.jpg`, `.png`, ...) hoặc PDF scan vào `docs/` rồi chạy lại `ingest.py` và `embed_store.py`. Trang PDF có ít hơn 20 ký tự text được coi là trang scan và tự động chạy OCR. Đoạn đọc bằng OCR được đánh dấu `[OCR]` trong phần nguồn.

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

17 tài liệu công khai (14 PDF, 3 DOCX), **không dùng dữ liệu khách hàng**. Danh sách đầy đủ (link, giấy phép) ở `docs_sources.yaml`.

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
| Quản lý dự án (DOCX) | HHS Risk Management Plan template, ComplianceDocs Change Management Policy | en |
| Xử lý tài liệu (DOCX) | Báo cáo chuyên đề về chỉnh sửa bố cục Word (tài liệu minh hoạ, dữ liệu giả định) | **vi** |

Ba tài liệu "tự tạo" (Northwind, AquaPure, Networking Basics) là tài liệu mẫu về một công ty và sản phẩm giả lập, viết riêng cho project để kiểm tra RAG. Cả 17 file đều có trong repo. Tài liệu tự tạo và tài liệu của chính phủ Mỹ là public domain. Raspberry Pi Product Brief (© Raspberry Pi Ltd) và hai bài báo arXiv thuộc bản quyền của tác giả / công ty, được đưa vào chỉ cho mục đích học tập; link gốc nằm trong `docs_sources.yaml`.

## Giới hạn và hướng phát triển

**Giới hạn hiện tại:**

- **Chia chunk theo ký tự:** có thể cắt ngang giữa câu hoặc giữa bảng. Overlap 50 ký tự chỉ giảm được một phần vấn đề.
- **Chia theo từng trang:** đoạn văn kéo dài qua hai trang bị tách thành hai chunk riêng.
- **Bảng bị làm phẳng:** pypdf đọc bảng thành một dòng chữ liền, nên mất cấu trúc hàng và cột.
- **OCR có thể sai:** chữ viết tay xấu, ảnh mờ hoặc nghiêng làm sai chữ, nên truy xuất kém hơn. Vision model không xoay ảnh tự động, nên chụp thẳng.
- **OCR mất bố cục:** bảng và nhiều cột trong ảnh bị đọc thành dòng chữ liền.
- **Không có ngưỡng distance:** luôn lấy đủ top-k, kể cả khi các đoạn không liên quan. Việc từ chối trả lời hoàn toàn dựa vào prompt.
- **top-k cố định:** câu hỏi cần nhiều đoạn có thể bị thiếu thông tin.
- **Mặc định chỉ tìm theo nghĩa (vector):** tìm từ khóa chính xác (mã sản phẩm, số hiệu) có thể kém. BM25, hybrid và rerank đã có (`config.yaml`) nhưng tắt, vì chưa cải thiện câu trả lời đủ nhiều trên bộ dev.
- **Câu hỏi cần ghép nhiều nguồn vẫn hay sai:** câu dev 6, 19, 21.
- **Câu hỏi nối tiếp được viết lại bằng LLM** nên có thể bị viết sai ý. Giao diện hiện câu đã viết lại để người dùng nhận ra. `query.py` và trang `/ask` không có hội thoại.
- **LLM vẫn có thể bịa:** prompt giảm nguy cơ này nhưng không loại bỏ hoàn toàn. Cần kiểm tra trích dẫn.
- **Tạo lại toàn bộ index** mỗi lần chạy `embed_store.py`. Riêng thêm PDF qua trang Tài liệu thì chỉ embed file mới, nhưng chưa có xoá hay sửa một file đã có trong index.
- **Bộ câu hỏi còn nhỏ** (25 câu dev, 10 câu test): chênh lệch một câu chưa nói được gì.
- **Giao diện web không có đăng nhập**, chỉ dùng trên máy cá nhân.

**Hướng phát triển:** thêm câu hỏi multi vào bộ dev rồi đo lại rerank, thêm ngưỡng distance, đưa API và giao diện chat vào Docker, dùng `feedback.jsonl` để bổ sung bộ dev, xoá / cập nhật tài liệu trên giao diện, triển khai lên server có đăng nhập, so sánh với bản dùng LlamaIndex hoặc LangChain.
