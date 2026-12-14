# Evaluation report

Questions: `eval/questions.jsonl` (21) · repeats: 3 · judge: zero-shot + few-shot

## Settings

```
chunk_size: 500
overlap: 50
top_k: 4
embedding_model: bge-m3
llm_model: qwen2.5:7b
temperature: 0
prompt_version: v4
```

## Scores per repeat

| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k | judge zero correct | judge zero faithful | agree (correct) | judge few correct | judge few faithful | agree (correct) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `2026-12-14_09-26-56` | 0.857 | 1.000 | 0.611 | 0.944 | 0.944 | 0.769 | 0.444 | 0.905 | 0.952 | 0.857 | 0.810 | 0.952 | 0.857 |
| 2 | `2026-12-14_09-53-56` | 0.857 | 1.000 | 0.611 | 0.944 | 0.944 | 0.769 | 0.444 | 0.857 | 0.905 | 0.810 | 0.762 | 0.857 | 0.810 |
| 3 | `2026-12-14_10-13-33` | 0.857 | 1.000 | 0.611 | 0.944 | 0.944 | 0.769 | 0.444 | 0.857 | 0.905 | 0.810 | 0.762 | 0.857 | 0.810 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Stability over repeats (mean / min / max)

| Metric | Mean | Min | Max | Spread |
|---|---|---|---|---|
| answers_ok | 0.857 | 0.857 | 0.857 | 0.000 |
| language_ok | 1.000 | 1.000 | 1.000 | 0.000 |
| hit@1 | 0.611 | 0.611 | 0.611 | 0.000 |
| hit@k | 0.944 | 0.944 | 0.944 | 0.000 |
| recall@k | 0.944 | 0.944 | 0.944 | 0.000 |
| mrr | 0.769 | 0.769 | 0.769 | 0.000 |
| precision@k | 0.444 | 0.444 | 0.444 | 0.000 |
| judge_zero_correct | 0.873 | 0.857 | 0.905 | 0.048 |
| judge_zero_faithful | 0.921 | 0.905 | 0.952 | 0.048 |
| judge_zero_agree_correct | 0.825 | 0.810 | 0.857 | 0.048 |
| judge_zero_agree_faithful | 0.937 | 0.905 | 0.952 | 0.048 |
| judge_few_correct | 0.778 | 0.762 | 0.810 | 0.048 |
| judge_few_faithful | 0.889 | 0.857 | 0.952 | 0.095 |
| judge_few_agree_correct | 0.825 | 0.810 | 0.857 | 0.048 |
| judge_few_agree_faithful | 0.905 | 0.905 | 0.905 | 0.000 |

Metrics that changed between repeats: judge_zero_correct, judge_zero_faithful, judge_zero_agree_correct, judge_zero_agree_faithful, judge_few_correct, judge_few_faithful, judge_few_agree_correct.

## Wrong answers (last repeat)

Keyword check: 18/21 correct, by type {'direct': '12/12', 'multi': '3/6', 'not_in_docs': '3/3'}. Wrong: [6, 19, 21].

- **Q6** (multi, Generation): I don't know based on the provided documents. [1][2][3][4]
- **Q7** (multi, OK): Northwind contributes 3% of salary to a provident fund after the probation period [3]. The document does not specify the exact percentage [3].
- **Q11** (direct, OK): The Raspberry Pi 5 uses a Broadcom BCM2712 2.4GHz quad-core 64-bit Arm Cortex-A76 CPU [2].
- **Q13** (direct, OK): The Transformer in "Attention Is All You Need" uses h = 8 parallel attention heads [1].
- **Q19** (multi, Generation): An employee must meet certain criteria to be eligible for FMLA leave, including working for an employer covered by the FMLA and being an eligible employee. They can take up to 12 weeks of FMLA leave in any 12-month perio
- **Q21** (multi, Retrieval): The NIST CSF 2.0 Function that covers taking action on a detected cybersecurity incident is RESPOND [2]. The documents do not cover who a business should notify according to the FTC after a data breach.

## Retrieval

Missed (no relevant chunk in top-4): [21] · partly found: none

## LLM judge vs hand grades

- **zero-shot**: correct 18/21, faithful 19/21, agreement correct 17/21 = 81%, faithful 20/21 = 95%; disagree on correct [6, 7, 11, 21], on faithful [4]; JSON errors none
- **few-shot**: correct 16/21, faithful 18/21, agreement correct 17/21 = 81%, faithful 19/21 = 90%; disagree on correct [6, 7, 11, 13], on faithful [7, 21]; JSON errors none

## Run folders

- repeat 1: answers `2026-12-14_09-26-56`, retrieval `2026-12-14_09-35-46`, judge `2026-12-14_09-35-47`
- repeat 2: answers `2026-12-14_09-53-56`, retrieval `2026-12-14_09-59-11`, judge `2026-12-14_09-59-12`
- repeat 3: answers `2026-12-14_10-13-33`, retrieval `2026-12-14_10-18-15`, judge `2026-12-14_10-18-15_2`
