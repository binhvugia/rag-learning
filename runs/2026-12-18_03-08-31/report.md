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
decompose: true
embedding_model: bge-m3
llm_model: qwen2.5:7b
temperature: 0
language_guard: 'off'
prompt_version: v2
```

## Scores per repeat

| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k | judge zero correct | judge zero faithful | agree (correct) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `2026-12-18_03-03-50` | 0.375 | 0.375 | 0.875 | 0.875 | 0.812 | 0.875 | 0.469 | 0.875 | 0.500 | 0.750 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Wrong answers (last repeat)

Keyword check: 3/8 correct, by type {'direct': '2/2', 'multi': '1/6'}. Wrong: [6, 7, 18, 19, 21].

- **Q6** (multi, Generation): I don't know based on the provided documents.
- **Q7** (multi, Retrieval): Tôi không biết, tài liệu không đề cập. [1]
- **Q18** (multi, Generation): Transformer基模型使用了8个注意力头[h = 8]。基模型在8个NVIDIA P100 GPU的单个机器上训练了100,000步或12小时[2]。
- **Q19** (multi, Generation): Để được hưởng quyền nghỉ phép theo luật gia đình và y tế (FMLA), nhân viên phải làm việc cho một chủ sử dụng có trách nhiệm theo FMLA và là nhân viên có đủ điều kiện. Họ có thể nghỉ phép đến 12 tuần trong một chu kỳ 12 t
- **Q21** (multi, Retrieval): The NIST CSF 2.0 Function that covers taking action on a detected cybersecurity incident is RESPOND [3]. According to the FTC, a business should notify affected businesses and the institutions that manage the accounts if

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 6 | multi | 0 | 1 | 0 | I don't know based on the provided documents. |
| 7 | multi | 0 | 1 | 1 | Tôi không biết, tài liệu không đề cập. [1] |
| 18 | multi | 0 | 1 | 1 | Transformer基模型使用了8个注意力头[h = 8]。基模型在8个NVIDIA P100 GPU的单个机器上训练了100,000步或12小时[2]。 |
| 21 | multi | 0 | 1 | 0 | The NIST CSF 2.0 Function that covers taking action on a detected cybersecurity incident is RESPOND [3]. According to the FTC, a business should notify affected |

## Retrieval

Missed (no relevant chunk in top-4): [21] · partly found: [7]

## LLM judge vs hand grades

- **zero-shot**: correct 7/8, faithful 4/8, agreement correct 6/8 = 75%, faithful 5/8 = 62%; disagree on correct [6, 21], on faithful [8, 18, 21]; JSON errors none

## Run folders

- repeat 1: answers `2026-12-18_03-03-50`, retrieval `2026-12-18_03-06-50`, judge `2026-12-18_03-06-50_2`
