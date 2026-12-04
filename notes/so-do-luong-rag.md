# Sơ đồ luồng RAG: Indexing và Querying

RAG gồm 2 giai đoạn:
- **Indexing** (chuẩn bị): chạy **một lần**, và chạy lại khi tài liệu hoặc model embedding thay đổi.
- **Querying** (hỏi đáp): chạy **mỗi lần** có câu hỏi.

```mermaid
flowchart TB
    subgraph IDX["1 - INDEXING: ingest.py + embed_store.py"]
        direction LR
        A["PDF trong docs/"] -->|"pypdf: đọc từng trang"| B["Text + metadata<br/>file, trang"]
        S["PDF scan / ảnh<br/>trong docs/"] -->|"OCR: ocr.py<br/>qwen2.5vl hoặc Tesseract"| B
        B -->|"chunk 500 ký tự<br/>overlap 50"| C["Chunks<br/>chunks.jsonl"]
        C -->|"bge-m3 qua Ollama"| D["Vector 1024 chiều<br/>cho mỗi chunk"]
        D -->|"lưu vector + text + metadata"| E[("Chroma<br/>chroma_db/")]
    end

    subgraph QRY["2 - QUERYING: query.py"]
        direction LR
        Q["Câu hỏi"] -->|"bge-m3<br/>cùng model embedding"| QV["Vector câu hỏi"]
        QV -->|"cosine distance<br/>lấy top-k = 4"| R["4 chunk gần nhất<br/>+ nguồn"]
        R -->|"đánh số 1 đến 4"| P["Prompt =<br/>system prompt + context + câu hỏi"]
        P -->|"qwen2.5:7b<br/>temperature 0"| ANS["Câu trả lời<br/>+ trích nguồn 1, 2"]
    end

    E -. "tìm kiếm vector" .-> R
```

## Giải thích từng bước

| Bước | File | Làm gì |
|---|---|---|
| Load | `ingest.py` | Đọc text từng trang PDF bằng pypdf, làm sạch khoảng trắng |
| OCR | `ocr.py` | Trang PDF scan (gần như không có text) và file ảnh: tiền xử lý ảnh rồi nhận dạng chữ |
| Chunk | `ingest.py` | Cắt thành đoạn 500 ký tự, chồng lấn 50, giữ tên file và số trang |
| Embed | `embed_store.py` + `llm.py` | Gửi từng chunk sang bge-m3 (Ollama), nhận vector 1024 số |
| Store | `embed_store.py` | Lưu vector, text và metadata vào Chroma (khoảng cách cosine) |
| Embed câu hỏi | `query.py` + `llm.py` | Tạo vector cho câu hỏi bằng **cùng model** bge-m3 |
| Retrieve | `query.py` | Chroma trả về 4 chunk có cosine distance nhỏ nhất |
| Ghép prompt | `query.py` | System prompt (luật) + 4 chunk đánh số [1]–[4] + câu hỏi |
| Generate | `query.py` + `llm.py` | qwen2.5:7b trả lời chỉ dựa trên context, trích nguồn, nói "không biết" nếu không có |

## Hai loại lỗi tương ứng với hai nửa của luồng Querying

- **Lỗi truy xuất (Retrieval):** sai ở bước *Retrieve*. Top-k không chứa đoạn có đáp án. Cách sửa: chunk size, overlap, cách chia chunk, model embedding, top-k.
- **Lỗi sinh (Generation):** sai ở bước *Generate*. Đã có đúng đoạn nhưng model trả lời sai hoặc bịa. Cách sửa: prompt, model LLM, temperature.
