# Thử nghiệm tuần 3: chunking, truy xuất, phần trả lời

Cách làm cả tuần:
- **Bộ dev** (`eval/dev.jsonl`, 21 câu: 12 direct, 6 multi, 3 not_in_docs) dùng để thử và chỉnh.
- **Bộ test** (`eval/test.jsonl`, 10 câu trên các trang chưa có trong bộ dev, 5 câu tiếng Việt, 2 câu not_in_docs) chỉ chạy **một lần** ở cuối cho baseline và cấu hình mới; không chỉnh gì sau khi xem số.
- **Mỗi thí nghiệm đổi một thứ** so với baseline, giả thuyết ghi trước khi chạy (`experiments.yaml`, `experiments_answer.yaml`).
- Mọi thí nghiệm chạy bằng `run_experiments.py`; mỗi lần chạy có log đầy đủ trong `runs/`.

Lưu ý khi đọc số: bộ dev có 18 câu có nguồn, nên **một câu = 0.056** ở các chỉ số truy xuất và **một câu = 0.048** ở tỷ lệ trả lời đúng (21 câu). Chênh lệch nhỏ hơn một câu là nhiễu.

## 1. Baseline (ngày 1)

Prompt v2, chunk fixed 500/50, top_k 4, vector, `qwen2.5:7b`, temperature 0. Chạy 2 lần (`runs/2026-12-14_12-01-38`, `12-24-36`; báo cáo `runs/2026-12-14_12-43-52`): **hai lần ra cùng số**.

| Chỉ số | Giá trị |
|---|---|
| Truy xuất: hit@1 · hit@4 · recall@4 · MRR · precision@4 | 0.778 · 0.944 · 0.944 · 0.861 · 0.542 |
| Trả lời đúng (từ khoá) | 17/21 = 0.810 (direct 12/12, multi 2/6, not_in_docs 3/3); sai 6, 18, 19, 21 |
| Giám khảo zero-shot: correct · faithful | 0.857 · 0.88 (faithful dao động 0.857–0.905 giữa 2 lần) |
| Trả lời đúng ngôn ngữ của câu hỏi | **11/21 = 0.524** |
| Thời gian | khoảng 20 s/câu |

Baseline dev cao hơn golden set tuần 2 (hit@1 0.778 so với 0.611) vì bộ dev thêm trang `alt` cho câu 3, 11, 13, 15 (đã được LM duyệt), không phải vì hệ thống đổi.

## 2. Chunking (ngày 3)

Bảng đầy đủ: `results/experiments.md` (9 thí nghiệm, chỉ đo truy xuất). Chi tiết: `notes/tuan3-chunking-truy-xuat.md`.

| Thí nghiệm | Số chunk | hit@1 | hit@4 | MRR | recall@4 | Kết luận |
|---|---|---|---|---|---|---|
| **baseline fixed 500/50** | 974 | 0.778 | 0.944 | **0.861** | 0.944 | **Giữ** |
| overlap 100 | 1056 | 0.833 | 0.889 | 0.861 | 0.861 | Không giữ: hit@1 +1 câu nhưng hit@4 và recall −1 câu |
| fixed 800/80 | 649 | 0.778 | 1.000 | 0.856 | 0.944 | Không giữ: +1 câu ở hit@4 nhưng context dài hơn 1.5 lần |
| recursive 500/300/800 | 1098 / 1880 / 691 | 0.778 | 0.889–0.944 | 0.833–0.852 | 0.861–0.917 | Không giữ: không hơn fixed cùng cỡ |
| overlap 0 | 915 | 0.778 | 0.889 | 0.833 | 0.861 | Không giữ |
| fixed 1200/120 | 459 | 0.667 | 0.944 | 0.796 | 0.889 | Không giữ: chunk to làm hit@1 giảm |
| fixed 300/30 | 1553 | 0.667 | 0.889 | 0.755 | 0.861 | Không giữ: tệ nhất bảng |

