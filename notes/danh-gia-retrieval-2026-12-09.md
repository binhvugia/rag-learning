# Đo phần truy xuất (retrieval) – 09/12/2026

Cài đặt: chunk_size 500, overlap 50, top_k 4, embedding bge-m3, index `eval_db/` (giống `evaluate.py`).
Lệnh: `python eval_retrieval.py` → chi tiết từng câu trong `results/results_retrieval_cs500_ov50_k4.csv` (file cũ ngày 09/12: `results/retrieval_cs500_ov50_k4.csv`).
Bộ câu hỏi: `eval/questions.jsonl`, 21 câu: 18 câu có nguồn + 3 câu not_in_docs (9, 10, 20). Số mục 1 cập nhật ngày 14/12 theo lần chạy `runs/2026-12-14_09-35-46` (đã có câu 21 và trang thay thế `alt` cho câu 14, 15, 17, 21).

## 1. Điểm baseline (dán vào "Bảng điểm baseline", cột truy xuất)

| hit@1 | hit@4 | MRR | precision@4 | recall@4 |
|---|---|---|---|---|
| 0.611 | 0.944 | 0.769 | 0.444 | 0.944 |

Bản cũ ngày 09/12 (17 câu, chưa có `alt`): hit@1 0.647, hit@4 0.882, MRR 0.765, precision@4 0.426, recall@4 0.882.

- 11/18 câu có chunk đúng đứng đầu; 17/18 câu có chunk đúng trong top-4.
- Chunk đúng đứng thứ 2 ở các câu 3, 5, 11, 14, 17; thứ 3 ở câu 15.
- Câu 3 và 11: chunk hạng 1 (trang 2) cũng chứa đáp án nhưng nhãn chỉ ghi một trang, nên bị tính trượt ở hit@1. Câu 15: chunk hạng 1 là `nist_sp1299_csf_overview.pdf` trang 2, cũng liệt kê đủ 6 Function. hit@1 thực tế cao hơn 0.611; đề xuất thêm `alt` đã ghi vào sheet "Sửa nhãn bộ dev", chờ duyệt.
- **Câu 21 trượt (không có chunk đúng trong top-4):** câu hỏi cần cả NIST (Function RESPOND) và FTC (thông báo cho ai sau sự cố). Cả 4 chunk đều là tài liệu NIST (`nist_sp1299_csf_overview` trang 2, `nist_csf_2_0` trang 10, 7, 2), không có đoạn nào của `ftc_data_breach_response.pdf`. Với k = 8 cũng vậy. Nguyên nhân: phần NIST của câu hỏi giống các chunk NIST hơn, nên một nhóm tài liệu chiếm hết top-k; tăng k không giải quyết được. Hướng sửa (để thử ở tuần 3): giới hạn số chunk mỗi file trong top-k, MMR, hoặc thêm tìm theo từ khóa (BM25) cho tên riêng như "FTC". Chi tiết: `notes/phan-tich-loi-baseline.md`.
- precision@4 thấp là bình thường: mỗi câu thường chỉ có 1–2 trang nguồn, các chunk còn lại trong top-4 là nhiễu.

## 2. Kiểm tra code bằng tính tay (MRR)

| Câu | Vị trí chunk đúng đầu tiên | RR tính tay | RR trong CSV |
|---|---|---|---|
| 1 | 1 | 1 | 1.000 |
| 3 | 2 | 1/2 = 0.5 | 0.500 |
| 14 | không có trong top-4 | 0 | 0.000 |

MRR của 3 câu = (1 + 0.5 + 0) / 3 = 0.5.
MRR cả bộ: 11 câu RR = 1, 4 câu RR = 0.5, 2 câu RR = 0 → (11 + 2 + 0) / 17 = 0.765, khớp với script.

## 3. Hai câu bị trượt: lỗi nhãn, không phải lỗi retrieval

