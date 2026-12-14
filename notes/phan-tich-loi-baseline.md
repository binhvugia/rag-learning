# Phân tích lỗi baseline và hướng cải thiện tuần 3

Baseline: chunk 500/50, top_k 4, bge-m3, qwen2.5:7b, temperature 0, prompt v4, bộ 21 câu `eval/questions.jsonl`.
Lần chạy: `runs/2026-12-10_10-46-45` (câu trả lời) và `runs/2026-12-09_17-14-17` (truy xuất).
Chạy lại toàn bộ bằng một lệnh: `python run_eval.py --repeat 3` (xem `report.md`).

## 1. Bảng điểm baseline

| Phần | Chỉ số | Giá trị |
|---|---|---|
| Truy xuất (18 câu có nguồn) | hit@1 / hit@4 / recall@4 / MRR / precision@4 | 0.611 / 0.944 / 0.944 / 0.769 / 0.444 |
| Trả lời, chấm từ khóa | Đúng | 18/21 (direct 12/12, multi 3/6, not_in_docs 3/3) |
| Trả lời, chấm tay | correct / faithful | 18/21 / 20/21 |
| Ngôn ngữ | Trả lời đúng ngôn ngữ câu hỏi | 21/21 (v2: 18/21, lẫn tiếng Trung ở câu 13, 14, 18) |

Ghi chú về bản chấm tay trong `eval/human_labels.csv`: Claude chấm thay theo đúng tiêu chí của giám khảo, mỗi dòng có ghi chú lý do; người làm project cần đọc lại và sửa nếu không đồng ý.

## 2. Các câu sai, nhóm theo nguyên nhân

| Nhóm nguyên nhân | Câu | Bằng chứng trong log |
|---|---|---|
| **Chunk cắt rời đáp án** | 19 | Điều kiện FMLA nằm rải ở `p4_c1` (12 tháng), `p4_c2` (1.250 giờ, 50 nhân viên trong 75 dặm). Hệ thống chỉ lấy `p4_c3` (đoạn cuối, nói về tiếp viên hàng không). Đúng trang 4 nên retrieval theo trang vẫn chấm "đúng" |
| **k nhỏ** | 6, 19 | Câu 6: đoạn có "15,000 THB" (`p2_c2`) chỉ xuất hiện ở hạng 5 khi k = 8. Câu 19: `p4_c0`, `p4_c1` xuất hiện ở hạng 5–6 khi k = 8 (nhưng `p4_c2` vẫn chưa có) |
| **Một tài liệu chiếm hết top-k** | 21 | Câu hỏi cần NIST và FTC. Cả 4 đoạn (và cả 8 đoạn khi k = 8) đều là NIST, không có đoạn FTC nào: tăng k không cứu được |
| **Prompt / model** | 6, 19 | Câu 6: đoạn [4] có "2 times ... on public holidays" nhưng prompt v4 trả lời "I don't know" (còn gắn thêm [1][2][3][4]). Câu 19: câu cuối nói tài liệu "không đề cập" trường hợp dưới 50 nhân viên, trong khi đoạn [1] có nói: lỗi faithful |
| **Sai từ khóa / cách chấm** (không làm sai điểm lần này, nhưng là rủi ro) | 2, 13 | Câu 13 chấm bằng từ khóa "8", câu trả lời nào có số 8 cũng qua. Câu 2 chỉ cần "leak", không kiểm tra ý "đã ngắt nước". Câu 14, 15 trước đây bị chấm trượt oan vì bộ câu hỏi chỉ ghi một trang (đã sửa bằng `alt`) |
| **Ngôn ngữ** (đã sửa) | 13, 14, 18 | Prompt v2 lẫn tiếng Trung. v3/v4 + kiểm tra và hỏi lại trong code: 21/21 |

Nhận xét chung: **mọi câu sai đều là câu tổng hợp (multi)**. Câu một ý trả lời đúng 12/12. Điểm yếu của hệ thống là lấy đủ các mảnh thông tin nằm ở nhiều đoạn hoặc nhiều tài liệu.

## 3. Ba hướng cải thiện cho tuần 3

Mỗi hướng ghi: làm gì, sửa câu nào, dự đoán chỉ số thay đổi thế nào. Mỗi lần chỉ đổi một thứ và đo lại bằng `run_eval.py`, so với baseline ở mục 1.

### Hướng 1: lấy thêm ngữ cảnh quanh đoạn tìm được (k lớn hơn hoặc nối đoạn liền kề)

- **Làm gì:** thử `top_k` 6 và 8; hoặc giữ k = 4 nhưng ghép thêm đoạn trước và sau của mỗi đoạn tìm được (chunk_id cố định nên tìm được `p4_c2` từ `p4_c3` dễ dàng).
- **Sửa câu:** 6 (lấy được `p2_c2`), 19 (lấy được `p4_c1`, `p4_c2`).
- **Bằng chứng đã có:** `eval_retrieval.py --top-k 8` cho hit@8 = 1.0, recall@8 = 0.972 (từ 0.944), nhưng precision giảm từ 0.444 xuống 0.361.
- **Dự đoán:** trả lời đúng 18 → 19–20/21; recall tăng; precision giảm; thời gian trả lời tăng khoảng 1.5–2 lần; cần theo dõi 3 câu not_in_docs (nhiều đoạn hơn dễ khiến model bịa).

### Hướng 2: đa dạng tài liệu trong top-k (giới hạn số đoạn mỗi file, MMR hoặc tìm kiếm lai BM25 + vector)