**Chọn: giữ fixed 500/50.** Không cách chia nào hơn baseline quá một câu ở MRR; những cách hơn một câu ở một chỉ số lại kém một câu ở chỉ số khác. Vì cách chia tốt nhất chính là baseline, không chạy lại bước "full có giám khảo" cho cách chia (số giống mục 1).

## 3. Truy xuất (ngày 4)

Bảng đầy đủ: `results/retrieval_methods_cs500_ov50_dev.md` (`compare_retrieval.py --best`).

| Cách | hit@1 | hit@4 | recall@4 | MRR | precision@4 | ms/câu | Kết luận |
|---|---|---|---|---|---|---|---|
| vector (baseline) | 0.778 | 0.944 | 0.944 | 0.861 | 0.542 | 2144 | |
| BM25 | 0.778 | 0.944 | 0.833 | 0.833 | 0.417 | 4 | Không dùng một mình: câu multi chỉ còn một nguồn |
| hybrid (RRF k = 60) | 0.889 | 1.000 | 0.944 | 0.944 | 0.528 | 2148 | Ứng viên rẻ |
| vector + rerank | **1.000** | 1.000 | 0.972 | **1.000** | 0.653 | 14378 | Ứng viên tốt nhất, chậm thêm khoảng 12 s/câu |
| hybrid + rerank | 1.000 | 1.000 | 0.972 | 1.000 | 0.667 | 13763 | Giống vector + rerank |

top_k (vector): k = 6 lên hit@6 1.0 nhưng precision giảm từ 0.542 xuống 0.463; giữ k = 4. Câu 21 (cần NIST và FTC) không cách nào lấy được trang FTC: đoạn FTC không có trong top-20 ứng viên của cả vector lẫn BM25, nên rerank cũng không cứu được.

Kết luận truy xuất mới là về **tìm kiếm**; rerank và hybrid chỉ được giữ nếu câu trả lời cũng tốt lên (mục 4).

## 4. Phần trả lời (ngày 5)

Chạy: `python run_experiments.py --file experiments_answer.yaml --only baseline language_guard prompt_v5 decompose rerank hybrid --ids 1 3 6 7 8 18 19 21`
Mỗi thí nghiệm = baseline v2 + **một** thay đổi.

Chạy ngày 18/12 ở **chế độ nhanh**: 8 câu khó của bộ dev (6 câu multi 6, 7, 8, 18, 19, 21 và câu 1 tiếng Anh, câu 3 tiếng Việt), 1 lần, giám khảo zero-shot. 12 câu direct còn lại đã đúng hết ở baseline. Với 8 câu, **một câu = 0.125**; multi có 6 câu, một câu = 0.167.

| Thí nghiệm | Thay đổi | Đúng (từ khoá) | Judge correct | Judge faithful | Ngôn ngữ | Multi đúng | Multi recall@4 | MRR | Câu sai | Giữ? |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | prompt v2 | 0.500 | 0.500 | 1.000 | 0.375 | 0.333 | 0.833 | 0.875 | 6 18 19 21 | |
| language_guard | code ghi ngôn ngữ + hỏi lại | 0.625 | **1.000** | 0.875 | **1.000** | 0.500 | 0.833 | 0.875 | 6 19 21 | **Giữ** |
| prompt_v5 | prompt v5 | 0.625 | 0.875 | 0.875 | **1.000** | 0.500 | 0.833 | 0.875 | 6 19 21 | **Giữ** |
| rerank | vector + rerank | 0.625 | 0.875 | 0.750 | 0.375 | 0.500 | **0.917** | **1.000** | 18 19 21 | **Giữ** |
| decompose | tách câu hỏi | 0.375 | 0.875 | 0.500 | 0.375 | 0.167 | 0.750 | 0.875 | 6 7 18 19 21 | Không giữ |
| hybrid | hybrid | 0.375 | 0.500 | 0.625 | 0.375 | 0.167 | 0.833 | 1.000 | 6 7 18 19 21 | Không giữ |

