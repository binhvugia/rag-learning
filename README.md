# Simple RAG: hỏi đáp tài liệu PDF và ảnh (không dùng framework)

Hệ thống RAG (Retrieval-Augmented Generation) tự viết bằng Python, **không dùng LangChain hay LlamaIndex**.
Người dùng đặt câu hỏi về một bộ tài liệu PDF, kể cả **PDF scan và ảnh chụp** (đọc bằng OCR). Hệ thống tìm những đoạn liên quan nhất, rồi cho LLM trả lời **chỉ dựa trên các đoạn đó**, kèm nguồn (tên file, số trang). Nếu tài liệu không có thông tin, hệ thống trả lời là không biết.

Mọi thứ chạy **trên máy local**: Ollama cho model, Chroma cho vector database. Không gửi dữ liệu ra ngoài.

## Luồng hoạt động

```mermaid
flowchart LR
    subgraph IDX["Indexing"]
        A["PDF"] -->|"pypdf"| B["Text + metadata"]
        S["PDF scan / ảnh"] -->|"OCR"| B
        B -->|"chunk 500 / overlap 50"| C["Chunks"] -->|"bge-m3"| D[("Chroma")]
    end
    subgraph QRY["Querying"]
        Q["Câu hỏi"] -->|"bge-m3"| R["Top-4 chunk"] -->|"prompt"| L["qwen2.5:7b"] --> ANS["Trả lời + nguồn"]
    end
    D -.-> R
```

Sơ đồ chi tiết và giải thích từng bước: [notes/so-do-luong-rag.md](notes/so-do-luong-rag.md)

## Tài liệu học

