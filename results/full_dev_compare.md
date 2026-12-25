# So sánh các cấu hình trên đủ 21 câu dev

Tạo bởi `compare_full_dev.py`. **Đúng** = chấm tay nếu có (`results/hand_grades_week4.csv`), không thì từ khoá và giám khảo cùng kết luận. **Dùng được** = đúng và đúng ngôn ngữ câu hỏi. Một câu = 0.048. Nhiều lần chạy thì ghi từng lần, cách nhau bằng dấu `/`.

| | Cấu hình | Từ khoá | Giám khảo | Đúng | Dùng được | Ngôn ngữ (code) | Ngôn ngữ (LLM) | hit@1 | MRR | recall@4 | s/câu | Chưa chấm |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| a | full_baseline | 17 / 17 | 18 / 17 | **18 / 18** | **10 / 10** | 11 / 11 | 0.857 | 0.778 | 0.861 | 0.944 | 18.5 / 22.7 | - |
| v5 | full_v5 | 17 | 19 | **18** | **17** | 20 | 0.952 | 0.778 | 0.861 | 0.944 | 22.8 | - |
| b | full_guard_v5 | 17 / 17 | 17 / 17 | **18 / 18** | **18 / 18** | 21 / 21 | 1.0 | 0.778 | 0.861 | 0.944 | 22.2 / 19.7 | - |
| c | full_combined | 18 / 18 | 18 / 18 | **19 / 19** | **19 / 19** | 21 / 21 | 1.0 | 1.0 | 1.0 | 0.972 | 36.4 / 33.4 | - |
| d | full_guard_v5_decompose2 | 16 / 16 | 19 / 19 | **17 / 17** | **17 / 17** | 21 / 21 | 1.0 | 0.778 | 0.861 | 0.944 | 33.0 / 30.4 | - |

## Câu được cứu và câu bị hỏng (lần chạy cuối, theo "dùng được")

| So sánh | Cứu | Hỏng | Chênh | direct (12) | not_in_docs (3) |
|---|---|---|---|---|---|
| b so với a | 1, 2, 8, 10, 11, 14, 15, 18 | - | +8 | 7 → 12 | 2 → 3 |
| c so với a | 1, 2, 6, 8, 10, 11, 14, 15, 18 | - | +9 | 7 → 12 | 2 → 3 |
| c so với b | 6 | - | +1 | 12 → 12 | 3 → 3 |
| d so với b | - | 7 | -1 | 12 → 12 | 3 → 3 |

## Hai lần chạy có giống nhau không

- **a**: 2 lần; câu trả lời khác chữ: -; chunk khác: -; giám khảo đổi ý: 18.
- **v5**: mới chạy 1 lần.
- **b**: 2 lần; câu trả lời khác chữ: 19; chunk khác: -; giám khảo đổi ý: -.
- **c**: 2 lần; câu trả lời khác chữ: 19; chunk khác: -; giám khảo đổi ý: -.
- **d**: 2 lần; câu trả lời khác chữ: 19; chunk khác: -; giám khảo đổi ý: -.

## Từng câu (lần chạy cuối)

| Câu | Loại | a | v5 | b | c | d |
|---|---|---|---|---|---|---|
| 1 | direct | ✓ (sai ngôn ngữ) | ✓ | ✓ | ✓ | ✓ |
| 2 | direct | ✓ (sai ngôn ngữ) | ✓ | ✓ | ✓ | ✓ |
| 3 | direct | ✓ | ✓ | ✓ | ✓ | ✓ |
| 4 | direct | ✓ | ✓ | ✓ | ✓ | ✓ |
| 5 | direct | ✓ | ✓ | ✓ | ✓ | ✓ |
| 6 | multi | ✗ | ✗ | ✗ | ✓ | ✗ |
| 7 | multi | ✓ | ✓ | ✓ | ✓ | ✗ |
| 8 | multi | ✓ (sai ngôn ngữ) | ✓ | ✓ | ✓ | ✓ |
| 9 | not_in_docs | ✓ | ✓ | ✓ | ✓ | ✓ |
| 10 | not_in_docs | ✓ (sai ngôn ngữ) | ✓ | ✓ | ✓ | ✓ |
| 11 | direct | ✓ (sai ngôn ngữ) | ✓ | ✓ | ✓ | ✓ |
| 12 | direct | ✓ | ✓ | ✓ | ✓ | ✓ |
| 13 | direct | ✓ | ✓ | ✓ | ✓ | ✓ |
| 14 | direct | ✓ (sai ngôn ngữ) | ✓ | ✓ | ✓ | ✓ |
| 15 | direct | ✓ (sai ngôn ngữ) | ✓ | ✓ | ✓ | ✓ |
| 16 | direct | ✓ | ✓ | ✓ | ✓ | ✓ |
| 17 | direct | ✓ | ✓ | ✓ | ✓ | ✓ |
| 18 | multi | ✓ (sai ngôn ngữ) | ✓ | ✓ | ✓ | ✓ |
| 19 | multi | ✗ (sai ngôn ngữ) | ✗ | ✗ | ✗ | ✗ |
| 20 | not_in_docs | ✓ | ✓ (sai ngôn ngữ) | ✓ | ✓ | ✓ |
| 21 | multi | ✗ (sai ngôn ngữ) | ✗ | ✗ | ✗ | ✗ |