Bảng tự động: `results/experiments_answer.md`; log: `runs/2026-12-18_02-55-45` (baseline) đến `runs/2026-12-18_03-19-09` (hybrid).

**Kết luận từng thay đổi:**
- **Lỗi lớn nhất của baseline v2 là sai ngôn ngữ** (chỉ 3/8 câu đúng ngôn ngữ: câu 18 trả lời bằng tiếng Trung; câu 1, 8, 19 trả lời bằng tiếng Việt và câu 21 trộn Anh–Việt, dù đều là câu hỏi tiếng Anh). Từ khoá tiếng Anh không có trong câu trả lời tiếng Việt, nên điểm "Đúng" của mọi thí nghiệm không sửa ngôn ngữ bị kéo xuống.
- **language_guard: Giữ.** Ngôn ngữ 0.375 → 1.000, judge correct 0.500 → 1.000. Sửa ngôn ngữ bằng code chắc chắn hơn bằng prompt, vì code kiểm tra và hỏi lại.
- **prompt_v5: Giữ.** Riêng prompt cũng sửa được ngôn ngữ (1.000) nhưng **không sửa được câu 6** (vẫn "I don't know" dù có đoạn "2 times"): quy tắc "trả lời mọi phần có trong tài liệu" chưa đủ với model 7B.
- **rerank: Giữ.** Là thay đổi duy nhất **sửa được câu 6**: đưa đoạn "15,000 THB" vào top-4, câu trả lời đủ cả hai ý. Multi recall 0.833 → 0.917, MRR 1.000. Câu sai còn lại (18, 19, 21) là lỗi ngôn ngữ vì thí nghiệm này chạy với v2, không bật guard.
- **decompose: Không giữ.** Có tác dụng đúng như giả thuyết ở câu 21: lần đầu tiên lấy được đoạn FTC (`ftc_data_breach_response`). Nhưng câu con thứ hai của câu 7 mất chủ ngữ ("When do the contributions start?" không còn chữ Northwind), nên lấy nhầm đoạn OSHA và trả lời "không biết": multi recall giảm 0.833 → 0.750. Cần sửa `decompose_v1.txt` để câu con luôn giữ chủ ngữ, rồi đo lại (tuần sau).
- **hybrid: Không giữ.** MRR 1.000 nhưng câu trả lời không tốt hơn baseline (câu 7 sai thêm), faithful giảm.
- **Thời gian (s/câu) chưa so được:** baseline chạy đầu tiên nên gồm cả thời gian nạp model (35 s/câu); các dòng sau 12–27 s/câu. Truy xuất: vector khoảng 2 s/câu, rerank và decompose khoảng 10 s/câu.

**Chấm tay các câu từ khoá và giám khảo khác nhau:** xem bảng "Keyword check and judge disagree" trong `report.md` của từng lần chạy (trong thư mục log). Phần lớn chênh lệch là câu trả lời đúng ý nhưng sai ngôn ngữ: từ khoá chấm sai, giám khảo chấm đúng.

