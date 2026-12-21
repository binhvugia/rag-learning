# Evaluation report

Questions: `eval/test.jsonl` (10) · repeats: 2 · judge: zero-shot

## Settings

```
chunk_size: 500
overlap: 50
chunker: fixed
top_k: 4
retrieval: vector
rerank: true
rerank_model: BAAI/bge-reranker-v2-m3
rerank_candidates: 20
decompose: false
embedding_model: bge-m3
llm_model: qwen2.5:7b
temperature: 0
language_guard: 'on'
prompt_version: v5
```

## Scores per repeat

| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k | judge zero correct | judge zero faithful | agree (correct) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `2026-12-18_12-12-02` | 0.800 | 1.000 | 0.875 | 1.000 | 1.000 | 0.938 | 0.438 | 0.900 | 1.000 | - |
| 2 | `2026-12-18_12-19-04` | 0.800 | 1.000 | 0.875 | 1.000 | 1.000 | 0.938 | 0.438 | 0.900 | 0.900 | - |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Stability over repeats (mean / min / max)

| Metric | Mean | Min | Max | Spread |
|---|---|---|---|---|
| answers_ok | 0.800 | 0.800 | 0.800 | 0.000 |
| language_ok | 1.000 | 1.000 | 1.000 | 0.000 |
| hit@1 | 0.875 | 0.875 | 0.875 | 0.000 |
| hit@k | 1.000 | 1.000 | 1.000 | 0.000 |
| recall@k | 1.000 | 1.000 | 1.000 | 0.000 |
| mrr | 0.938 | 0.938 | 0.938 | 0.000 |
| precision@k | 0.438 | 0.438 | 0.438 | 0.000 |
| multi_recall@k | 1.000 | 1.000 | 1.000 | 0.000 |
| multi_answers_ok | 1.000 | 1.000 | 1.000 | 0.000 |
| seconds_per_question | 25.350 | 23.260 | 27.440 | 4.180 |
| retrieval_seconds | 8.428 | 8.354 | 8.503 | 0.149 |
| judge_zero_correct | 0.900 | 0.900 | 0.900 | 0.000 |
| judge_zero_faithful | 0.950 | 0.900 | 1.000 | 0.100 |

Metrics that changed between repeats: seconds_per_question, retrieval_seconds, judge_zero_faithful.

## Wrong answers (last repeat)

Keyword check: 8/10 correct, by type {'direct': '4/6', 'multi': '2/2', 'not_in_docs': '2/2'}. Wrong: [103, 108].

- **Q103** (direct, Generation): Do not turn any machines off until the forensic experts arrive [1].
- **Q108** (direct, Generation): Theo hướng dẫn tổng quan NIST CSF 2.0, dữ liệu nhạy cảm khi lưu trữ hoặc truyền đi nên được bảo vệ bằng cách quản lý truy cập. Tạo tài khoản độc nhất cho nhân viên và đảm bảo người dùng chỉ có quyền truy cập vào các nguồ

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 103 | direct | 0 | 1 | - | Do not turn any machines off until the forensic experts arrive [1]. |

## Retrieval

Missed (no relevant chunk in top-4): none · partly found: none

## LLM judge vs hand grades

- **zero-shot**: correct 9/10, faithful 9/10, agreement correct -, faithful -; disagree on correct none, on faithful none; JSON errors none

## Run folders

- repeat 1: answers `2026-12-18_12-12-02`, retrieval `2026-12-18_12-16-38`, judge `2026-12-18_12-16-38_2`
- repeat 2: answers `2026-12-18_12-19-04`, retrieval `2026-12-18_12-22-59`, judge `2026-12-18_12-22-59_2`
