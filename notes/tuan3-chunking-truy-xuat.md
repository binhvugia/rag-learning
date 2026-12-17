# Tuần 3 – Ngày 3 (chunking) và ngày 4 (truy xuất: top_k, hybrid, rerank)

Bộ câu hỏi: `eval/dev.jsonl`, 21 câu, 18 câu có nguồn được chấm (3 câu not_in_docs: 9, 10, 20).
**Lưu ý khi đọc mọi bảng:** chỉ có 18 câu, nên **1 câu = 0.056** ở hit@1 / hit@k. Chênh lệch nhỏ hơn hoặc bằng một câu là nhiễu, không phải kết luận.

## 1. Đã làm gì

### Ngày 3 – chunking

| Việc | File |
|---|---|
| `chunk_recursive()`: cắt ở ranh giới mạnh nhất có thể (dòng trống → cuối câu `. ! ?` → xuống dòng → `; :` → dấu phẩy → giữa 2 từ → cắt cứng), rồi ghép các mẩu lại cho tới `chunk_size`; overlap lấy khoảng `overlap` ký tự cuối chunk trước, bắt đầu ở đầu một từ | `ingest.py` |
| Cuối câu đứng **trước** xuống dòng: trong text của pypdf, xuống dòng đơn chỉ là chỗ PDF ngắt dòng, không phải hết ý. Bản thử đầu (xuống dòng trước) chỉ có 25% chunk kết thúc ở cuối câu; bản hiện tại 79% (fixed: 11%) | `ingest.py` (`SEPARATORS`) |
| Tham số mới `chunker: fixed / recursive` (mặc định `fixed`, file cấu hình cũ vẫn chạy). `--chunker` cho `evaluate.py`, `eval_retrieval.py`, `run_eval.py`. Index eval của recursive có tên riêng (`cs500-ov50-bge-m3-recursive`); index fixed giữ tên cũ nên các index đã tạo được dùng lại | `config.py`, `config.yaml`, `evaluate.py`, `eval_retrieval.py`, `run_eval.py`, `embed_store.py`, `query.py` |
| `experiments.yaml`: 9 thí nghiệm, mỗi thí nghiệm = baseline + một thay đổi, có giả thuyết ghi trước khi chạy | `experiments.yaml` |
| `run_experiments.py` viết lại: đọc `experiments.yaml`, chạy `eval_retrieval.py` trên bộ dev, mỗi thí nghiệm thêm một dòng vào `results/experiments.csv`; tạo `results/experiments.md` (xếp hạng, chênh lệch so với baseline, lệnh chạy full cho cấu hình tốt nhất). Bản tuần 1 nằm trong git history | `run_experiments.py` |
| `eval_retrieval.py` ghi thêm số chunk và độ dài chunk trung bình vào `summary.json`; file kết quả của bộ dev có đuôi `_dev` để không ghi đè file của golden set | `eval_retrieval.py` |

Kiểm tra: với `chunker: fixed`, chunk cắt ra **giống hệt** index `eval_db/cs500-ov50-bge-m3` hiện có (974 chunk, cùng `chunk_id`, 0 khác biệt về text), tức là baseline không bị thay đổi.

### Ngày 4 – truy xuất

| Việc | File |
|---|---|
| `bm25_search()`: BM25Okapi của `rank_bm25` (k1 = 1.5, b = 0.75), tách từ bằng `\w+` chữ thường (giữ dấu tiếng Việt) | `retrievers.py` |
| `hybrid_search()`: top-20 vector + top-20 BM25, gộp bằng RRF (k = 60). Dùng RRF vì điểm BM25 (0–20+) và cosine distance (0–1) khác thang đo; RRF chỉ dùng thứ hạng | `retrievers.py` |
| `Reranker`: CrossEncoder của sentence-transformers, mặc định `BAAI/bge-reranker-v2-m3`. Chọn v2-m3 thay vì base vì bộ dev có 4 câu tiếng Việt (3, 13, 17, 20), mà bge-reranker-base chỉ học tiếng Anh và tiếng Trung. Máy yếu: `--reranker BAAI/bge-reranker-base` | `retrievers.py` |
| `compare_retrieval.py`: (A) top_k 2/4/6/8 kèm precision@k và độ dài context; (B) 5 cách vector / bm25 / hybrid / vector+rerank / hybrid+rerank ở k = 4, kèm ms mỗi câu; (C) hạng chunk đúng của từng câu, câu nào được sửa / bị làm hỏng so với vector; (D) điểm top-1 của câu có đáp án so với câu not_in_docs | `compare_retrieval.py` |
| `requirements.txt`: thêm `rank-bm25`, `sentence-transformers` | `requirements.txt` |