Những gì đã làm cho ngày 5:
- **`prompts/prompt_v5.txt`**: viết lại từ v4, bỏ hết tên riêng, số liệu và chủ đề của bộ dev / test (không còn DPR, BLEU, RFC 1918, /26...). Ba ví dụ few-shot tự đặt về thư viện, thuê xe đạp, công thức nấu ăn. Quy tắc mới: đọc hết các đoạn; trả lời mọi phần có trong tài liệu; chỉ nói "tài liệu không đề cập" một phần sau khi đã kiểm tra mọi đoạn và không bao giờ nói thiếu điều vừa nói (lỗi câu 7, 8 tuần 2); không gắn trích dẫn sau câu "không biết" (lỗi câu 6). v5 không chứa dòng `Answer language:` nên **tách được** với kiểm tra ngôn ngữ.
- **Kiểm tra ngôn ngữ bằng code** có công tắc riêng: `language_guard: auto | on | off` (`config.yaml`, `--language-guard`). Bật thì code ghi ngôn ngữ cần trả lời cạnh câu hỏi, hỏi lại một lần nếu câu trả lời sai ngôn ngữ hoặc có chữ Trung.
- **Tách câu hỏi** (`decompose: true`, `prompts/decompose_v1.txt`): LLM tách câu hỏi thành tối đa 3 câu con tự đủ nghĩa (trả về JSON theo schema); câu một ý giữ nguyên. Mỗi câu con được tìm riêng, rồi gộp lần lượt (hạng 1 của mỗi câu con, rồi hạng 2...) cho tới đủ top_k, nên context **không dài hơn** baseline. Câu con được ghi vào log và cột "Sub-questions" của CSV.
- **Rerank, hybrid, BM25 vào luồng chính** (`query.Retriever`): `retrieval`, `rerank`, `rerank_candidates` trong `config.yaml`; dùng chung cho `query.py`, trang web, `evaluate.py`, `eval_retrieval.py`.
- **Chấm tay khi giám khảo và từ khoá khác nhau**: `results/report.md` của mỗi lần chạy có bảng "Keyword check and judge disagree"; ghi kết quả chấm tay vào nhật ký.
- **Thời gian mỗi câu**: `evaluate.py` ghi thời gian trả lời và thời gian truy xuất của từng câu; bảng thí nghiệm có cột s/câu.

## 5. Gộp cấu hình và bộ test (ngày 6)

**Cấu hình mới (`combined`)** = language_guard on + prompt v5 + rerank (`BAAI/bge-reranker-v2-m3`, 20 ứng viên); giữ chunk fixed 500/50, top_k 4, vector, không tách câu hỏi.

Lệnh: `python run_experiments.py --file experiments_answer.yaml --only combined test_baseline test_combined --ids 1 3 6 7 8 18 19 21 --repeat 2` (18/12). Log: `runs/2026-12-18_12-02-55` (combined), `12-12-00` (test baseline), `12-23-58` (test combined).

| Cấu hình | Bộ | Đúng (từ khoá) | Judge correct | Judge faithful | Ngôn ngữ | Multi đúng | hit@1 | MRR | s/câu | Câu sai |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline v2 | dev (8 câu khó) | 0.500 | 0.500 | 1.000 | 0.375 | 0.333 | 0.875 | 0.875 | 35* | 6 18 19 21 |
| **combined** (2 lần) | dev (8 câu khó) | **0.750** | 0.688 (0.625–0.750) | **1.000** | **1.000** | **0.667** | **1.000** | **1.000** | 28 | 19 21 |
| baseline v2 | **test** (10 câu) | 0.600 | 0.850 | 0.950 | 0.800 | 0.500 | 0.500 | 0.667 | 15 | 102 103 104 108 |
| **combined** | **test** (10 câu) | **0.800** | **0.900** | 0.950 | **1.000** | **1.000** | **0.875** | **0.938** | 25 | 103 108 |

\* Baseline chạy đầu tiên nên gồm cả thời gian nạp model; so thời gian bằng hai dòng bộ test: 15 → 25 s/câu.

