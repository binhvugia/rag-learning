# Evaluation report

Questions: `eval/dev.jsonl` (8) · repeats: 1 · judge: zero-shot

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
| 1 | `2026-12-18_02-48-28` | 0.500 | 0.375 | 0.875 | 0.875 | 0.875 | 0.875 | 0.531 | 0.500 | 1.000 | 0.625 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Wrong answers (last repeat)

Keyword check: 4/8 correct, by type {'direct': '2/2', 'multi': '2/6'}. Wrong: [6, 18, 19, 21].

- **Q6** (multi, Generation): I don't know based on the provided documents.
- **Q7** (multi, OK): Northwind contributi[3][4] [3] 3% of salary to a provident fund after the probation period.
- **Q18** (multi, Generation): Transformer基模型使用了8个注意力头[h][1]. 基模型在12小时内，即100,000步，在一台装有8块NVIDIA P100 GPU的机器上进行训练[h][2]. 文档未提及大模型的具体训练时长和硬件配置[h][1][2][3][4].
- **Q19** (multi, Generation): Để có đủ điều kiện nhận leave theo FMLA, nhân viên phải làm việc cho một nhà tuyển dụng được bao phủ bởi FMLA và là nhân viên có thể được hưởng leave. Họ có thể nhận tối đa 12 tuần leave trong một chu kỳ 12 tháng. [2][4]
- **Q21** (multi, Retrieval): RESPOND covers taking action on a detected cybersecurity incident. Tài liệu không đề cập đến việc FTC yêu cầu doanh nghiệp thông báo cho ai sau khi xảy ra rò rỉ dữ liệu. [2][3]

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 6 | multi | 0 | 1 | 0 | I don't know based on the provided documents. |
| 7 | multi | 1 | 0 | 1 | Northwind contributi[3][4] [3] 3% of salary to a provident fund after the probation period. |

## Retrieval

Missed (no relevant chunk in top-4): [21] · partly found: none

## LLM judge vs hand grades

- **zero-shot**: correct 4/8, faithful 8/8, agreement correct 5/8 = 62%, faithful 7/8 = 88%; disagree on correct [6, 7, 18], on faithful [19]; JSON errors none

## Run folders

- repeat 1: answers `2026-12-18_02-48-28`, retrieval `2026-12-18_02-53-11`, judge `2026-12-18_02-53-11_2`