## 2. Cách chạy (Windows, trong thư mục project, Ollama đang chạy)

```bash
venv\Scripts\activate
pip install rank-bm25 sentence-transformers

python run_experiments.py              # ngày 3: 9 thí nghiệm. 7 index mới (~6.700 chunk) -> khoảng 1 giờ trên CPU
python compare_retrieval.py --best     # ngày 4: dùng cấu hình chunk tốt nhất của ngày 3. Lần đầu tải reranker ~2.3 GB
```

Bị dừng giữa chừng: `python run_experiments.py --skip-done` chạy tiếp các thí nghiệm chưa có trong `results/experiments.csv`.
Ngày 3 bước 6 (chạy full có giám khảo cho cấu hình tốt nhất): lệnh in sẵn ở cuối `results/experiments.md`, dạng
`python run_eval.py --chunker ... --chunk-size ... --overlap ... --top-k 4 --questions eval/dev.jsonl`.

Kết quả sẽ nằm ở:
- `results/experiments.md`: nhật ký thí nghiệm (≥ 8 dòng), xếp hạng, cấu hình tốt nhất kèm lý do (MRR → hit@k → hit@1 → context ngắn hơn).
- `results/retrieval_methods_<cấu hình>_dev.md`: bảng so sánh 5 cách truy xuất + top_k + từng câu.

## 3. Kết quả đã đo được: BM25 trên 9 cách chia (không cần Ollama)

BM25 không dùng embedding nên đo được ngay. Chunk được cắt bằng đúng code và pypdf 7.2.0 như trong venv (đã kiểm tra khớp với index eval). k = 4, bộ dev, 18 câu.

| Thí nghiệm | Số chunk | Độ dài TB | hit@1 | hit@4 | MRR | recall@4 | Câu trượt | Thiếu nguồn |
|---|---|---|---|---|---|---|---|---|
| baseline (fixed 500/50) | 974 | 444 | 0.778 | 0.944 | 0.833 | 0.833 | 3 | 6 18 19 21 |
| size300 (fixed 300/30) | 1553 | 280 | 0.722 | 1.000 | 0.838 | 0.917 | - | 6 18 21 |
| size800 (fixed 800/80) | 649 | 661 | 0.778 | 0.889 | 0.810 | 0.833 | 14 21 | 6 18 |
| size1200 (fixed 1200/120) | 459 | 922 | 0.667 | 0.944 | 0.778 | 0.861 | 3 | 18 19 21 |
| overlap0 (fixed 500/0) | 915 | 432 | 0.778 | 0.944 | 0.833 | 0.833 | 14 | 6 18 19 21 |
| overlap100 (fixed 500/100) | 1056 | 453 | 0.778 | 0.944 | 0.843 | 0.833 | 14 | 6 18 19 21 |
| recursive500 | 1098 | 396 | 0.667 | 0.944 | 0.796 | 0.861 | 14 | 6 18 21 |
| recursive300 | 1880 | 232 | 0.667 | 0.944 | 0.769 | 0.861 | 12 | 6 18 21 |
| recursive800 | 691 | 622 | 0.778 | 1.000 | 0.852 | 0.917 | - | 6 18 21 |

Nhận xét (chỉ về BM25, chưa phải kết luận chọn cấu hình):

