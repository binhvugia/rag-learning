# Ghi chú kiến thức: LLM cơ bản (Thứ 3) và Hiểu RAG (Thứ 4)

Mỗi câu trả lời có phần **"Trong project"**, liên hệ với code trong repo này.

---

## Phần 1: LLM cơ bản (Thứ 3)

### 1. Token là gì? Vì sao chi phí và giới hạn tính theo token?

**Token** là đơn vị nhỏ nhất mà LLM đọc và viết. Đó không phải là từ hay ký tự, mà là các mảnh chữ do *tokenizer* cắt ra. Một từ phổ biến có thể là 1 token, còn một từ hiếm có thể bị cắt thành nhiều token. Với tiếng Anh, trung bình 1 token ≈ 4 ký tự ≈ 0,75 từ. Tiếng Việt (có dấu) thường tốn nhiều token hơn cho cùng một nội dung, tùy tokenizer của model.

**Vì sao tính theo token:**
- Model xử lý và sinh ra **từng token một**. Mỗi token cần một lượt tính toán, nên công sức (GPU, thời gian) tỉ lệ với số token chứ không phải số từ hay số câu.
- Vì vậy, nhà cung cấp tính tiền theo **token đầu vào** (prompt) và **token đầu ra** (câu trả lời). Token đầu ra thường đắt hơn, vì phải sinh lần lượt từng cái.
- Giới hạn độ dài (context window) cũng đo bằng token.

**Trong project:** prompt gồm luật, 4 chunk và câu hỏi, khoảng 600–800 token. Chạy local bằng Ollama thì không mất tiền, nhưng prompt càng dài thì trả lời càng chậm.

### 2. Context window là gì? Đầu vào dài quá thì sao?

**Context window** là số token tối đa mà model "nhìn thấy" trong một lần gọi, tính **cả đầu vào lẫn đầu ra**. Đây giống như bộ nhớ ngắn hạn: ngoài cửa sổ này, model không biết gì.

**Khi đầu vào quá dài:**
- Gọi API thường **bị báo lỗi**, hoặc phần đầu prompt **bị cắt bớt** mà không báo (Ollama có thể cắt phần đầu khi vượt giới hạn context đang cấu hình). Phần bị cắt có thể chính là system prompt hoặc thông tin quan trọng.
- Kể cả khi vẫn vừa, prompt rất dài làm **chậm và tốn hơn**, và model **dễ bỏ sót thông tin nằm giữa** (hiện tượng *lost in the middle*).

**Trong project:** đây là lý do không nhét cả 5 PDF (hàng chục nghìn token) vào prompt, mà chỉ đưa 4 chunk liên quan.

### 3. Temperature ảnh hưởng thế nào?

Khi sinh mỗi token, model tính **xác suất** cho mọi token có thể xuất hiện tiếp theo. **Temperature** điều chỉnh cách chọn:
- **Temperature = 0:** gần như luôn chọn token có xác suất cao nhất. Câu trả lời **ổn định, lặp lại được**, ít "sáng tạo". Hợp với trả lời theo tài liệu, trích xuất dữ liệu, code.
- **Temperature cao (0,8–1 trở lên):** phân phối xác suất "phẳng" hơn, token ít khả năng cũng có cơ hội được chọn. Câu trả lời **đa dạng, sáng tạo hơn** nhưng **dễ lạc đề và dễ bịa hơn**. Hợp với viết sáng tạo, brainstorm.

**Trong project:** `llm.py` đặt `temperature: 0`, vì RAG cần trả lời đúng theo tài liệu và kết quả test phải lặp lại được.

### 4. Hallucination là gì, vì sao xảy ra?

**Hallucination** (ảo giác) là khi model đưa ra thông tin **nghe rất hợp lý nhưng sai** hoặc không có thật: bịa số liệu, bịa tên người, bịa trích dẫn.

