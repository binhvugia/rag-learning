# Evaluation report

Questions: `eval/dev25.jsonl` (25) · repeats: 2 · judge: zero-shot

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
decompose_prompt: decompose_v1
embedding_model: bge-m3
llm_model: qwen2.5:7b
temperature: 0
language_guard: 'on'
prompt_version: v5
```

## Scores per repeat

| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k | judge zero correct | judge zero faithful | agree (correct) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `2026-12-25_16-15-44` | 0.760 | 1.000 | 0.810 | 0.952 | 0.952 | 0.881 | 0.536 | 0.800 | 0.920 | 0.857 |
| 2 | `2026-12-25_16-31-15` | 0.760 | 1.000 | 0.810 | 0.952 | 0.952 | 0.881 | 0.536 | 0.760 | 0.920 | 0.857 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Stability over repeats (mean / min / max)

| Metric | Mean | Min | Max | Spread |
|---|---|---|---|---|
| answers_ok | 0.760 | 0.760 | 0.760 | 0.000 |
| language_ok | 1.000 | 1.000 | 1.000 | 0.000 |
| hit@1 | 0.810 | 0.810 | 0.810 | 0.000 |
| hit@k | 0.952 | 0.952 | 0.952 | 0.000 |
| recall@k | 0.952 | 0.952 | 0.952 | 0.000 |
| mrr | 0.881 | 0.881 | 0.881 | 0.000 |
| precision@k | 0.536 | 0.536 | 0.536 | 0.000 |
| multi_recall@k | 0.833 | 0.833 | 0.833 | 0.000 |
| multi_answers_ok | 0.500 | 0.500 | 0.500 | 0.000 |
| seconds_per_question | 15.485 | 14.860 | 16.110 | 1.250 |
| retrieval_seconds | 2.149 | 2.120 | 2.177 | 0.057 |
| judge_zero_correct | 0.780 | 0.760 | 0.800 | 0.040 |
| judge_zero_faithful | 0.920 | 0.920 | 0.920 | 0.000 |
| judge_language_ok | 1.000 | 1.000 | 1.000 | 0.000 |
| judge_zero_agree_correct | 0.857 | 0.857 | 0.857 | 0.000 |
| judge_zero_agree_faithful | 1.000 | 1.000 | 1.000 | 0.000 |

Metrics that changed between repeats: seconds_per_question, retrieval_seconds, judge_zero_correct.

## Wrong answers (last repeat)

Keyword check: 19/25 correct, by type {'direct': '12/15', 'multi': '3/6', 'not_in_docs': '4/4'}. Wrong: [2, 6, 19, 21, 23, 24].

- **Q2** (direct, Generation): A red light flashing on the AquaPure X200 indicates a leak was detected. Unplug the unit, dry the base, check all connections, then restart. If the problem continues, contact support. [4]
- **Q6** (multi, Generation): The overtime pay rate on public holidays at Northwind is 2 times the normal rate [4]. The documents do not give the yearly limit for training courses.
- **Q7** (multi, OK): Northwind contributes 3% of salary to a provident fund after the probation period [1][2].
- **Q11** (direct, OK): The Raspberry Pi 5 uses a Broadcom BCM2712 2.4GHz quad-core 64-bit Arm Cortex-A76 CPU [2].
- **Q19** (multi, Generation): To be eligible for FMLA leave, an employee must work for an employer covered by the FMLA and be an eligible employee. The employee can take up to 12 weeks of FMLA leave in any 12-month period for reasons such as a seriou
- **Q21** (multi, Retrieval): The RESPOND Function covers taking action on a detected cybersecurity incident [2]. The documents do not give the name of the business the FTC requires to notify after a data breach.
- **Q23** (direct, Generation): Công văn thuộc profile party dùng cỡ chữ Times New Roman 13pt và giãn dòng 1,15–1,5 [1].
- **Q24** (direct, Generation): The Change Management Policy must be reviewed as part of the version history, where the policy owner must record the review date, reviewer, and any resulting revisions [1].

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 2 | direct | 0 | 1 | 1 | A red light flashing on the AquaPure X200 indicates a leak was detected. Unplug the unit, dry the base, check all connections, then restart. If the problem cont |
| 7 | multi | 1 | 0 | 1 | Northwind contributes 3% of salary to a provident fund after the probation period [1][2]. |
| 11 | direct | 1 | 0 | 1 | The Raspberry Pi 5 uses a Broadcom BCM2712 2.4GHz quad-core 64-bit Arm Cortex-A76 CPU [2]. |
| 21 | multi | 0 | 1 | 0 | The RESPOND Function covers taking action on a detected cybersecurity incident [2]. The documents do not give the name of the business the FTC requires to notif |

## Retrieval

Missed (no relevant chunk in top-4): [21] · partly found: none

## LLM judge vs hand grades

- **zero-shot**: correct 19/25, faithful 23/25, agreement correct 18/21 = 86%, faithful 21/21 = 100%; disagree on correct [7, 11, 21], on faithful none; JSON errors none

## Run folders

- repeat 1: answers `2026-12-25_16-15-44`, retrieval `2026-12-25_16-22-28`, judge `2026-12-25_16-22-29`
- repeat 2: answers `2026-12-25_16-31-15`, retrieval `2026-12-25_16-37-27`, judge `2026-12-25_16-37-28`