Nhận xét:
- **Trên bộ test (chưa dùng để chỉnh), cấu hình mới tốt hơn baseline ở mọi chỉ số chất lượng**: đúng theo từ khoá 0.6 → 0.8, giám khảo 0.85 → 0.90, ngôn ngữ 0.8 → 1.0, câu multi 1/2 → 2/2, hit@1 0.5 → 0.875, MRR 0.667 → 0.938. Vậy cải tiến không phải do học tủ bộ dev.
- **Gộp không cộng dồn hoàn toàn trên bộ dev**: giám khảo cho combined 0.688, thấp hơn language_guard một mình (1.000). Lý do: câu 7 trả lời ngắn hơn (chỉ "after the probation period", bỏ ý "the month after"), và giám khảo dao động 0.125 giữa 2 lần chạy (một câu). Chấm theo từ khoá thì combined tốt nhất (0.750). Đây là lý do phải đo lại khi gộp chứ không cộng điểm của từng thay đổi.
- **Câu còn sai:** dev 19 (thiếu điều kiện 1.250 giờ, 75 dặm) và 21 (không lấy được đoạn FTC; chỉ decompose lấy được, nhưng decompose chưa giữ). Test 103 (câu trả lời đúng ý "không tắt máy" nhưng từ khoá không khớp: cần chấm tay) và 108 (câu tiếng Việt về mã hoá dữ liệu: câu trả lời không nói "mã hoá").
- **Bộ test đã chạy 2 lần** (do `--repeat 2` áp dụng cho cả lệnh) thay vì 1 như kế hoạch. Không chỉnh gì sau khi xem số; 2 lần cho cùng điểm theo từ khoá, giám khảo lệch 0.1 ở baseline.

## 6. Khuyến nghị cấu hình

**Ứng viên:** prompt v5, `language_guard: on`, `rerank: true`. **Chưa đổi `config.yaml`** (đã trả về mặc định cũ theo nhận xét LM): chỉ đổi sau khi đo đủ 21 câu dev (mục 7).

| | Baseline v2 | Cấu hình mới | Đánh đổi |
|---|---|---|---|
| Chất lượng (bộ test) | 0.60 đúng, ngôn ngữ 0.80 | 0.80 đúng, ngôn ngữ 1.00 | Tốt hơn rõ (2 câu / 10) |
| Độ trễ | khoảng 15 s/câu | khoảng 25 s/câu | +10 s, gần hết do reranker trên CPU |
| Chi phí | không | không (chạy trên máy) | Reranker cần thêm khoảng 2,3 GB bộ nhớ / ổ đĩa |

Cho mini project chạy trên máy cá nhân, chất lượng và đúng ngôn ngữ quan trọng hơn 10 giây, nên chọn cấu hình mới. Nếu cần nhanh hơn: tắt rerank (`rerank: false`) vẫn giữ được phần sửa ngôn ngữ (guard + v5); hoặc giảm `rerank_candidates` xuống 10 (cần đo lại).

**Việc cho tuần sau:**
1. Sửa `prompts/decompose_v1.txt` để câu con luôn giữ chủ ngữ (lỗi câu 7), rồi đo lại decompose: đây là cách duy nhất đã lấy được đoạn FTC cho câu 21.
2. Chấm tay câu test 103 và các câu giám khảo và từ khoá lệch nhau.
3. Thêm câu multi và câu not_in_docs vào bộ dev (hiện 6 và 3 câu), vì đây là nơi hệ thống sai.

## 7. Nhận xét của LM (21/12) và việc đầu tuần 4

