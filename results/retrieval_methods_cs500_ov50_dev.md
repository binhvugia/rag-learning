# So sánh truy xuất: fixed 500/50, eval/dev.jsonl

18 câu có nguồn (3 câu not_in_docs không tính điểm), 974 chunk. Tạo bởi `compare_retrieval.py`, log: `runs/2026-12-16_11-09-46`.

## A. top_k (vector)

| k | hit@1 | hit@k | recall@k | MRR | precision@k | context chars | missed |
|---|---|---|---|---|---|---|---|
| 2 | 0.778 | 0.944 | 0.889 | 0.861 | 0.694 | 950 | 21 |
| 4 | 0.778 | 0.944 | 0.944 | 0.861 | 0.542 | 1882 | 21 |
| 6 | 0.778 | 1.0 | 0.972 | 0.872 | 0.463 | 2722 | - |
| 8 | 0.778 | 1.0 | 0.972 | 0.872 | 0.451 | 3631 | - |

## B. 5 cách truy xuất, k = 4

Ứng viên cho RRF / rerank: top-20 mỗi bên, RRF k = 60, BM25 k1 = 1.5, b = 0.75, reranker `BAAI/bge-reranker-v2-m3` (tải model: 75 s, không tính vào thời gian mỗi câu). Thời gian vector đã gồm embed câu hỏi.

| method | hit@1 | hit@4 | recall@4 | MRR | precision@4 | ms/question | missed | partial |
|---|---|---|---|---|---|---|---|---|
| vector | 0.778 | 0.944 | 0.944 | 0.861 | 0.542 | 2144 | 21 | - |
| bm25 | 0.778 | 0.944 | 0.833 | 0.833 | 0.417 | 4 | 3 | 6 18 19 21 |
| hybrid | 0.889 | 1.0 | 0.944 | 0.944 | 0.528 | 2148 | - | 6 21 |
| vector+rerank | 1.0 | 1.0 | 0.972 | 1.0 | 0.653 | 14378 | - | 21 |
| hybrid+rerank | 1.0 | 1.0 | 0.972 | 1.0 | 0.667 | 13763 | - | 21 |

## C. Từng câu: hạng của chunk đúng đầu tiên ("-" = không có trong top-k)

| ID | type | question | vector rank | bm25 rank | hybrid rank | vector+rerank rank | hybrid+rerank rank |
|---|---|---|---|---|---|---|---|
| 1 | direct | How many days of annual leave does a full-time employee get from the third year  | 1 | 1 | 1 | 1 | 1 |
| 2 | direct | What does it mean when the red light on the AquaPure X200 is flashing? | 1 | 1 | 1 | 1 | 1 |
| 3 | direct | Một subnet /26 có bao nhiêu host sử dụng được? | 1 | - | 1 | 1 | 1 |
| 4 | direct | What is the broadcast address of the third subnet when 192.168.10.0/24 is divide | 1 | 1 | 1 | 1 | 1 |
| 5 | direct | How often should the RO membrane of the AquaPure X200 be replaced? | 2 | 1 | 2 | 1 | 1 |
| 6 | multi | What is the overtime pay rate on public holidays at Northwind, and what is the y | 1 | 1 | 1 | 1 | 1 |
| 7 | multi | What percentage of salary does Northwind contribute to the provident fund, and w | 1 | 1 | 1 | 1 | 1 |
| 8 | multi | Which IP address ranges are private according to RFC 1918, and which Windows com | 1 | 1 | 1 | 1 | 1 |
| 11 | direct | What processor does the Raspberry Pi 5 use, and what is its clock speed? | 1 | 1 | 1 | 1 | 1 |
| 12 | direct | What is the list price of the 8GB Raspberry Pi 5? | 1 | 1 | 1 | 1 | 1 |
| 13 | direct | Mô hình Transformer (big) đạt bao nhiêu điểm BLEU trên bộ WMT 2014 Anh–Đức? | 1 | 1 | 1 | 1 | 1 |
| 14 | direct | Which retriever does the RAG model of Lewis et al. (2020) use to find documents? | 2 | 3 | 1 | 1 | 1 |
| 15 | direct | What are the six Core Functions of the NIST Cybersecurity Framework 2.0? | 1 | 3 | 2 | 1 | 1 |
| 16 | direct | How many weeks of FMLA leave can an eligible employee take in a 12-month period? | 1 | 1 | 1 | 1 | 1 |
| 17 | direct | Người lao động bị trả thù vì sử dụng quyền theo luật OSH phải nộp đơn khiếu nại  | 2 | 1 | 1 | 1 | 1 |
| 18 | multi | How many attention heads does the Transformer base model use, and how long and o | 1 | 1 | 1 | 1 | 1 |
| 19 | multi | What must an employee meet to be eligible for FMLA leave, and how much leave can | 1 | 3 | 1 | 1 | 1 |
| 21 | multi | Which NIST CSF 2.0 Function covers taking action on a detected cybersecurity inc | - | 1 | 1 | 1 | 1 |

So với vector:

| method | fixes (missed or partial → found) | breaks (found → missed or partial) | rank better | rank worse |
|---|---|---|---|---|
| bm25 | 21 | 3 6 18 19 | 5 17 | 14 15 |
| hybrid | 21 | 6 | 14 17 | 15 |
| vector+rerank | 21 | - | 5 14 17 | - |
| hybrid+rerank | 21 | - | 5 14 17 | - |

## D. Điểm top-1: câu có đáp án vs not_in_docs

- vector top-1 distance: answerable [0.227, 0.239, 0.246, 0.258, 0.272, 0.278, 0.294, 0.31, 0.312, 0.323, 0.328, 0.362, 0.371, 0.375, 0.385, 0.399, 0.41, 0.465] | not_in_docs [0.341, 0.379, 0.467]
- vector+rerank top-1 rerank: answerable [0.052, 0.46, 0.788, 0.805, 0.812, 0.825, 0.93, 0.952, 0.953, 0.985, 0.987, 0.989, 0.99, 0.993, 0.997, 0.998, 0.998, 0.999] | not_in_docs [0.013, 0.032, 0.096]
- hybrid+rerank top-1 rerank: answerable [0.052, 0.46, 0.788, 0.805, 0.812, 0.825, 0.93, 0.952, 0.953, 0.985, 0.987, 0.989, 0.99, 0.993, 0.997, 0.998, 0.998, 0.999] | not_in_docs [0.013, 0.032, 0.096]
