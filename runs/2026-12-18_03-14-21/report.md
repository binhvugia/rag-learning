# Evaluation report

Questions: `eval/dev.jsonl` (8) · repeats: 1 · judge: zero-shot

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
language_guard: 'off'
prompt_version: v2
```

## Scores per repeat

| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k | judge zero correct | judge zero faithful | agree (correct) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `2026-12-18_03-08-32` | 0.625 | 0.375 | 1.000 | 1.000 | 0.938 | 1.000 | 0.719 | 0.875 | 0.750 | 0.500 |

k = 4. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.

## Wrong answers (last repeat)

Keyword check: 5/8 correct, by type {'direct': '2/2', 'multi': '3/6'}. Wrong: [18, 19, 21].

- **Q1** (direct, OK): 15 ngày từ năm thứ ba của công việc [1]
- **Q18** (multi, Generation): Transformer base模型使用了8个注意力头[h]。基础模型在12小时内，在一台机器上使用8个NVIDIA P100 GPU进行训练[1]。
- **Q19** (multi, Generation): Để có thể được hưởng quyền nghỉ phép theo Đạo luật Nghỉ phép gia đình và y tế (FMLA), nhân viên phải làm việc cho một chủ sử dụng được bao phủ bởi FMLA, đã làm việc ít nhất 12 tháng (không cần liên tục), và làm việc cho 
- **Q21** (multi, Retrieval): RESPOND chức năng của NIST CSF 2.0 bao phủ việc thực hiện hành động đối với một sự cố an ninh mạng được phát hiện. Tuy nhiên, tài liệu không đề cập đến việc FTC yêu cầu doanh nghiệp thông báo cho ai sau một vụ rò rỉ dữ l

## Keyword check and judge disagree (grade these by hand)

| Q | Type | Keyword | Judge zero | Human | Answer |
|---|---|---|---|---|---|
| 1 | direct | 1 | 0 | 1 | 15 ngày từ năm thứ ba của công việc [1] |
| 18 | multi | 0 | 1 | 1 | Transformer base模型使用了8个注意力头[h]。基础模型在12小时内，在一台机器上使用8个NVIDIA P100 GPU进行训练[1]。 |
| 19 | multi | 0 | 1 | 0 | Để có thể được hưởng quyền nghỉ phép theo Đạo luật Nghỉ phép gia đình và y tế (FMLA), nhân viên phải làm việc cho một chủ sử dụng được bao phủ bởi FMLA, đã làm  |
| 21 | multi | 0 | 1 | 0 | RESPOND chức năng của NIST CSF 2.0 bao phủ việc thực hiện hành động đối với một sự cố an ninh mạng được phát hiện. Tuy nhiên, tài liệu không đề cập đến việc FTC |

## Retrieval

Missed (no relevant chunk in top-4): none · partly found: [21]

## LLM judge vs hand grades

- **zero-shot**: correct 7/8, faithful 6/8, agreement correct 4/8 = 50%, faithful 5/8 = 62%; disagree on correct [1, 6, 19, 21], on faithful [7, 19, 21]; JSON errors none

## Run folders

- repeat 1: answers `2026-12-18_03-08-32`, retrieval `2026-12-18_03-12-13`, judge `2026-12-18_03-12-13_2`