| Nhận xét | Đã sửa / sẽ làm |
|---|---|
| Chọn cấu hình chỉ dựa trên 8 câu khó; 12 câu direct và 3 câu not_in_docs chưa chạy với v5 dù v5 đổi quy tắc "không biết"; đổi `config.yaml` trước khi có số 21 câu | Trả `config.yaml` về mặc định cũ (v4, `language_guard: auto`, `rerank: false`). Thêm 4 thí nghiệm đủ 21 câu: `full_baseline`, `full_v5`, `full_guard_v5`, `full_combined` (`experiments_answer.yaml`) |
| Chưa tách được phần cải thiện của rerank với phần sửa ngôn ngữ; rerank được giữ nhờ một câu (câu 6), +10 s/câu | `full_guard_v5` = cấu hình gộp không rerank. Chênh lệch giữa `full_combined` và `full_guard_v5` là phần của rerank; chỉ giữ rerank nếu hơn ít nhất 2 câu và không làm hỏng câu nào |
| Chỉ số "Ngôn ngữ" dùng chính hàm `language_ok` của guard, nên guard đạt 1.000 là đương nhiên; câu hỏi tiếng Việt gõ không dấu bị coi là tiếng Anh | Thêm kiểm tra ngôn ngữ độc lập bằng LLM (`eval_generation.judge_language`, cột "Ngôn ngữ (LLM)" trong bảng thí nghiệm). `answer_language` nhận được tiếng Việt không dấu (từ 2 từ thông dụng trở lên) |
| Baseline trượt từ khoá vì trả lời tiếng Việt; câu test 103 đúng ý nhưng thiếu từ khoá | Ghi chú: điểm theo từ khoá thiên vị câu trả lời đúng ngôn ngữ; dùng giám khảo và chấm tay làm chỉ số chính. Sửa từ khoá của bộ test cần LM duyệt (sheet "Bộ test tuần 3") |
| Sheet tuần 3 (nhật ký, cấu hình baseline, sửa nhãn dev, bộ test) còn trống; bộ test chạy trước khi LM duyệt | Đã chuẩn bị nội dung cho 4 sheet; điền vào SharePoint để LM duyệt |
| Commit gom hàng trăm file log `runs/` | `runs/` đưa vào `.gitignore` và bỏ khỏi git; bảng kết quả vẫn ở `results/`. Tách commit code, cấu hình và kết quả |

## 8. Chốt cấu hình trên đủ 21 câu dev (tuần 4, thứ 2)

Mỗi cấu hình chạy 2 lần trên cùng máy và cùng index 974 chunk. Bảng từng câu: `results/full_dev_compare.md` (tạo bằng `python compare_full_dev.py`).

| | Cấu hình | Từ khoá | Giám khảo | Đúng (có chấm tay) | Đúng **và** đúng ngôn ngữ | hit@1 | MRR | s/câu (2 lần) |
|---|---|---|---|---|---|---|---|---|
| a | baseline v2 | 17 | 18 / 17 | 18 | **10** | 0.778 | 0.861 | 18.5 / 22.7 |
| **b** | **v5 + language_guard** | 17 | 17 | 18 | **18** | 0.778 | 0.861 | 22.2 / 19.7 |
| c | b + rerank | 18 | 18 | 19 | **19** | 1.000 | 1.000 | 36.4 / 33.4 |
| d | b + decompose_v2 | 16 | 19 | 17 | **17** | 0.778 | 0.861 | 33.0 / 30.4 |

**Câu được cứu và câu bị hỏng** (tính theo "đúng và đúng ngôn ngữ"):

| So sánh | Cứu | Hỏng | direct (12) | not_in_docs (3) |
|---|---|---|---|---|
| b so với a | 1, 2, 8, 10, 11, 14, 15, 18 | không có | 7 → 12 | 2 → 3 |
| c so với a | 1, 2, 6, 8, 10, 11, 14, 15, 18 | không có | 7 → 12 | 2 → 3 |
| c so với b | 6 | không có | 12 → 12 | 3 → 3 |
| d so với b | không có | 7 | 12 → 12 | 3 → 3 |

**Quyết định: chọn b.** `config.yaml`: `prompt_version: v5`, `language_guard: "on"`, `rerank: false`, `decompose: false`.

