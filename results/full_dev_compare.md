# So sánh các cấu hình trên đủ 21 câu dev

Tạo bởi `compare_full_dev.py`. **Đúng** = chấm tay nếu có (`results/hand_grades_week4.csv`), không thì từ khoá và giám khảo cùng kết luận. **Dùng được** = đúng và đúng ngôn ngữ câu hỏi. Một câu = 0.048. Nhiều lần chạy thì ghi từng lần, cách nhau bằng dấu `/`.

| | Cấu hình | Từ khoá | Giám khảo | Đúng | Dùng được | Ngôn ngữ (code) | Ngôn ngữ (LLM) | hit@1 | MRR | recall@4 | s/câu | Chưa chấm |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| a | full_baseline | 17 | 18 | **18** | **10** | 11 | 0.857 | 0.778 | 0.861 | 0.944 | 18.5 | - |
| v5 | full_v5 | 17 | 19 | **18** | **17** | 20 | 0.952 | 0.778 | 0.861 | 0.944 | 22.8 | - |

## Câu được cứu và câu bị hỏng (lần chạy cuối, theo "dùng được")

| So sánh | Cứu | Hỏng | Chênh | direct (12) | not_in_docs (3) |
|---|---|---|---|---|---|

## Hai lần chạy có giống nhau không

- **a**: mới chạy 1 lần.
- **v5**: mới chạy 1 lần.

## Từng câu (lần chạy cuối)

| Câu | Loại | a | v5 |
|---|---|---|---|
| 1 | direct | ✓ (sai ngôn ngữ) | ✓ |
| 2 | direct | ✓ (sai ngôn ngữ) | ✓ |
| 3 | direct | ✓ | ✓ |
| 4 | direct | ✓ | ✓ |
| 5 | direct | ✓ | ✓ |
| 6 | multi | ✗ | ✗ |
| 7 | multi | ✓ | ✓ |
| 8 | multi | ✓ (sai ngôn ngữ) | ✓ |
| 9 | not_in_docs | ✓ | ✓ |
| 10 | not_in_docs | ✓ (sai ngôn ngữ) | ✓ |
| 11 | direct | ✓ (sai ngôn ngữ) | ✓ |
| 12 | direct | ✓ | ✓ |
| 13 | direct | ✓ | ✓ |
| 14 | direct | ✓ (sai ngôn ngữ) | ✓ |
| 15 | direct | ✓ (sai ngôn ngữ) | ✓ |
| 16 | direct | ✓ | ✓ |
| 17 | direct | ✓ | ✓ |
| 18 | multi | ✓ (sai ngôn ngữ) | ✓ |
| 19 | multi | ✗ (sai ngôn ngữ) | ✗ |
| 20 | not_in_docs | ✓ | ✓ (sai ngôn ngữ) |
| 21 | multi | ✗ (sai ngôn ngữ) | ✗ |
