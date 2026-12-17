# Nhật ký thí nghiệm chunking

Tạo bởi `run_experiments.py` từ `results/experiments.csv` (dòng mới nhất của mỗi thí nghiệm), xếp theo MRR → hit@k → hit@1 → context ngắn hơn. Số trong ngoặc: chênh lệch so với baseline.

| # | Thí nghiệm | Thay đổi | Số chunk | Độ dài TB | Context (ký tự) | hit@1 | hit@k | MRR | recall@k | Câu trượt | Thiếu nguồn |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | baseline | (baseline) | 974 | 444 | 1776 | 0.778 | 0.944 | 0.861 | 0.944 | 21 | - |
| 2 | overlap100 | overlap=100 | 1056 | 453 | 1812 | 0.833 (+0.055) | 0.889 (-0.055) | 0.861 (+0.000) | 0.861 (-0.083) | 14 21 | 18 |
| 3 | size800 | chunk_size=800, overlap=80 | 649 | 661 | 2644 | 0.778 (+0.000) | 1.000 (+0.056) | 0.856 (-0.005) | 0.944 (+0.000) | - | 18 21 |
| 4 | recursive300 | chunker=recursive, chunk_size=300, overlap=30 | 1880 | 232 | 928 | 0.778 (+0.000) | 0.944 (+0.000) | 0.852 (-0.009) | 0.917 (-0.027) | 14 | 21 |
| 5 | recursive800 | chunker=recursive, chunk_size=800, overlap=80 | 691 | 622 | 2488 | 0.778 (+0.000) | 0.944 (+0.000) | 0.852 (-0.009) | 0.917 (-0.027) | 21 | 18 |
| 6 | recursive500 | chunker=recursive | 1098 | 396 | 1584 | 0.778 (+0.000) | 0.889 (-0.055) | 0.833 (-0.028) | 0.861 (-0.083) | 14 21 | 19 |
| 7 | overlap0 | overlap=0 | 915 | 432 | 1728 | 0.778 (+0.000) | 0.889 (-0.055) | 0.833 (-0.028) | 0.861 (-0.083) | 14 21 | 18 |
| 8 | size1200 | chunk_size=1200, overlap=120 | 459 | 922 | 3688 | 0.667 (-0.111) | 0.944 (+0.000) | 0.796 (-0.065) | 0.889 (-0.055) | 14 | 18 21 |
| 9 | size300 | chunk_size=300, overlap=30 | 1553 | 280 | 1120 | 0.667 (-0.111) | 0.889 (-0.055) | 0.755 (-0.106) | 0.861 (-0.083) | 14 21 | 18 |

## Giả thuyết (ghi trước khi chạy)

- **baseline**: Phải ra lại số của baseline tuần 2 trên bộ dev (hit@1 ≈ 0.61, hit@4 ≈ 0.94, MRR ≈ 0.77); nếu khác là có gì đó thay đổi ngoài ý muốn.
- **overlap100**: Ít bị cắt rời đáp án hơn -> MRR tăng nhẹ; số chunk tăng khoảng 12%, nhiều chunk gần trùng nhau trong top-k.
- **size800**: Mỗi chunk chứa nhiều ý hơn -> câu multi nằm cùng trang (19) dễ đủ ý hơn, hit@4 giữ hoặc tăng; hit@1 có thể giảm vì vector bị 'pha loãng'.
- **recursive300**: So với size300 (fixed): MRR tăng vì câu không bị cắt giữa chừng; vẫn có nhược điểm của chunk nhỏ ở câu multi.
- **recursive800**: So với size800 (fixed): tốt hơn hoặc bằng; nếu tốt nhất bảng thì là ứng viên cho cấu hình mới.
- **recursive500**: Chunk kết thúc ở cuối câu nên ý trọn vẹn hơn -> hit@1 và MRR tăng so với fixed 500/50; số chunk tăng nhẹ vì chunk thường ngắn hơn 500.
- **overlap0**: Câu có đáp án nằm ngay chỗ cắt bị mất -> hit@k giảm nhẹ hoặc giữ nguyên; số chunk giảm khoảng 10%.
- **size1200**: hit@4 cao nhất (gần như cả trang là 1-2 chunk) nhưng context gấp 2.4 lần baseline; hit@1 / MRR có thể giảm ở câu cần chi tiết nhỏ (12, 13, 16).
- **size300**: Chunk nhỏ, ý tập trung -> hit@1 có thể tăng nhẹ; nhưng một trang thành nhiều chunk, top-4 dễ bị một trang chiếm -> recall câu multi (6, 7, 8, 18, 19) giảm.

Tốt nhất theo bảng: **baseline** ((baseline)). Chạy đủ (có trả lời + giám khảo) một lần:

```bash
python run_eval.py --chunker fixed --chunk-size 500 --overlap 50 --top-k 4 --questions eval/dev.jsonl
```