- **v5 + language_guard: bật.** Không làm hỏng câu nào. Cả 8 câu được cứu trước đây đúng nội dung nhưng sai ngôn ngữ, nên cải thiện này là về ngôn ngữ, không phải về độ chính xác của nội dung (a và b cùng 18/21).
- **Rerank: tắt.** Truy xuất tốt hơn rõ (hit@1 0.778 → 1.000) nhưng câu trả lời chỉ hơn 1 câu (câu 6), thấp hơn ngưỡng 2 câu đặt trước khi chạy. Mỗi câu chậm thêm khoảng 14 giây. Trên 21 câu, 1 câu chưa đủ để phân biệt với nhiễu. Nên đo lại khi bộ dev có thêm câu multi.
- **decompose_v2: tắt.** Lấy được đoạn FTC cho câu 21 nhưng câu trả lời vẫn thiếu ý, và làm hỏng câu 7 (nói tài liệu không có tỷ lệ 3%).
- **Còn sai với cấu hình b:** câu 6 (thiếu đoạn "15,000 THB"), 19 (thiếu điều kiện 12 tháng, 1.250 giờ, 75 dặm), 21 (không lấy được đoạn FTC).

**Độ tin cậy của các số này**
- Hai lần chạy của b, c, d chỉ khác chữ ở câu 19, và câu đó sai ở cả hai lần. Với a, câu trả lời giống hệt; riêng giám khảo đổi ý ở câu 18.
- Giám khảo sai ở 3 kiểu: tin câu "tài liệu không có" (câu 6), chấm sai một câu trả lời đúng hoàn toàn (câu 11 của b), và khen câu trả lời thiếu ý (câu 21 của d).
- Điểm chấm tay nằm ở `results/hand_grades_week4.csv`, hiện do Claude chấm thay và cần người xem lại. Câu 2 và 7 là hai câu ở ranh giới; đổi cách chấm chúng thì b và c thay đổi như nhau nên quyết định không đổi.
- Cột "đúng ngôn ngữ" dùng chung hàm với language_guard. Kiểm tra độc lập bằng LLM cũng cho 21/21 với b, c, d.
- Bộ test không chạy lại, để giữ nó là dữ liệu chưa dùng để chọn cấu hình.

## 9. Bộ dev 25 câu và các lỗi tìm ra khi chạy thật (tuần 4, thứ 6)

**25 câu, 2 lần, cấu hình đã chốt, DOCX cắt đều 500 ký tự** (`results/report.md`): từ khoá 19/25 ở cả hai lần; tính cả chấm tay (câu 2, 7, 11 đúng) là 20/25; ngôn ngữ 25/25; not_in_docs 4/4. Sai: 6, 19, 21, 23, 24. Điểm chấm tay do Claude đề xuất, cần người xem lại.

Thêm 3 file Word không làm đổi truy xuất của 21 câu cũ (hit@1 0.778, MRR 0.861).

| Lỗi | Nguyên nhân | Đã sửa | Sau khi sửa |
|---|---|---|---|
| Câu 24 sai | Chunk cắt ngang câu có "at least annually" | `docx_chunker: recursive` | Đúng |
| Câu 23 sai | Chunk cắt đôi hàng của bảng | `docx_chunker: recursive` | **Vẫn sai**: hàng "party" giờ nguyên vẹn nhưng không nằm trong 4 chunk lấy về |
| "And what is that person responsible for?" không được viết lại | Prompt v1 cho phép giữ nguyên quá dễ | `rewrite_v2`: xác định từ đó chỉ ai trước, rồi mới viết | 4/4 câu nối tiếp được viết lại đúng; câu đổi chủ đề được giữ nguyên |
| Mỗi lần gọi chậm thêm 2 giây | `localhost` trên Windows | `127.0.0.1` | Embedding 2,09 → 0,07 giây; cả câu p50 18,8 → 16,2 giây |

**Sau khi sửa chỉ chạy lại 4 câu DOCX** (3/4 đúng) và truy xuất của 21 câu cũ (không đổi). Chưa chạy lại đủ 25 câu, nên chưa ghi điểm tổng mới.

**Bài học từ câu 23:** chấm truy xuất theo mục báo hit@1 = 1 dù chunk chứa đáp án không được lấy về, vì cả bảng nằm trong cùng một mục. Muốn thấy lỗi này phải chấm theo `chunk_id`.