**Câu 14** – Retriever của RAG (Lewis 2020)? Nhãn: lewis2020_rag.pdf trang 3.
Top-4 lấy về: p5_c8, p2_c3, p9_c6, p7_c7.
- p5_c8 (hạng 1): "RAG's retriever is initialized using DPR's retriever" → có đáp án.
- p2_c3 (hạng 2): "The retriever (Dense Passage Retriever [26], henceforth DPR)" → có đáp án, rõ nhất.
- LLM vẫn trả lời đúng "DPR" (nhưng bằng tiếng Trung – xem mục 5).

**Câu 15** – 6 Core Functions của NIST CSF 2.0? Nhãn: nist_csf_2_0.pdf trang 8.
Top-4 lấy về: nist_sp1299_csf_overview p2_c1, nist_csf_2_0 p6_c0, p9_c0, p5_c0.
- nist_sp1299_csf_overview p2_c1 (hạng 1): "organized by six Functions — Govern, Identify, Protect, Detect, Respond, and Recover" → có đủ đáp án, nhưng nằm ở file khác.
- Trong nist_csf_2_0.pdf, 6 Functions trải trên trang 8 và 9, nên chỉ nhãn trang 8 là quá hẹp.

Kết luận: đáp án xuất hiện ở nhiều trang/nhiều file, nhưng nhãn chỉ ghi một trang. Nếu chấp nhận các trang trên, cả 17/17 câu đều tìm được đoạn đúng trong top-4.

Cần sửa: định dạng `sources` hiện chỉ có nghĩa "cần TẤT CẢ các trang này" (dùng cho câu multi). Chưa có cách ghi "trang nào trong số này cũng được". Nếu thêm trang vào `sources` của câu 14/15 thì `evaluate.py` sẽ đòi tìm đủ mọi trang → full@4 bị tính sai. Cần thêm một trường riêng cho các nguồn thay thế (ví dụ `alt_sources`) trước khi sửa nhãn.

## 4. Khoảng cách top-1: dùng ngưỡng để trả lời "không biết" được không?

Cosine distance của chunk hạng 1 (càng nhỏ càng giống):

| Nhóm | Câu | Khoảng cách top-1 |
|---|---|---|
| Có đáp án (17) | 19, 16, 11, 15, 5, 12, 3, 17, 1, 2, 13 | 0.227 – 0.337 |
| | 4, 8, 18, 14, 6, 7 | 0.371 – 0.465 |
| not_in_docs (3) | 10 | 0.341 |
| | 9 | 0.379 |
| | 20 | 0.467 |

- Muốn chặn cả 3 câu not_in_docs, ngưỡng phải ≤ 0.341 → chặn nhầm 6/17 câu có đáp án (4, 6, 7, 8, 14, 18).
- Muốn không chặn nhầm câu nào có đáp án, ngưỡng phải > 0.465 → chỉ chặn được câu 20, bỏ lọt câu 9 và 10.

Kết luận: hai nhóm chồng lấn, **không dùng được một ngưỡng distance cố định** để trả lời "không biết". Việc nhận ra câu không có trong tài liệu phải dựa vào prompt + LLM (prompt_v2).
Lưu ý: kết luận dựa trên 3 câu not_in_docs, quá ít để chắc chắn; nên thêm câu loại này vào bộ test.

## 5. Việc nên làm tiếp

1. Thêm trường nguồn thay thế (`alt_sources`) cho câu 14, 15, sửa `eval_retrieval.py` và `evaluate.py` để đọc trường này, rồi chạy lại.
2. Câu 14 được trả lời bằng tiếng Trung dù câu hỏi tiếng Anh → lỗi phần sinh câu trả lời (qwen2.5:7b), nên ghi vào phần đánh giá generation và thêm yêu cầu "trả lời bằng ngôn ngữ của câu hỏi" vào prompt phiên bản mới.
3. Thêm 5–10 câu not_in_docs để kết luận ở mục 4 chắc chắn hơn.