1. **BM25 ngang vector ở hit@1 nhưng kém ở recall (baseline 500/50, bộ dev):** BM25 hit@1 0.778 / hit@4 0.944 / MRR 0.833 / recall@4 0.833; vector (`run_experiments.py`, 16/12) hit@1 0.778 / hit@4 0.944 / MRR 0.861 / recall@4 0.944. (Số vector 0.611 trong README là của golden set, ít trang `alt` hơn, không so trực tiếp được.) Câu hỏi chứa tên riêng và từ khóa chính xác (AquaPure X200, FMLA, Raspberry Pi 5, RFC 1918) nên BM25 đứng đầu tốt; nhưng với câu multi BM25 thường chỉ tìm được một trong hai nguồn (thiếu nguồn ở 6, 18, 19, 21). Hai cách sai ở những câu khác nhau, đó là lý do thử hybrid.
2. **Câu 21 (NIST + FTC): BM25 cũng không cứu được.** Top-4 BM25 ở baseline toàn chunk NIST (`nist_csf_2_0_p27_c0`, 3 chunk `nist_sp1299_csf_overview`), không có FTC. Câu hỏi có chữ "FTC", nhưng 4 chunk của trang đáp án (`ftc_data_breach_response` trang 6) không chứa chữ "FTC" nào; chunk tốt nhất của trang đó chỉ đứng hạng 46 theo BM25. Câu hỏi có nhiều từ NIST hơn (NIST, CSF, Function, cybersecurity, incident) nên chunk NIST thắng. Vì hạng 46 nằm ngoài top-20 ứng viên, phần BM25 của hybrid cũng không mang được chunk này vào; chỉ còn hy vọng ở top-20 của vector rồi rerank.
3. **Recursive và fixed không khác nhau rõ ràng với BM25.** recursive500 thua baseline 2 câu ở hit@1 nhưng recall tốt hơn (câu 19 đủ 2 nguồn). recursive800 là dòng tốt nhất bảng (hit@4 1.0, MRR 0.852, recall 0.917), nhưng hơn baseline chỉ khoảng một câu ở mỗi chỉ số, nằm trong mức nhiễu.
4. **Overlap gần như không ảnh hưởng** (0 / 50 / 100 cho cùng hit@1, hit@4, recall; chỉ đổi câu 3 ↔ 14 ở hạng cuối).
5. **Câu 6 và 18 thiếu nguồn ở mọi cách chia:** hai nguồn nằm ở hai trang khác nhau, mỗi trang lại có từ khóa riêng. Đổi cách chia không sửa được, cần k lớn hơn hoặc hybrid.

## 4. Kết quả vector – ngày 3: chunking (chạy 16/12)

Bảng đầy đủ: `results/experiments.md` (9 dòng, xếp theo MRR → hit@k → hit@1 → context ngắn hơn), chi tiết từng dòng: `results/experiments.csv`.

| Thí nghiệm | Số chunk | Context | hit@1 | hit@4 | MRR | recall@4 | Câu trượt |
|---|---|---|---|---|---|---|---|
| **baseline (fixed 500/50)** | 974 | 1776 | 0.778 | 0.944 | **0.861** | **0.944** | 21 |
| overlap100 | 1056 | 1812 | 0.833 | 0.889 | 0.861 | 0.861 | 14 21 |
| size800 | 649 | 2644 | 0.778 | 1.000 | 0.856 | 0.944 | - |
| recursive300 | 1880 | 928 | 0.778 | 0.944 | 0.852 | 0.917 | 14 |
| recursive800 | 691 | 2488 | 0.778 | 0.944 | 0.852 | 0.917 | 21 |
| recursive500 | 1098 | 1584 | 0.778 | 0.889 | 0.833 | 0.861 | 14 21 |
| overlap0 | 915 | 1728 | 0.778 | 0.889 | 0.833 | 0.861 | 14 21 |
| size1200 | 459 | 3688 | 0.667 | 0.944 | 0.796 | 0.889 | 14 |
| size300 | 1553 | 1120 | 0.667 | 0.889 | 0.755 | 0.861 | 14 21 |

**Giả thuyết đúng / sai:**