- **Làm gì:** không cho một file chiếm quá 2–3 chỗ trong top-k; hoặc dùng MMR (chọn đoạn vừa giống câu hỏi vừa khác các đoạn đã chọn); hoặc thêm tìm theo từ khóa (BM25) để câu có tên riêng như "FTC" tìm đúng tài liệu.
- **Sửa câu:** 21 (lấy được đoạn FTC trang 6).
- **Dự đoán:** hit@4 0.944 → 1.0, recall@4 0.944 → 1.0; trả lời đúng +1; có thể làm hit@1 / MRR của câu một tài liệu giảm nhẹ nếu giới hạn quá chặt: phải kiểm tra lại cả 21 câu.

### Hướng 3: prompt v5 cho câu trả lời một phần

- **Làm gì:** sửa ví dụ "không biết" trong v4 để model không dùng nó khi tài liệu có một phần đáp án; thêm ví dụ "trả lời phần có, nói rõ phần thiếu"; cấm gắn trích dẫn sau câu "không biết"; nhắc chỉ nói "tài liệu không đề cập" khi thật sự không có đoạn nào nói.
- **Sửa câu:** 6 (trả lời được "2 times" thay vì "không biết"), 19 (bỏ câu sai "tài liệu không đề cập").
- **Dự đoán:** faithful (chấm tay / giám khảo) 20/21 → 21/21; câu 6 vẫn có thể bị chấm sai ở tiêu chí correct nếu không làm hướng 1 (thiếu 15,000 THB), nhưng câu trả lời có ích hơn; not_in_docs phải giữ 3/3 và ngôn ngữ 21/21.

### Việc hỗ trợ (không phải hướng cải thiện hệ thống)

- Chấm truy xuất theo đoạn (chunk_id + từ khóa) thay vì theo trang, để thấy lỗi kiểu câu 19.
- Thêm câu tổng hợp và câu not_in_docs vào bộ test (hiện chỉ 6 và 3 câu), vì đây là nơi hệ thống sai.

## 4. Kết quả chạy baseline 3 lần (`run_eval.py --repeat 3 --judge-mode both`, 14/12)

Báo cáo đầy đủ: `results/report.md`, log `runs/2026-12-14_10-33-14`.

**Điểm tự động ổn định:** cả 3 lần đều trả lời đúng 18/21 (sai 6, 19, 21), ngôn ngữ 21/21, hit@1 0.611, hit@4 0.944, MRR 0.769, precision@4 0.444.

**Nhưng câu chữ không hoàn toàn giống nhau dù temperature 0:** lần 2 và lần 3 trả lời khác lần 1 ở câu 7, 8, 19 (lần 1 giống hệt lần chạy 10/12). Hai bản mới tự thêm một câu sai, mâu thuẫn với chính nó:
- Câu 7: *"The document does not specify the exact percentage [3]"* ngay sau khi nói 3%.
- Câu 8: *"The documents do not cover which Windows command shows the default gateway"* ngay sau khi nói ipconfig hiển thị default gateway.

Chấm từ khoá vẫn cho đúng, nên điểm 18/21 không thấy lỗi này. Đây thêm một bằng chứng cho hướng 3: quy tắc "nói phần tài liệu không đề cập" của prompt v4 làm model tự thêm câu "không đề cập" sai.

**Giám khảo LLM so với chấm tay.** Bản chấm tay làm trên câu trả lời của lần 1 (giống lần 10/12), nên chỉ lần 1 so sánh được hoàn toàn chính xác:

| Lần 1 | Zero-shot | Few-shot |
|---|---|---|
| Khớp chấm tay (correct) | 18/21 = 86% | 18/21 = 86% |
| Khớp chấm tay (faithful) | 19/21 = 90% | 19/21 = 90% |
| Lỗi JSON | 0 | 0 |
| Thời gian mỗi câu | 24.6 s | 27.2 s |

Few-shot **không khớp tốt hơn** zero-shot, chậm hơn và chấm khắt khe hơn (correct trung bình 0.778 so với 0.873). Điểm của giám khảo dao động giữa các lần (chênh 0.048–0.095), trong khi chấm từ khoá không dao động.

Các kiểu lỗi của giám khảo (đọc trường `reason`):
- **Đọc sai tài liệu:** câu 6, cả hai kiểu đều nói tài liệu không có thông tin, trong khi đoạn [4] có "2 times ... public holidays"; vì vậy chấm "không biết" là đúng.
- **Đọc sai câu trả lời:** câu 11, nói câu trả lời thiếu "Cortex-A76" dù câu trả lời có.
- **Lý do mâu thuẫn với điểm:** câu 21 zero-shot viết "không trả lời phần FTC" nhưng vẫn cho correct = 1.
- **Quá khắt khe vì đáp án mẫu dài:** câu 13 few-shot trừ điểm vì thiếu "dk = dv = 64", một chi tiết phụ trong đáp án mẫu. Nên rút gọn đáp án mẫu câu 13 thành "8 heads".

Kết luận: giám khảo qwen2.5:7b khớp với người khoảng 81–86%, đủ để theo dõi xu hướng nhưng chưa đủ để thay chấm tay. Hướng cải thiện giám khảo: dùng model lớn hơn hoặc khác họ model của hệ thống (`--model`), bắt điểm phải theo đúng lý do, và chấm tay lại câu 7, 8 cho các bản trả lời mới.
