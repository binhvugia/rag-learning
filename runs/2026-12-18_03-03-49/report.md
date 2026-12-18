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
prompt_version: v5
```

## Scores per repeat

| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k | judge zero correct | judge zero faithful | agree (correct) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `2026-12-18_02-59-17` | 0.625 | 1.000 | 0.875 | 0.875 | 0.875 | 0.875 | 0.531 | 0.875 | 0.875 | 0.750 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Wrong answers (last repeat)

Keyword check: 5/8 correct, by type {'direct': '2/2', 'multi': '3/6'}. Wrong: [6, 19, 21].

- **Q6** (multi, Generation): I don't know based on the provided documents.
- **Q19** (multi, Generation): To be eligible for FMLA leave, an employee must work for an employer covered by the FMLA and be an eligible employee. The leave can be taken for a serious health condition, to care for a family member with a serious heal
- **Q21** (multi, Retrieval): The RESPOND Function covers taking action on a detected cybersecurity incident [2]. The documents do not give the name of the business the FTC requires to notify after a data breach.

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 6 | multi | 0 | 1 | 0 | I don't know based on the provided documents. |
| 21 | multi | 0 | 1 | 0 | The RESPOND Function covers taking action on a detected cybersecurity incident [2]. The documents do not give the name of the business the FTC requires to notif |

## Retrieval

Missed (no relevant chunk in top-4): [21] · partly found: none

## LLM judge vs hand grades

- **zero-shot**: correct 7/8, faithful 7/8, agreement correct 6/8 = 75%, faithful 8/8 = 100%; disagree on correct [6, 21], on faithful none; JSON errors none

## Run folders

- repeat 1: answers `2026-12-18_02-59-17`, retrieval `2026-12-18_03-02-24`, judge `2026-12-18_03-02-25`