| Thí nghiệm | Giả thuyết | Kết quả |
|---|---|---|
| baseline | Ra lại số tuần 2 (hit@1 ≈ 0.61, MRR ≈ 0.77) | **Sai số, nhưng không phải lỗi code:** số 0.61 / 0.77 là của golden set. Bộ dev có thêm trang `alt` cho câu 3, 11, 13, 15 nên hit@1 lên 0.778. Chunk giống hệt index cũ (đã kiểm tra) |
| size300 | hit@1 tăng nhẹ, recall câu multi giảm | **Sai một nửa:** recall giảm (0.861) như dự đoán, nhưng hit@1 cũng giảm (0.667): chunk 300 ký tự thiếu ngữ cảnh, vector kém chính xác hơn. Tệ nhất bảng |
| size800 | hit@4 giữ hoặc tăng, hit@1 có thể giảm | **Đúng một phần:** hit@4 = 1.0 (tìm được phần NIST của câu 21), hit@1 giữ nguyên; nhưng MRR, recall không hơn baseline và context dài hơn 49% |
| size1200 | hit@4 cao nhất, hit@1 / MRR giảm | **Đúng phần giảm** (hit@1 0.667, MRR 0.796), **sai phần tăng:** hit@4 không cao hơn baseline. Chunk to quá làm vector bị "pha loãng" |
| overlap0 | hit@k giảm nhẹ hoặc giữ | **Đúng:** mất câu 14 (giảm 1 câu) |
| overlap100 | MRR tăng nhẹ | **Sai:** MRR bằng baseline; hit@1 +1 câu nhưng hit@4 −1 câu (câu 14). Cả overlap 0 và 100 đều làm mất câu 14: câu này nằm sát ranh giới (baseline xếp hạng 2), đổi chỗ cắt là trượt. Nhiễu, không phải xu hướng |
| recursive500 | hit@1 và MRR tăng so với fixed 500/50 | **Sai:** hit@1 bằng, MRR giảm 0.028, mất câu 14. Cắt ở cuối câu không giúp gì với tài liệu này |
| recursive300 | MRR tăng so với size300 | **Đúng:** 0.852 so với 0.755 (+2 câu ở hit@1). Với chunk nhỏ, không cắt giữa câu có ích rõ |
| recursive800 | Bằng hoặc hơn size800 | **Sai:** kém hơn size800 một câu (câu 21) |

**Kết luận ngày 3: giữ fixed 500/50.** Không cách chia nào hơn baseline quá một câu ở chỉ số nào mà không tụt ở chỉ số khác; chỉ size300 và size1200 kém rõ (−2 câu ở hit@1). Chunking không phải chỗ nghẽn của hệ thống: baseline đã có hit@4 0.944, câu duy nhất trượt (21) là vấn đề tài liệu nào được chọn, không phải cắt chunk thế nào. Recursive chỉ đáng dùng khi chunk nhỏ (300).

**Bước 6 (chạy full có giám khảo):** cấu hình tốt nhất là baseline nên không cần chạy lại: lần chạy baseline trên bộ dev đã có (commit `0064dfb`, 14/12).

## 5. Kết quả vector – ngày 4: top_k, hybrid, rerank (chạy 16/12)

Chunk fixed 500/50, bộ dev. Bảng đầy đủ: `results/retrieval_methods_cs500_ov50_dev.md`, log `runs/2026-12-16_11-09-46/`.

### top_k (vector)

| k | hit@1 | hit@k | recall@k | MRR | precision@k | Context (ký tự) |
|---|---|---|---|---|---|---|
| 2 | 0.778 | 0.944 | 0.889 | 0.861 | 0.694 | 950 |
| **4** | 0.778 | 0.944 | 0.944 | 0.861 | 0.542 | 1882 |
| 6 | 0.778 | 1.000 | 0.972 | 0.872 | 0.463 | 2722 |
| 8 | 0.778 | 1.000 | 0.972 | 0.872 | 0.451 | 3631 |

k lớn hơn không phải "càng tốt": từ 6 lên 8 không thêm câu nào mà context dài thêm 33%. k = 6 thêm được câu 21 (phần NIST) với giá +45% context. Giữ k = 4 nếu có rerank (xem dưới); không có rerank thì k = 6 đáng thử.

### 5 cách truy xuất, k = 4

| Cách | hit@1 | hit@4 | recall@4 | MRR | precision@4 | Thời gian / câu (CPU) |
|---|---|---|---|---|---|---|
| vector | 0.778 | 0.944 | 0.944 | 0.861 | 0.542 | 2.1 s |
| bm25 | 0.778 | 0.944 | 0.833 | 0.833 | 0.417 | 0.004 s |
| hybrid (RRF) | 0.889 | 1.000 | 0.944 | 0.944 | 0.528 | 2.1 s |
| vector + rerank | **1.000** | **1.000** | 0.972 | **1.000** | 0.653 | 14.4 s |
| hybrid + rerank | **1.000** | **1.000** | 0.972 | **1.000** | 0.667 | 13.8 s |