**Vì sao xảy ra:**
- LLM được huấn luyện để **sinh ra văn bản có khả năng cao nhất**, chứ không phải để **kiểm tra sự thật**. Nó không có cơ chế "tra cứu" hay "biết mình không biết".
- Kiến thức trong model bị **nén, không đầy đủ và có thể lỗi thời**. Khi gặp câu hỏi ngoài vùng hiểu biết, nó vẫn sinh ra câu trả lời "trông giống đúng".
- Prompt mơ hồ, hoặc temperature cao, làm tăng khả năng bịa.

**Cách giảm:** đưa tài liệu nguồn vào prompt (chính là RAG), yêu cầu trích nguồn, cho phép và khuyến khích trả lời "không biết", dùng temperature thấp, rồi kiểm tra lại.

**Trong project:** 2 câu hỏi `not_in_docs` (tên CEO, giá máy lọc nước) dùng để kiểm tra hệ thống có bịa hay không.

### 5. System prompt khác user prompt thế nào?

| | System prompt | User prompt |
|---|---|---|
| Ai viết | Nhà phát triển ứng dụng | Người dùng cuối |
| Nội dung | Vai trò, luật, phong cách, giới hạn: những gì **luôn áp dụng** | Câu hỏi hoặc yêu cầu **cụ thể từng lượt** |
| Thay đổi | Cố định cho cả ứng dụng | Thay đổi mỗi lần hỏi |
| Mức ưu tiên | Model được huấn luyện để coi trọng hơn | Thực hiện trong khuôn khổ của system prompt |

**Trong project:** `SYSTEM_PROMPT` trong `query.py` chứa luật (chỉ dùng context, trích nguồn [1], nói "không biết", trả lời đúng ngôn ngữ câu hỏi). User prompt chứa 4 chunk và câu hỏi.

---

## Phần 2: Hiểu RAG (Thứ 4)

### 6. Vì sao không nhét hết tài liệu vào prompt?

1. **Không vừa context window:** bộ tài liệu thật (hàng trăm trang) vượt xa giới hạn token của model.
2. **Chậm và tốn kém:** mỗi câu hỏi phải gửi lại toàn bộ tài liệu, tốn token và thời gian ở mọi lượt.
3. **Kém chính xác hơn:** prompt càng dài, model càng dễ bỏ sót chi tiết (lost in the middle) và bị nhiễu bởi nội dung không liên quan.
4. **Khó trích nguồn:** khi chỉ đưa vài đoạn có đánh số, model dễ chỉ ra câu trả lời lấy từ đâu.

**RAG** giải quyết bằng cách **tìm trước những đoạn liên quan**, rồi chỉ đưa những đoạn đó vào prompt.

### 7. Embedding là gì? Vì sao câu cùng nghĩa có vector gần nhau?

**Embedding** là việc biến một đoạn văn bản thành **một vector**, tức một danh sách số (ví dụ 1024 số với bge-m3), sao cho vector đó **thể hiện ý nghĩa** của đoạn văn.

**Vì sao câu cùng nghĩa có vector gần nhau:** model embedding được huấn luyện trên rất nhiều **cặp câu**. Nó được "thưởng" khi đặt các câu cùng nghĩa ở gần nhau và các câu khác nghĩa ở xa nhau (*contrastive learning*). Sau quá trình đó, mỗi chiều của vector mã hóa một khía cạnh ý nghĩa nào đó. Vì vậy "refund policy" và "làm sao để được hoàn tiền" nằm gần nhau **dù không có từ nào giống nhau**, và bge-m3 còn đặt được câu tiếng Việt gần câu tiếng Anh cùng nghĩa.

**Trong project:** `embed_store.py` tạo embedding cho từng chunk; `query.py` tạo embedding cho câu hỏi bằng **cùng một model**. Bắt buộc phải dùng cùng model, vì vector của các model khác nhau không so sánh được với nhau.

### 8. Cosine similarity dùng để làm gì?

**Cosine similarity** đo **độ giống nhau về hướng** giữa hai vector:

```
cos(A, B) = (A · B) / (|A| × |B|)
```

