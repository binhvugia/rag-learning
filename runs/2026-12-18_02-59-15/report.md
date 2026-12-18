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
language_guard: 'on'
prompt_version: v2
```

## Scores per repeat

| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k | judge zero correct | judge zero faithful | agree (correct) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `2026-12-18_02-55-47` | 0.625 | 1.000 | 0.875 | 0.875 | 0.875 | 0.875 | 0.531 | 1.000 | 0.875 | 0.625 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Wrong answers (last repeat)

Keyword check: 5/8 correct, by type {'direct': '2/2', 'multi': '3/6'}. Wrong: [6, 19, 21].

- **Q6** (multi, Generation): I don't know based on the provided documents. [1][3]
- **Q19** (multi, Generation): An employee must meet certain criteria to be eligible for FMLA leave, including working for an employer covered by the FMLA and being an eligible employee. They can take up to 12 weeks of FMLA leave in any 12-month perio
- **Q21** (multi, Retrieval): The NIST CSF 2.0 Function that covers taking action on a detected cybersecurity incident is RESPOND [2]. The context does not mention the FTC or who a business should notify after a data breach [1][2][3].

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 6 | multi | 0 | 1 | 0 | I don't know based on the provided documents. [1][3] |
| 19 | multi | 0 | 1 | 0 | An employee must meet certain criteria to be eligible for FMLA leave, including working for an employer covered by the FMLA and being an eligible employee. They |
| 21 | multi | 0 | 1 | 0 | The NIST CSF 2.0 Function that covers taking action on a detected cybersecurity incident is RESPOND [2]. The context does not mention the FTC or who a business  |

## Retrieval

Missed (no relevant chunk in top-4): [21] · partly found: none

## LLM judge vs hand grades

- **zero-shot**: correct 8/8, faithful 7/8, agreement correct 5/8 = 62%, faithful 8/8 = 100%; disagree on correct [6, 19, 21], on faithful none; JSON errors none

## Run folders

- repeat 1: answers `2026-12-18_02-55-47`, retrieval `2026-12-18_02-57-24`, judge `2026-12-18_02-57-24_2`
