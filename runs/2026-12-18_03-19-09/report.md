# Evaluation report

Questions: `eval/dev.jsonl` (8) · repeats: 1 · judge: zero-shot

## Settings

```
chunk_size: 500
overlap: 50
chunker: fixed
top_k: 4
retrieval: hybrid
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
| 1 | `2026-12-18_03-14-23` | 0.375 | 0.375 | 1.000 | 1.000 | 0.875 | 1.000 | 0.531 | 0.500 | 0.625 | 0.875 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Wrong answers (last repeat)

Keyword check: 3/8 correct, by type {'direct': '2/2', 'multi': '1/6'}. Wrong: [6, 7, 18, 19, 21].

- **Q6** (multi, Retrieval): Overtime is paid at 2 times the normal rate on public holidays at Northwind [1]. The yearly limit for training courses is not mentioned in the provided documents [4].
- **Q7** (multi, Generation): Northwind contributi[2] [3]
- **Q18** (multi, Generation): Transformer base模型使用8个注意力头[h = 8]。这些模型在一个使用8个NVIDIA P100 GPU的机器上训练了100,000步或12小时[5.2硬件和时间表]。
- **Q19** (multi, Generation): Để được hưởng quyền lợi từ FMLA, nhân viên cần làm việc cho một chủ sử dụng đáp ứng yêu cầu của FMLA và là nhân viên có đủ điều kiện. Họ có thể sử dụng tối đa 12 tuần trong một chu kỳ 12 tháng để chăm sóc người thân có t
- **Q21** (multi, Retrieval): RESPOND (RS) Function covers taking action on a detected cybersecurity incident. Tài liệu không đề cập đến vấn đề về việc FTC yêu cầu doanh nghiệp thông báo cho ai sau một vụ rò rỉ dữ liệu.

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 18 | multi | 0 | 1 | 1 | Transformer base模型使用8个注意力头[h = 8]。这些模型在一个使用8个NVIDIA P100 GPU的机器上训练了100,000步或12小时[5.2硬件和时间表]。 |

## Retrieval

Missed (no relevant chunk in top-4): none · partly found: [6, 21]

## LLM judge vs hand grades

- **zero-shot**: correct 4/8, faithful 5/8, agreement correct 7/8 = 88%, faithful 6/8 = 75%; disagree on correct [7], on faithful [7, 21]; JSON errors none

## Run folders

- repeat 1: answers `2026-12-18_03-14-23`, retrieval `2026-12-18_03-16-55`, judge `2026-12-18_03-16-55_2`
