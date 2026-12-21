# Nhật ký thí nghiệm phần trả lời (ngày 5–6)

Tạo bởi `run_experiments.py` từ `results/experiments_answer.csv` (dòng mới nhất của mỗi thí nghiệm), xếp theo tỷ lệ đúng của giám khảo → đúng theo từ khoá → nhanh hơn. Số trong ngoặc: chênh lệch so với baseline. Tỷ lệ là trung bình của các lần lặp; 'dao động' = cao nhất − thấp nhất.

| # | Thí nghiệm | Thay đổi | Lặp | Đúng (từ khoá) | Dao động | Judge correct | Judge faithful | Ngôn ngữ (code) | Ngôn ngữ (LLM) | Multi đúng | Multi recall@k | MRR | s/câu | Câu sai |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | language_guard | language_guard=on [ids 1 3 6 7 8 18 19 21] | 1 | 0.625 (+0.125) | 0.0 | 1.000 (+0.500) | 0.875 (-0.125) | 1.000 (+0.625) | - | 0.500 (+0.167) | 0.833 (+0.000) | 0.875 (+0.000) | 12.1 (-23.210) | 6 19 21 |
| 2 | test_combined | questions=eval/test.jsonl, rerank=True, prompt_version=v5, language_guard=on | 2 | 0.800 (+0.200) | 0.0 | 0.900 (+0.050) | 0.950 (+0.000) | 1.000 (+0.200) | - | 1.000 (+0.500) | 1.000 (+0.000) | 0.938 (+0.271) | 25.4 (+10.700) | 103 108 |
| 3 | prompt_v5 | prompt_version=v5 [ids 1 3 6 7 8 18 19 21] | 1 | 0.625 (+0.125) | 0.0 | 0.875 (+0.375) | 0.875 (-0.125) | 1.000 (+0.625) | - | 0.500 (+0.167) | 0.833 (+0.000) | 0.875 (+0.000) | 23.3 (-11.930) | 6 19 21 |
| 4 | rerank | rerank=True [ids 1 3 6 7 8 18 19 21] | 1 | 0.625 (+0.125) | 0.0 | 0.875 (+0.375) | 0.750 (-0.250) | 0.375 (+0.000) | - | 0.500 (+0.167) | 0.917 (+0.084) | 1.000 (+0.125) | 27.3 (-7.950) | 18 19 21 |
| 5 | decompose | decompose=True [ids 1 3 6 7 8 18 19 21] | 1 | 0.375 (-0.125) | 0.0 | 0.875 (+0.375) | 0.500 (-0.500) | 0.375 (+0.000) | - | 0.167 (-0.166) | 0.750 (-0.083) | 0.875 (+0.000) | 22.4 (-12.860) | 6 7 18 19 21 |
| 6 | test_baseline | questions=eval/test.jsonl | 2 | 0.600 | 0.0 | 0.850 | 0.950 | 0.800 | - | 0.500 | 1.000 | 0.667 | 14.7 | 102 103 104 108 |
| 7 | combined | rerank=True, prompt_version=v5, language_guard=on [ids 1 3 6 7 8 18 19 21] | 2 | 0.750 (+0.250) | 0.0 | 0.688 (+0.188) | 1.000 (+0.000) | 1.000 (+0.625) | - | 0.667 (+0.334) | 0.917 (+0.084) | 1.000 (+0.125) | 27.9 (-7.345) | 19 21 |
| 8 | baseline | (baseline) [ids 1 3 6 7 8 18 19 21] | 1 | 0.500 | 0.0 | 0.500 | 1.000 | 0.375 | - | 0.333 | 0.833 | 0.875 | 35.3 | 6 18 19 21 |
| 9 | hybrid | retrieval=hybrid [ids 1 3 6 7 8 18 19 21] | 1 | 0.375 (-0.125) | 0.0 | 0.500 (+0.000) | 0.625 (-0.375) | 0.375 (+0.000) | - | 0.167 (-0.166) | 0.833 (+0.000) | 1.000 (+0.125) | 18.9 (-16.360) | 6 7 18 19 21 |

## Giả thuyết (ghi trước khi chạy)

- **language_guard**: Code ghi ngôn ngữ cần trả lời + hỏi lại khi sai ngôn ngữ -> Ngôn ngữ = 1.000; tỷ lệ đúng giữ nguyên; chậm hơn vài giây ở câu phải hỏi lại.
- **test_combined**: Nếu cải tiến là thật (không học tủ bộ dev), combined cũng tốt hơn baseline trên bộ test.
- **prompt_v5**: Quy tắc 'trả lời mọi phần có trong tài liệu, chỉ nói thiếu sau khi đọc hết các đoạn' -> câu 6 trả lời được phần '2 times' thay vì 'không biết', bớt câu 'tài liệu không đề cập' sai (7, 8, 19 tuần 2) -> judge faithful tăng; not_in_docs giữ 3/3.
- **rerank**: Ngày 4: rerank cho MRR 0.861 -> 1.000 trên truy xuất. Câu trả lời đúng hơn ở câu đoạn đúng trước đây đứng sau (19); chậm thêm khoảng 12 s/câu.
- **decompose**: Tách câu multi thành câu con và tìm riêng -> câu 21 lấy được đoạn FTC, multi recall@k tăng; câu direct gần như không đổi (LLM trả về 1 câu con); thêm 1 lần gọi LLM mỗi câu (+3–6 s).
- **test_baseline**: Bộ test chưa dùng để chỉnh: điểm có thể thấp hơn bộ dev.
- **combined**: Gộp 3 thay đổi 'Giữ' của ngày 5 (language_guard, prompt_v5, rerank; decompose và hybrid 'Không giữ'): ngôn ngữ 1.000 nhờ guard/v5, câu 6 đúng nhờ rerank (lấy được đoạn 15,000 THB); câu 21 vẫn sai vì không có đoạn FTC; tỷ lệ đúng >= từng thay đổi riêng, nhưng phải đo lại vì v5 và guard cùng sửa lỗi ngôn ngữ.
- **baseline**: Lặp lại số baseline ngày 1 trên bộ dev (prompt v2): câu sai 6, 19, 21; có thể có câu trả lời sai ngôn ngữ hoặc lẫn tiếng Trung.
- **hybrid**: Ngày 4: hybrid cho MRR 0.944, gần như không tốn thêm thời gian. Nếu câu trả lời tốt gần bằng rerank thì là lựa chọn rẻ hơn.
