# Evaluation report

Questions: `eval/test.jsonl` (10) · repeats: 2 · judge: zero-shot

## Settings

```
chunk_size: 500
overlap: 50
chunker: fixed
top_k: 4
retrieval: vector
rerank: false
rerank_model: BAAI/bge-reranker-v2-m3
rerank_candidates: 20
decompose: false
embedding_model: bge-m3
llm_model: qwen2.5:7b
temperature: 0
language_guard: 'off'
prompt_version: v2
```

## Scores per repeat

| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k | judge zero correct | judge zero faithful | agree (correct) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `2026-12-18_12-02-56` | 0.600 | 0.800 | 0.500 | 0.875 | 0.875 | 0.667 | 0.375 | 0.800 | 0.900 | - |
| 2 | `2026-12-18_12-09-03` | 0.600 | 0.800 | 0.500 | 0.875 | 0.875 | 0.667 | 0.375 | 0.900 | 1.000 | - |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Stability over repeats (mean / min / max)

| Metric | Mean | Min | Max | Spread |
|---|---|---|---|---|
| answers_ok | 0.600 | 0.600 | 0.600 | 0.000 |
| language_ok | 0.800 | 0.800 | 0.800 | 0.000 |
| hit@1 | 0.500 | 0.500 | 0.500 | 0.000 |
| hit@k | 0.875 | 0.875 | 0.875 | 0.000 |
| recall@k | 0.875 | 0.875 | 0.875 | 0.000 |
| mrr | 0.667 | 0.667 | 0.667 | 0.000 |
| precision@k | 0.375 | 0.375 | 0.375 | 0.000 |
| multi_recall@k | 1.000 | 1.000 | 1.000 | 0.000 |
| multi_answers_ok | 0.500 | 0.500 | 0.500 | 0.000 |
| seconds_per_question | 14.650 | 9.690 | 19.610 | 9.920 |
| retrieval_seconds | 2.143 | 2.139 | 2.146 | 0.007 |
| judge_zero_correct | 0.850 | 0.800 | 0.900 | 0.100 |
| judge_zero_faithful | 0.950 | 0.900 | 1.000 | 0.100 |

Metrics that changed between repeats: seconds_per_question, retrieval_seconds, judge_zero_correct, judge_zero_faithful.

## Wrong answers (last repeat)

Keyword check: 6/10 correct, by type {'direct': '3/6', 'multi': '1/2', 'not_in_docs': '2/2'}. Wrong: [102, 103, 104, 108].

- **Q102** (direct, Generation): FTC khuyên tiêu hủy các hồ sơ giấy chứa thông tin cá nhân nhạy cảm bằng cách làm cho chúng không thể đọc được trước khi vứt bỏ. Nên đốt, xé nát hoặc nghiền nát để đảm bảo chúng không thể bị kẻ trộm danh tính lấy từ thùng
- **Q103** (direct, Generation): The affected machines should not be turned off right away. Instead, they should remain online until forensic experts arrive [2].
- **Q104** (multi, Generation): Nước có thể được cung cấp cho AquaPure X200 ở nhiệt độ từ 5 đến 38 độ Celsius [2]. Bảo hành cho bộ phận chính kéo dài 2 năm từ ngày mua [1].
- **Q108** (direct, Retrieval): Tôi không biết, tài liệu không đề cập.

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 102 | direct | 0 | 1 | - | FTC khuyên tiêu hủy các hồ sơ giấy chứa thông tin cá nhân nhạy cảm bằng cách làm cho chúng không thể đọc được trước khi vứt bỏ. Nên đốt, xé nát hoặc nghiền nát  |
| 104 | multi | 0 | 1 | - | Nước có thể được cung cấp cho AquaPure X200 ở nhiệt độ từ 5 đến 38 độ Celsius [2]. Bảo hành cho bộ phận chính kéo dài 2 năm từ ngày mua [1]. |
| 108 | direct | 0 | 1 | - | Tôi không biết, tài liệu không đề cập. |

## Retrieval

Missed (no relevant chunk in top-4): [108] · partly found: none

## LLM judge vs hand grades

- **zero-shot**: correct 9/10, faithful 10/10, agreement correct -, faithful -; disagree on correct none, on faithful none; JSON errors none

## Run folders

- repeat 1: answers `2026-12-18_12-02-56`, retrieval `2026-12-18_12-06-13`, judge `2026-12-18_12-06-13_2`
- repeat 2: answers `2026-12-18_12-09-03`, retrieval `2026-12-18_12-10-40`, judge `2026-12-18_12-10-41`
