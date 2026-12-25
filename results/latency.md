| Bước | p50 (giây) | Chậm nhất (giây) |
|---|---|---|
| Embedding câu hỏi (bge-m3) | 0.07 | 0.08 |
| Tìm kiếm trong Chroma | 0.00 | 0.00 |
| Rerank | tắt | tắt |
| LLM viết câu trả lời | 16.15 | 17.54 |
| **Tới chữ đầu tiên** (tính từ lúc gửi) | 9.87 | 14.27 |
| **Tổng** | 16.22 | 17.61 |

Đo ngày 25/12/2026 trên 5 câu, qwen2.5:7b, top_k 4, prompt v5; không tính câu đầu tiên. LLM chiếm 100% tổng thời gian.