- [Ghi chú kiến thức: LLM cơ bản và Hiểu RAG](notes/kien-thuc-llm-rag.md): trả lời các câu hỏi kiến thức của Thứ 3 và Thứ 4
- [Sơ đồ luồng RAG (Indexing & Querying)](notes/so-do-luong-rag.md)
- Bảng kết quả 10 câu hỏi kèm phân tích nguyên nhân: [sheet "Kết quả thử nghiệm"](https://claude.ai/artifact/4YXLFM7cWAEEQSL7tTupuP)

## Cấu trúc thư mục

| File | Vai trò |
|---|---|
| `config.py` | Cấu hình chung: model, chunk size, overlap, top-k, đường dẫn |
| `llm.py` | Gọi Ollama API (embedding và chat), chỉ dùng thư viện chuẩn của Python |
| `ingest.py` | Đọc PDF và ảnh trong `docs/` (trang scan và ảnh thì qua OCR), chia chunk theo từng trang, giữ metadata → `chunks.jsonl` |
| `ocr.py` | OCR: đọc chữ từ ảnh và trang PDF scan bằng vision model (Ollama) hoặc Tesseract, có cache |
| `embed_store.py` | Tạo embedding cho từng chunk và lưu vào Chroma (`chroma_db/`) |
| `query.py` | Hỏi đáp: tìm top-k → ghép prompt → gọi LLM → in câu trả lời và nguồn |
| `evaluate.py` | Chạy 10 câu hỏi test, tự kiểm tra truy xuất và câu trả lời, xuất file CSV |
| `questions.json` | 10 câu hỏi test kèm đáp án và nguồn mong đợi |
| `docs/` | Thư mục chứa PDF và ảnh (chỉ đưa tài liệu công khai lên GitHub) |
| `notes/` | Ghi chú kiến thức và sơ đồ luồng RAG |
| `results_*.csv` | Kết quả chạy `evaluate.py` với từng cấu hình |

## Cài đặt

Yêu cầu: Python 3.10 trở lên và [Ollama](https://ollama.com).

```bash
ollama pull bge-m3          # model embedding (đa ngôn ngữ, hỗ trợ tiếng Việt)
ollama pull qwen2.5:7b      # model trả lời

python -m venv venv
venv\Scripts\activate       # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
ollama pull qwen2.5vl:7b    # model OCR (vision), chỉ cần nếu có PDF scan hoặc ảnh
```

Trên Windows PowerShell, nếu báo lỗi "running scripts is disabled", chạy lệnh này trước:
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`

## Cách chạy

```bash
# 1. Bỏ 3–5 file PDF công khai vào docs/
python ingest.py            # đọc PDF và chia chunk
python embed_store.py       # tạo embedding và lưu vào Chroma

# 2. Hỏi đáp
python query.py "How many days of annual leave do I get?"
python query.py -v "..."    # -v: xem 4 chunk được tìm thấy và distance
python query.py             # chế độ hỏi liên tục

# 3. Đánh giá
python evaluate.py                              # cấu hình mặc định
python evaluate.py --chunk-size 300 --overlap 30
python evaluate.py --top-k 2
```

### Đọc dữ liệu từ ảnh (OCR)

Bỏ ảnh (`.jpg`, `.png`, ...) hoặc PDF scan vào `docs/` rồi chạy lại `ingest.py` và `embed_store.py`. Trang PDF có ít hơn 20 ký tự text được coi là trang scan và tự động chạy OCR. Chunk đọc bằng OCR được đánh dấu `[OCR]` trong phần nguồn.

```bash
python ocr.py anh_ghi_chep.jpg                      # thử OCR riêng một file, in ra chữ đọc được
python ocr.py tai_lieu_scan.pdf --engine tesseract
```

Hai engine, chọn bằng `OCR_ENGINE` trong `config.py`:

| Engine | Ưu điểm | Nhược điểm |
|---|---|---|
| `ollama` (mặc định, `qwen2.5vl:7b`) | Đọc tốt chữ viết tay và tiếng Việt có dấu, không cần cài thêm chương trình | Chậm hơn, không có độ tin cậy, đôi khi tự "sửa" chữ |
| `tesseract` | Nhanh, có độ tin cậy (%), rất chính xác với chữ in | Gần như không đọc được chữ viết tay; cần cài [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) (chọn Vietnamese) và `pip install pytesseract` |

Với Tesseract, `ocr.py` làm đủ các bước tiền xử lý OCR cổ điển: xoay theo EXIF, chuyển ảnh xám, phóng to ảnh nhỏ, lọc trung vị khử nhiễu, tăng tương phản, nhị phân hóa Otsu và tự phát hiện trang bị xoay 90°/180°/270°. Kết quả OCR được lưu trong `ocr_cache/`, nên chạy lại không phải OCR lại.

Chỉ cần chạy lại `ingest.py` và `embed_store.py` khi thay đổi PDF hoặc model embedding.

## Đánh giá

10 câu hỏi trong `questions.json`, gồm 3 loại:
- **direct** (5 câu): đáp án nằm rõ trong một đoạn. Có 1 câu hỏi bằng tiếng Việt để thử khả năng đa ngôn ngữ.
- **multi** (3 câu): cần tổng hợp từ 2 đoạn trở lên.
- **not_in_docs** (2 câu): tài liệu không có thông tin, nên hệ thống phải trả lời là không biết.

Cách phân loại lỗi:
- **Lỗi truy xuất (Retrieval):** top-k không chứa đoạn có đáp án, nên model không có thông tin để trả lời.
- **Lỗi sinh (Generation):** đã lấy đúng đoạn, nhưng model trả lời sai, thiếu ý hoặc tự bịa.

### Kết quả

| chunk_size / overlap | top_k | Truy xuất đúng (/8) | Trả lời đúng (/10) | Ghi chú |
|---|---|---|---|---|
| 500 / 50 | 4 | | | Cấu hình mặc định |
| 300 / 30 | 4 | | | |
| 1000 / 100 | 4 | | | |
| 500 / 50 | 2 | | | |
| 500 / 50 | 8 | | | |

**Nhận xét:** *(điền sau khi chạy, ví dụ: chunk nhỏ làm câu hỏi multi thiếu ý; top-k = 2 bỏ sót đoạn thứ hai…)*

## Giới hạn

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
- **Tạo lại toàn bộ index** mỗi lần chạy `embed_store.py`, không cập nhật từng phần.

## Hướng phát triển

Chia chunk theo câu hoặc đoạn văn, thêm ngưỡng distance, hybrid search, re-ranking, tăng chất lượng OCR (PaddleOCR, VietOCR, nhận dạng bảng), giao diện web (Streamlit), và so sánh với bản dùng LlamaIndex hoặc LangChain.
