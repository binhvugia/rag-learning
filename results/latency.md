| Bước | p50 (giây) | Chậm nhất (giây) |
|---|---|---|
| Embedding câu hỏi (bge-m3) | 2.09 | 2.12 |
| Tìm kiếm trong Chroma | 0.00 | 0.01 |
| Rerank | tắt | tắt |
| LLM viết câu trả lời | 16.73 | 18.97 |
| **Tới chữ đầu tiên** (tính từ lúc gửi) | 12.20 | 17.67 |
| **Tổng** | 18.83 | 21.10 |

Đo ngày 25/12/2026 trên 5 câu, qwen2.5:7b, top_k 4, prompt v5; không tính câu đầu tiên. LLM chiếm 88% tổng thời gian.
