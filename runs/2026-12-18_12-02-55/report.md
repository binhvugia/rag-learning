# Evaluation report

Questions: `eval/dev.jsonl` (8) · repeats: 2 · judge: zero-shot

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
| 1 | `2026-12-18_11-51-05` | 0.750 | 1.000 | 1.000 | 1.000 | 0.938 | 1.000 | 0.719 | 0.625 | 1.000 | 0.750 |
| 2 | `2026-12-18_11-57-53` | 0.750 | 1.000 | 1.000 | 1.000 | 0.938 | 1.000 | 0.719 | 0.750 | 1.000 | 0.625 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Stability over repeats (mean / min / max)

| Metric | Mean | Min | Max | Spread |
|---|---|---|---|---|
| answers_ok | 0.750 | 0.750 | 0.750 | 0.000 |
| language_ok | 1.000 | 1.000 | 1.000 | 0.000 |
| hit@1 | 1.000 | 1.000 | 1.000 | 0.000 |
| hit@k | 1.000 | 1.000 | 1.000 | 0.000 |
| recall@k | 0.938 | 0.938 | 0.938 | 0.000 |
| mrr | 1.000 | 1.000 | 1.000 | 0.000 |
| precision@k | 0.719 | 0.719 | 0.719 | 0.000 |
| multi_recall@k | 0.917 | 0.917 | 0.917 | 0.000 |
| multi_answers_ok | 0.667 | 0.667 | 0.667 | 0.000 |
| seconds_per_question | 27.925 | 25.410 | 30.440 | 5.030 |
| retrieval_seconds | 9.177 | 8.930 | 9.423 | 0.493 |
| judge_zero_correct | 0.688 | 0.625 | 0.750 | 0.125 |
| judge_zero_faithful | 1.000 | 1.000 | 1.000 | 0.000 |
| judge_zero_agree_correct | 0.688 | 0.625 | 0.750 | 0.125 |
| judge_zero_agree_faithful | 0.875 | 0.875 | 0.875 | 0.000 |

Metrics that changed between repeats: seconds_per_question, retrieval_seconds, judge_zero_correct, judge_zero_agree_correct.

## Wrong answers (last repeat)

Keyword check: 6/8 correct, by type {'direct': '2/2', 'multi': '4/6'}. Wrong: [19, 21].

- **Q7** (multi, OK): Northwind contributes 3% of salary to a provident fund after the probation period [1].
- **Q19** (multi, Generation): To be eligible for FMLA leave, an employee must work for a covered employer and meet additional criteria. These criteria include having worked for the employer for at least 12 months, with the requirement not needing con
- **Q21** (multi, Retrieval): The NIST CSF 2.0 Function that covers taking action on a detected cybersecurity incident is RESPOND [1][3]. The documents do not give the FTC and who a business should notify after a data breach.

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 7 | multi | 1 | 0 | 1 | Northwind contributes 3% of salary to a provident fund after the probation period [1]. |
| 19 | multi | 0 | 1 | 0 | To be eligible for FMLA leave, an employee must work for a covered employer and meet additional criteria. These criteria include having worked for the employer  |

## Retrieval

Missed (no relevant chunk in top-4): none · partly found: [21]

## LLM judge vs hand grades

- **zero-shot**: correct 6/8, faithful 8/8, agreement correct 5/8 = 62%, faithful 7/8 = 88%; disagree on correct [6, 7, 19], on faithful [19]; JSON errors none

## Run folders

- repeat 1: answers `2026-12-18_11-51-05`, retrieval `2026-12-18_11-55-11`, judge `2026-12-18_11-55-11_2`
- repeat 2: answers `2026-12-18_11-57-53`, retrieval `2026-12-18_12-01-18`, judge `2026-12-18_12-01-19`