(2.1 s của vector gần như toàn bộ là thời gian Ollama embed câu hỏi; tìm trong Chroma chỉ vài ms.)

**Câu nào được sửa / bị làm hỏng so với vector:**

- **BM25:** sửa 21 nhưng làm hỏng 3, 6, 18, 19 (trượt câu tiếng Việt 3; câu multi chỉ còn một nguồn). Không dùng một mình.
- **Hybrid:** sửa 21, chỉ hỏng câu 6 (mất nguồn thứ hai); câu 14, 17 lên hạng 1. Gần như miễn phí (+4 ms).
- **Vector + rerank, hybrid + rerank:** sửa 21, **không làm hỏng câu nào**; câu 5, 14, 17 lên hạng 1. Mọi câu có chunk đúng ở hạng 1. Hai cách cho kết quả giống hệt nhau: khi đã rerank, BM25 không thêm gì.
- **Câu 21 vẫn chưa xong ở mọi cách:** "sửa" nghĩa là tìm được phần NIST (trang 27, nằm trong `alt`). Trang FTC 6 **không có trong top-20 của cách nào** (vector: không có chunk FTC nào; BM25: một chunk FTC ở hạng 14 nhưng trang khác). Reranker chỉ sắp xếp lại ứng viên, nên không cứu được chunk không có trong danh sách. Cần cách khác: tách câu hỏi thành 2 câu con (NIST / FTC), hoặc giới hạn số chunk mỗi tài liệu trong top-k.

### Điểm reranker và câu not_in_docs

Điểm top-1 của reranker tách hai nhóm tốt hơn hẳn cosine distance:

- not_in_docs: 0.013, 0.032, 0.096.
- Có đáp án: 16/18 câu ≥ 0.46; thấp nhất là câu 6 (0.052) và câu 14 (0.460).
- Ngưỡng 0.1 chặn được cả 3 câu not_in_docs và chỉ chặn nhầm câu 6 (chunk hạng 1 của câu 6 chỉ có một nửa đáp án). Với distance, ngưỡng nào chặn đủ 3 câu cũng chặn nhầm 9/18 câu.
- Chỉ có 3 câu not_in_docs nên chưa đủ để đặt ngưỡng; cần thêm câu loại này trước khi dùng.

### Kết luận ngày 4

1. **Rerank là thay đổi có ích nhất tuần này:** MRR 0.861 → 1.000, không làm hỏng câu nào. Cái giá là thời gian: +12 s mỗi câu trên CPU (bge-reranker-v2-m3, 20 ứng viên).
2. **Dùng vector + rerank, không cần hybrid + rerank:** kết quả giống hệt, bớt một thành phần.
3. **Nếu 14 s/câu là quá chậm:** dùng hybrid (MRR 0.944, gần như không tốn thêm thời gian), hoặc thử rerank 10 ứng viên thay vì 20, hoặc `bge-reranker-base` (nhưng 4 câu tiếng Việt có thể kém đi: cần đo lại).
4. **Lưu ý về độ tin cậy:** 18 câu, nhãn theo trang, và điểm 1.000 trên bộ dev không có nghĩa là hoàn hảo. Phải xác nhận trên bộ test (`eval/test.jsonl`) trước khi đổi cấu hình mặc định.

## 6. Việc tiếp theo

- [ ] Đưa rerank vào `query.py` / `evaluate.py` (thêm `retrieval: vector | hybrid` và `rerank: true/false` vào `config.yaml`), rồi chạy `run_eval.py` có giám khảo để xem câu trả lời có tốt lên không (nhất là câu 6, 19, 21).
- [ ] Câu 21: thử tách câu hỏi thành câu con hoặc giới hạn số chunk mỗi tài liệu.
- [ ] Thêm 5–10 câu not_in_docs rồi thử ngưỡng điểm reranker để trả lời "không biết".
