# Evaluation report

Questions: `eval/dev.jsonl` (21) · repeats: 1 · judge: zero-shot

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
decompose_prompt: decompose_v2
embedding_model: bge-m3
llm_model: qwen2.5:7b
temperature: 0
language_guard: 'on'
prompt_version: v5
```

## Scores per repeat

| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k | judge zero correct | judge zero faithful | agree (correct) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `2026-12-24_11-47-08` | 0.762 | 1.000 | 0.778 | 0.944 | 0.944 | 0.861 | 0.500 | 0.905 | 0.952 | 0.952 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Wrong answers (last repeat)

Keyword check: 16/21 correct, by type {'direct': '11/12', 'multi': '2/6', 'not_in_docs': '3/3'}. Wrong: [2, 6, 7, 19, 21].

- **Q2** (direct, Generation): A red light flashing on the AquaPure X200 indicates a leak was detected. Unplug the unit, dry the base, check all connections, then restart. If the problem continues, contact support. [4]
- **Q6** (multi, Generation): The overtime pay rate on public holidays at Northwind is 2 times the normal rate [3]. The documents do not give the yearly limit for training courses.
- **Q7** (multi, Generation): The documents do not give the percentage of salary that Northwind contributes to the provident fund. Contributions begin the month after probation is passed [1].
- **Q19** (multi, Generation): To be eligible for FMLA leave, an employee must work for an employer covered by the FMLA and be an eligible employee. An eligible employee can take up to 12 weeks of FMLA leave in any 12-month period for a variety of rea
- **Q21** (multi, Retrieval): The RESPOND Function covers taking action on a detected cybersecurity incident [3]. According to the FTC, a business should notify affected businesses and the institutions that manage the accounts if personal information

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 2 | direct | 0 | 1 | 1 | A red light flashing on the AquaPure X200 indicates a leak was detected. Unplug the unit, dry the base, check all connections, then restart. If the problem cont |
| 7 | multi | 0 | 1 | 1 | The documents do not give the percentage of salary that Northwind contributes to the provident fund. Contributions begin the month after probation is passed [1] |
| 21 | multi | 0 | 1 | 0 | The RESPOND Function covers taking action on a detected cybersecurity incident [3]. According to the FTC, a business should notify affected businesses and the i |

## Retrieval

Missed (no relevant chunk in top-4): [21] · partly found: none

## LLM judge vs hand grades

- **zero-shot**: correct 19/21, faithful 20/21, agreement correct 20/21 = 95%, faithful 21/21 = 100%; disagree on correct [21], on faithful none; JSON errors none

## Run folders

- repeat 1: answers `2026-12-24_11-47-08`, retrieval `2026-12-24_11-57-47`, judge `2026-12-24_11-57-48`
