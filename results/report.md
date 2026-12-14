# Evaluation report

Questions: `eval/dev.jsonl` (21) · repeats: 2 · judge: zero-shot + few-shot

## Settings

```
chunk_size: 500
overlap: 50
top_k: 4
embedding_model: bge-m3
llm_model: qwen2.5:7b
temperature: 0
prompt_version: v2
```

## Scores per repeat

| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k | judge zero correct | judge zero faithful | agree (correct) | judge few correct | judge few faithful | agree (correct) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `2026-12-14_12-01-38` | 0.810 | 0.524 | 0.778 | 0.944 | 0.944 | 0.861 | 0.542 | 0.857 | 0.905 | 0.905 | 0.905 | 0.905 | 0.857 |
| 2 | `2026-12-14_12-24-36` | 0.810 | 0.524 | 0.778 | 0.944 | 0.944 | 0.861 | 0.542 | 0.857 | 0.857 | 0.905 | 0.857 | 0.905 | 0.810 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Stability over repeats (mean / min / max)

| Metric | Mean | Min | Max | Spread |
|---|---|---|---|---|
| answers_ok | 0.810 | 0.810 | 0.810 | 0.000 |
| language_ok | 0.524 | 0.524 | 0.524 | 0.000 |
| hit@1 | 0.778 | 0.778 | 0.778 | 0.000 |
| hit@k | 0.944 | 0.944 | 0.944 | 0.000 |
| recall@k | 0.944 | 0.944 | 0.944 | 0.000 |
| mrr | 0.861 | 0.861 | 0.861 | 0.000 |
| precision@k | 0.542 | 0.542 | 0.542 | 0.000 |
| judge_zero_correct | 0.857 | 0.857 | 0.857 | 0.000 |
| judge_zero_faithful | 0.881 | 0.857 | 0.905 | 0.048 |
| judge_zero_agree_correct | 0.905 | 0.905 | 0.905 | 0.000 |
| judge_zero_agree_faithful | 0.833 | 0.810 | 0.857 | 0.048 |
| judge_few_correct | 0.881 | 0.857 | 0.905 | 0.048 |
| judge_few_faithful | 0.905 | 0.905 | 0.905 | 0.000 |
| judge_few_agree_correct | 0.833 | 0.810 | 0.857 | 0.048 |
| judge_few_agree_faithful | 0.857 | 0.857 | 0.857 | 0.000 |

Metrics that changed between repeats: judge_zero_faithful, judge_zero_agree_faithful, judge_few_correct, judge_few_agree_correct.

## Wrong answers (last repeat)

Keyword check: 17/21 correct, by type {'direct': '12/12', 'multi': '2/6', 'not_in_docs': '3/3'}. Wrong: [6, 18, 19, 21].

- **Q6** (multi, Generation): I don't know based on the provided documents.
- **Q7** (multi, OK): Northwind contributi[3][4] [3] 3% of salary to a provident fund after the probation period.
- **Q15** (direct, OK): Sử dụng Core của CSF 2.0, NIST Cybersecurity Framework 2.0 bao gồm sáu chức năng chính: Govern, Identify, Protect, Detect, Respond, và Recover. [1][3]
- **Q18** (multi, Generation): Transformer基模型使用了8个注意力头[h][1]. 基模型在12小时内，即100,000步，在一台装有8块NVIDIA P100 GPU的机器上进行训练[h][2]. 文档未提及具体使用的硬件型号[h][2].
- **Q19** (multi, Generation): Để có thể được hưởng quyền nghỉ phép theo FMLA, nhân viên phải làm việc cho một chủ sử dụng đáp ứng yêu cầu của FMLA và là nhân viên có đủ điều kiện. Họ có thể nghỉ phép trong thời gian tối đa 12 tuần trong một chu kỳ 12
- **Q21** (multi, Retrieval): The function that covers taking action on a detected cybersecurity incident is RESPOND [2]. I don't know, tài liệu không đề cập.

## Retrieval

Missed (no relevant chunk in top-4): [21] · partly found: none

## LLM judge vs hand grades

- **zero-shot**: correct 18/21, faithful 18/21, agreement correct 19/21 = 90%, faithful 17/21 = 81%; disagree on correct [6, 7], on faithful [13, 18, 19, 21]; JSON errors none
- **few-shot**: correct 18/21, faithful 19/21, agreement correct 17/21 = 81%, faithful 18/21 = 86%; disagree on correct [6, 7, 15, 21], on faithful [18, 19, 21]; JSON errors none

## Run folders

- repeat 1: answers `2026-12-14_12-01-38`, retrieval `2026-12-14_12-08-20`, judge `2026-12-14_12-08-20_2`
- repeat 2: answers `2026-12-14_12-24-36`, retrieval `2026-12-14_12-29-02`, judge `2026-12-14_12-29-02_2`
