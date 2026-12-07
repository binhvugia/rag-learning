# Một bản ghi (chunk) trong Chroma lưu những gì?

Ghi chú này mở một bản ghi thật trong Chroma bằng `collection.get()` và giải thích từng trường: lưu cái gì, ở đâu, và code dùng nó để làm gì.

## Cách mở

```bash
python inspect_chunk.py aquapure_x200_user_manual_p1_c0          # theo chunk_id
python inspect_chunk.py --source northwind_employee_handbook.pdf --page 2
python inspect_chunk.py --db eval_db --collection cs500-ov50-bge-m3   # index của evaluate.py
```

Bên trong `inspect_chunk.py` chỉ là:

```python
col = chromadb.PersistentClient(path="chroma_db").get_collection("pdf_chunks")
res = col.get(ids=["aquapure_x200_user_manual_p1_c0"],
              include=["documents", "metadatas", "embeddings"])
```

Lưu ý: `get()` mặc định **không** trả về embedding (vì nặng). Phải ghi rõ `"embeddings"` trong `include`.

## Bản ghi mẫu

Đọc từ index `cs500-ov50-bge-m3` (chunk 500 / overlap 50, model bge-m3) trong `eval_db/`, dựng ngày 2026-12-04. Index này dựng trước khi đổi định dạng id, nên id cũ là `aquapure_x200_user_manual-p1-c0`. Sau khi chạy lại `ingest.py` + `embed_store.py`, id mới là `aquapure_x200_user_manual_p1_c0`, các trường khác giữ nguyên.

```text
id        : aquapure_x200_user_manual_p1_c0
document  : "Sample document for RAG testing. AquaPure X200 is a fictional product. Page 1
             AquaPure X200 Water Purifier - User Manual 1. Safety Information Read all
             instructions before using the AquaPure X200. Connect the purifier only to a cold
             water supply between 5 and 38 degrees Celsius. ... a pre-ins"      (500 ký tự)
metadata  : {"source": "aquapure_x200_user_manual.pdf", "page": 1, "chunk": 0, "ocr": false}
embedding : 1024 số thực, 6 số đầu = [-0.0489, 0.0078, -0.064, 0.0155, -0.025, -0.0704]
            độ dài (L2 norm) = 1.0000
```

## Từng trường lưu gì và dùng để làm gì

| Trường | Giá trị mẫu | Ai tạo ra | Dùng để làm gì |
|---|---|---|---|
| `id` (chunk_id) | `aquapure_x200_user_manual_p1_c0` | `ingest.chunk_id()`: `<tên file>_p<trang>_c<số thứ tự trong trang>` | Khóa duy nhất, Chroma bắt buộc phải có. Dùng để `get` / `delete` / `update` đúng một chunk. Được ghi vào log `runs/` và cột *Retrieved* của CSV, nên đọc log là biết ngay chunk nào được lấy. Vì id **ổn định** (cùng file, trang, vị trí thì cùng id), có thể so sánh hai lần chạy với nhau, và sau này chấm truy xuất theo từng chunk thay vì theo trang. |
| `document` | 500 ký tự chữ của chunk | `ingest.chunk_text()` | Chữ gốc để đưa vào prompt (`query.build_context`), in ra khi chạy `-v`, và lưu vào log. Chroma **không** dùng trường này để tìm theo nghĩa; tìm theo nghĩa dùng `embedding`. Chroma có thêm chỉ mục full-text cho `document`, nên lọc được theo từ khóa: `col.query(..., where_document={"$contains": "RO-3"})`. |
| `embedding` | vector 1024 chiều | bge-m3 qua Ollama (`llm.embed`) | Dùng để tìm kiếm: Chroma đưa vector vào chỉ mục HNSW, khi hỏi thì tìm các vector gần vector câu hỏi nhất. Độ dài vector ≈ 1 (bge-m3 đã chuẩn hóa), nên khoảng cách cosine chỉ phụ thuộc vào hướng: `distance = 1 − cosine similarity`. Số chiều phụ thuộc model: đổi model embedding thì phải tạo lại toàn bộ index. |
| `metadata.source` | `aquapure_x200_user_manual.pdf` | `ingest.load_pages()` | Trích nguồn trong câu trả lời ("source: …, page …"). `evaluate.py` dùng để kiểm tra truy xuất đúng file chưa. Lọc được: `where={"source": "..."}`. |
| `metadata.page` | `1` (kiểu int) | `ingest.load_pages()` | Trích nguồn theo trang. `evaluate.py` chấm truy xuất theo cặp (file, trang). Vì chia chunk theo từng trang, số trang luôn chính xác. |
| `metadata.chunk` | `0` (kiểu int) | vị trí chunk trong trang | Biết chunk nằm ở đâu trong trang. Có thể lấy thêm chunk liền trước/liền sau (`chunk ± 1`) khi câu trả lời bị cắt giữa hai chunk, như câu 6 ở tuần 1. Trùng thông tin với id nhưng lưu kiểu số nên lọc được: `where={"chunk": {"$lte": 1}}`. |
| `metadata.ocr` | `false` | `true` nếu trang được đọc bằng OCR | `build_context` thêm cảnh báo "read by OCR, may contain errors" vào prompt, và phần nguồn in thêm `[OCR]`. |

**Không lưu trong bản ghi:** `distance` / `score`. Hai giá trị này được tính lại mỗi lần hỏi, vì chúng phụ thuộc vào câu hỏi. `query.retrieve()` lấy `distance` từ Chroma, log lưu thêm `score = 1 − distance` cho dễ đọc (càng lớn càng giống).

## Metadata của cả collection (không phải từng chunk)

`embed_store.py` lưu cấu hình đã dùng để dựng index vào metadata của collection:

```text
{"hnsw:space": "cosine", "embedding_model": "bge-m3", "chunk_size": 500, "overlap": 50,
 "docs": "<hash các file trong docs/>", "built_at": "..."}
```

- `hnsw:space: cosine`: dùng khoảng cách cosine (mặc định của Chroma là L2).
- `embedding_model`: `query.py` dừng lại nếu `config.yaml` đang dùng model khác, vì vector của hai model không so sánh được với nhau.
- `chunk_size`, `overlap`: `query.py` cảnh báo nếu khác `config.yaml` (tức là đã sửa config nhưng quên chạy lại `ingest.py` + `embed_store.py`).
- `docs`: `evaluate.py` dùng để biết file trong `docs/` có thay đổi không, nếu có thì dựng lại index.

## Chroma cất bản ghi ở đâu trên đĩa

Mở thẳng file `chroma.sqlite3` bằng SQLite thì thấy một bản ghi bị tách ra nhiều nơi:

| Nơi lưu | Nội dung |
|---|---|
| bảng `embeddings` | ánh xạ `id` (chuỗi) sang một số nội bộ |
| bảng `embedding_metadata` | mỗi trường metadata là một dòng, có cột riêng cho từng kiểu (`string_value`, `int_value`, `bool_value`). `document` cũng nằm ở đây, với key `chroma:document` |
| bảng `embeddings_queue` | nhật ký ghi: mỗi lần `add` lưu vector dạng FLOAT32 (1024 × 4 = 4096 byte) cùng metadata |
| thư mục `<uuid>/` (`data_level0.bin`, `link_lists.bin`, …) | chỉ mục HNSW chứa vector, là phần dùng để tìm kiếm nhanh |

Vì vậy không nên sửa tay các file này. Muốn xem dữ liệu thì dùng `collection.get()`.
