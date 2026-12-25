# Kịch bản demo tháng 1 (10 phút, qua giao diện chat)

## Chuẩn bị (làm trước 15 phút)

1. Mở Ollama. Chạy `python serve.py`, mở http://localhost:8502, thanh bên phải ghi "Sẵn sàng trả lời".
2. Hỏi một câu bất kỳ để Ollama nạp model (lần đầu chậm hơn hẳn), rồi bấm **Xoá hội thoại**.
3. Mở sẵn tab http://localhost:8001/docs và trang PR trên GitHub.
4. Phòng khi máy chậm hoặc lỗi: chụp sẵn màn hình câu trả lời của cả 5 câu.

## Diễn biến

| Phút | Việc | Nói gì |
|---|---|---|
| 0–1 | Giới thiệu | Hỏi đáp trên 17 tài liệu PDF và Word, chạy hoàn toàn trên máy. Câu trả lời phải có nguồn kiểm tra được. |
| 1–7 | Hỏi 5 câu bên dưới | Mỗi câu: đọc câu trả lời, mở nguồn, chỉ vào đoạn chứa đáp án. |
| 7–8 | Lọc tài liệu, nút Đúng / Sai | Chọn một file ở thanh bên rồi hỏi lại. Đánh giá được ghi vào `feedback.jsonl` để bổ sung bộ câu hỏi. |
| 8–9 | Số đo | Bộ dev 21 câu: đúng và đúng ngôn ngữ 10 → 18. Mở `results/full_dev_compare.md`. Vì sao tắt rerank: hơn 1 câu, chậm thêm 14 giây. |
| 9–10 | Còn yếu gì, làm gì tiếp | Câu ghép nhiều nguồn; bộ câu hỏi còn nhỏ. |

## 5 câu sẽ hỏi

| # | Câu hỏi | Để cho thấy | Đáp án đúng |
|---|---|---|---|
| 1 | Một subnet /26 có bao nhiêu host sử dụng được? | Hỏi tiếng Việt trên tài liệu tiếng Anh, nguồn "file + trang" | 62 |
| 2 | In the HHS Risk Management Plan template, who determines which risks require mitigation and contingency plans? | **DOCX**: nguồn là "file + mục", đáp án nằm trong bảng | The risk owner |
| 3 | And what is that person responsible for? | **Câu hỏi nối tiếp**, hỏi ngay sau câu 2: chỉ vào dòng "Câu đã tìm" | Theo dõi, kiểm soát và cập nhật trạng thái của rủi ro |
| 4 | What is the name of the CEO of Northwind Coffee Co.? | **Không có trong tài liệu**: nói không biết, không hiện nguồn | I don't know... |
| 5 | What is the overtime pay rate on public holidays at Northwind, and what is the yearly limit for training courses? | **Câu còn trả lời sai** | 2 lần lương giờ; 15,000 THB mỗi năm |

**Vì sao câu 5 sai:** đáp án nằm ở hai trang. Truy xuất lấy được đoạn "2 times" nhưng không lấy được đoạn "15,000 THB". Model 7B thấy thiếu một nửa thì trả lời "không biết" cho cả câu, dù prompt yêu cầu trả lời phần có. Bật rerank thì câu này đúng (đo tuần 4), nhưng mỗi câu chậm thêm khoảng 14 giây.

Câu 1, 4, 5 đã đo nhiều lần trên bộ dev. **Câu 2 và 3 cần thử trước trên máy sẽ demo**; nếu câu 3 bị viết lại sai ý thì đổi sang: "What is the risk owner responsible for?".

## Câu LM có thể hỏi

- **Từ một file tới câu trả lời có nguồn đi qua những bước nào?** Đọc file → cắt chunk kèm file, trang / mục → embedding → lưu Chroma → embedding câu hỏi → tìm 4 chunk gần nhất → ghép prompt → LLM viết, ghi số [n] → [n] nối về file và trang.
- **Sao biết câu trả lời đúng?** Bộ dev có đáp án và nguồn đúng; chấm bằng từ khoá và LLM, hai bên lệch nhau thì chấm tay.
- **Vì sao không dùng LangChain?** Để hiểu từng bước. Đổi lại phải tự viết và tự test nhiều hơn.
- **Đưa cho nhiều người dùng thì thiếu gì?** Đăng nhập, Chroma server thay cho thư mục, LLM phục vụ nhiều yêu cầu cùng lúc, đưa lên Docker.