- Giá trị từ −1 đến 1. Gần **1** nghĩa là cùng hướng (rất giống nghĩa), gần **0** là không liên quan.
- Chỉ xét **hướng**, không xét độ dài vector, nên không bị ảnh hưởng bởi độ dài đoạn văn.
- Dùng để **xếp hạng** chunk nào gần với câu hỏi nhất.

**Trong project:** collection Chroma được tạo với `"hnsw:space": "cosine"`. Chroma trả về **cosine distance = 1 − cosine similarity**, nên **distance càng nhỏ thì càng liên quan** (cột distance khi chạy `query.py -v`).

### 9. Vì sao phải chunking? Đoạn quá dài hoặc quá ngắn thì sao?

**Vì sao phải chunk:**
- Một embedding chỉ thể hiện được **ý chính** của đoạn văn. Nhồi cả tài liệu vào một vector thì các chi tiết bị "pha loãng", không tìm chính xác được.
- Chỉ những đoạn **nhỏ và liên quan** mới được đưa vào prompt (xem câu 6).
- Mỗi chunk có metadata (file, trang), nên **trích được nguồn**.

| | Chunk quá **dài** | Chunk quá **ngắn** |
|---|---|---|
| Embedding | Lẫn nhiều chủ đề, nghĩa bị pha loãng, khớp kém với câu hỏi cụ thể | Rõ nghĩa nhưng **thiếu ngữ cảnh** (ví dụ "this increases to 15 days": cái gì tăng?) |
| Prompt | Tốn token, nhiều nội dung không liên quan gây nhiễu | Phải lấy nhiều chunk mới đủ thông tin |
| Rủi ro | Model bỏ sót chi tiết | Câu bị cắt vụn, câu hỏi cần nhiều ý dễ bị thiếu |

**Overlap** (lặp lại một phần cuối của chunk trước) giúp giảm việc câu bị cắt ngang ở ranh giới chunk.

**Trong project:** chunk 500 ký tự, overlap 50, chia theo từng trang (`ingest.py`). Ảnh hưởng của chunk size được đo bằng `evaluate.py`.

### 10. Vector DB khác DB thường ở điểm nào?

| | DB thường (MySQL, PostgreSQL…) | Vector DB (Chroma, FAISS, Pinecone…) |
|---|---|---|
| Lưu gì | Hàng, cột: số, chữ, ngày | Vector + văn bản gốc + metadata |
| Tìm kiếm | **Khớp chính xác** hoặc điều kiện: `WHERE status = 'done'`, `LIKE '%refund%'` | **Tìm gần đúng theo nghĩa**: "k vector gần nhất với vector này" |
| Kết quả | Đúng hoặc sai (khớp hay không) | Được **xếp hạng** theo độ gần (distance hoặc score) |
| Chỉ mục | B-tree, hash | ANN (Approximate Nearest Neighbor), ví dụ **HNSW**, để tìm nhanh trong hàng triệu vector |
| Đánh đổi | Chính xác tuyệt đối | Đổi một chút độ chính xác lấy tốc độ (gần đúng) |

Vector DB vẫn hỗ trợ **lọc theo metadata** (ví dụ chỉ tìm trong file X). Ngược lại, nhiều DB thường giờ cũng có thêm tính năng vector (ví dụ PostgreSQL + pgvector).

### 11. Top-k trong retrieval là gì?

**Top-k** là số chunk **gần nhất** (distance nhỏ nhất) mà bước truy xuất lấy ra để đưa vào prompt.
- **k nhỏ** (1–2): prompt gọn, ít nhiễu, nhưng dễ **thiếu thông tin**, nhất là với câu hỏi cần nhiều đoạn.
- **k lớn** (8 trở lên): ít bỏ sót hơn, nhưng prompt dài, **nhiễu**, chậm hơn, và model có thể bị lạc bởi đoạn không liên quan.
- Vector DB **luôn trả đủ k kết quả**, kể cả khi không cái nào liên quan. Có thể thêm **ngưỡng distance** để bỏ những chunk quá xa.

**Trong project:** `TOP_K = 4` trong `config.py`. Có thể thử `python evaluate.py --top-k 2` và `--top-k 8` để so sánh.
