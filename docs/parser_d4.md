# Ngày 4 · Tách cấu trúc và gán nhãn hợp đồng

Ngày 20/12/2026, quy trình đã tách **591 điều của 10 văn bản** và **220 điều của bản hợp nhất** dùng để đối chiếu. Đã soạn 25 nhãn dự thảo đầu tiên. Chưa dùng dữ liệu này làm tập huấn luyện, tập đánh giá chính thức hay căn cứ tư vấn.

## Kết quả trên bản lưu ngày 3

Nguồn là [bản lưu đã đối chiếu](source_checks_d3.csv) `20261220T063505Z-021080f772`. Lần chạy `20261220T090836Z-81d5efadf3` dùng 13 PDF của 11 văn bản, trong đó Nghị định 145 và Nghị định 399 có hai phần mỗi văn bản. Ưu tiên bản chữ Công báo đã kiểm tra, dùng bản gốc khi không có bản bổ sung. [Bảng kết quả từng văn bản](parser_checks_d4.csv) lưu SHA-256 của chữ đầu vào đã chuẩn bị và JSONL.

| Phạm vi | Điều | Khoản | Điểm | Phụ lục |
| --- | ---: | ---: | ---: | ---: |
| Bộ luật Lao động 2019 | 220 | 638 | 267 | 0 |
| 9 nghị định | 371 | 1.512 | 2.036 | 15 |
| Bản hợp nhất 18, chỉ đối chiếu | 220 | 639 | 265 | 0 |

Các dãy số điều khớp số lượng dự kiến, không đứt quãng hoặc trùng. Ghép theo thứ tự 6.359 đoạn, bao gồm cả tiêu đề, phần mở đầu, chữ ký và phụ lục, khôi phục đúng `prepared.txt` của 11/11 văn bản. Đã kiểm tra từng vị trí ký tự, trang bắt đầu và kết thúc, mã băm từng đoạn và từng tệp trích xuất. Đây là kiểm tra bảo toàn bản chữ sau xử lý. Phần chữ trích từ PDF có thể thiếu nội dung ảnh, chú thích hoặc bố cục bảng.

## Các điểm cần rà soát

- [Nghị định 145/2020](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-145-2020-nd-cp-32732.htm) có tiêu đề Chương XI và Mục 2 lặp lại ở đầu tệp thứ hai. Khi cả đường dẫn lẫn tiêu đề trùng, parser giữ phần lặp dưới dạng `continuation`. Trang PDF 11 của tệp này lại in Chương XI với tên khác trước Điều 114. Giữ nguyên số chương và đánh dấu 234 đoạn thuộc hai phần cùng tên số, từ Điều 92 đến 115. Trang PDF 16 và 17 là biểu mẫu xoay ngang chưa có lớp chữ hữu dụng.
- [Nghị định 283/2026](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-283-2026-nd-cp-470103/67206.htm) có các điểm a, b, c ngay sau đoạn dẫn Điều 1, sau đó là khoản 2. Đã đối chiếu hai trang Công báo và trang đầu bản ký. Gắn ba điểm trực tiếp vào Điều 1, không tạo khoản 1. Đánh dấu 5 đoạn.
- Tổng cộng **239 đoạn thuộc phạm vi 25 điều** có `needs_review=true` và `embedding_text=null`. Các đoạn vẫn được lưu để đối chiếu. Cần giải quyết tên chương và cách viện dẫn trước khi lập chỉ mục. Không dùng bản hợp nhất làm một nguồn truy xuất trùng lặp.
- [Bản hợp nhất 18](https://congbao.chinhphu.vn/van-ban/van-ban-hop-nhat-so-18-vbhn-vpqh-468971.htm) có số chú thích dính vào ký hiệu ở các Điều 59, 61, 139, 154. Chỉ điều chỉnh nhận diện tại đúng vị trí trong bản này. Chuỗi trích dẫn giữ nguyên. Ảnh trang PDF 18 cho thấy khoản 2 Điều 42 không in ký hiệu a, b như bản gốc nên số điểm hai bản khác nhau.
- Phụ lục được giữ tách biệt nguyên khối để không đưa số điều của biểu mẫu vào văn bản chính. Tách ô bảng, làm rõ ảnh xoay và bổ sung bản chữ cho hai luật 52 và 57 là công việc tiếp theo. Chưa xác nhận hiệu lực riêng của mọi điều khoản.

## Quy tắc lưu và chạy lại

Dùng Python của dự án và `pdftotext` có sẵn trong PATH, hỗ trợ `-layout -enc UTF-8`. Chạy tại thư mục gốc với chỉ mục đã tải kèm `--supplements` như [hướng dẫn tải nguồn](../README.md). Tên thư mục đầu ra thay đổi sau mỗi lượt.

```powershell
.\.venv\Scripts\python.exe -m src.ingestion.parse_snapshot data/raw/20261220T063505Z-021080f772/index.json
.\.venv\Scripts\python.exe -m pytest -q tests/test_legal_parser.py tests/test_contract_labels.py
```

Trong `data/processed/day4/<run_id>/`, chỉ dùng lượt có `report.json` được ghi sau khi kiểm tra xong. Mỗi thư mục văn bản chứa các tệp sau.

- `*.pdf.txt` giữ nguyên kết quả trích của từng PDF. `prepared.txt` chuẩn hóa ngắt trang, bỏ đầu trang Công báo, số trang đã nhận diện và lời báo chuyển tập. `pages.json` ánh xạ từng khoảng ký tự về tệp nguồn và trang PDF tính từ 1.
- `blocks.jsonl` lưu các đoạn không chồng lấn theo thứ tự nguồn. Khoảng `[start, end)` tính theo ký tự Unicode trong bản đã chuẩn bị. `first_page_index` và `last_page_index` trỏ vào `pages.json` từ 0. `content_hash` là SHA-256 của `verbatim_text` mã hóa UTF-8.
- Đoạn cha giữ tiêu đề và phần dẫn trước con đầu tiên. Khi lấy toàn bộ khoản, ghép thêm các điểm có cùng tiền tố `hierarchy_path`. `embedding_text` chỉ dùng cho truy xuất và có tiền tố gồm số hiệu, đường dẫn, khoảng hiệu lực cấp văn bản. Không dùng tiền tố để trích luật. Số dạng `1.1.` trong bảng hoặc danh sách nội bộ được bảo toàn trong đoạn chứa nó, chưa gán cấp pháp lý riêng.

## 25 nhãn đầu tiên

Căn cứ được tra từ [Bộ luật Lao động 2019](https://congbao.chinhphu.vn/van-ban/nghi-quyet-so-45-2019-qh14-30232.htm) và so với bản hợp nhất. 25 tình huống giả lập thuộc 23 nhóm `contract_probation`, gồm 11 dễ, 10 trung bình và 4 khó. Có 22 câu `answer`, 2 câu `clarify`, 1 câu `abstain`. 14 câu cần một căn cứ, 8 câu cần nhiều căn cứ và 3 câu không cần truy xuất. Cả 29 ID tạm khác nhau đều khớp đường dẫn đã tách và hiệu lực cấp văn bản tại ngày áp dụng.

Bản nhãn lưu ngoài Git với `split=unassigned` và `review_status=draft`. Codex soạn nhãn. Gemini Web và Antigravity hỗ trợ rà trường hợp biên và quy tắc kiểm tra, không nhận nội dung 25 câu. Không phát hiện trùng văn bản sau chuẩn hóa, ID mẫu, ID nhóm hoặc họ diễn đạt với 22 câu pilot. Vẫn cần kiểm tra trùng ngữ nghĩa trước khi chia tập. Chưa có kết quả người duyệt độc lập hoặc số đo thời gian gán nhãn thủ công. Trang cục bộ `outputs/day4/human_review.html` cho phép bấm giờ 10 câu đầu mà không hiển thị đáp án dự thảo.

Lệnh kiểm tra tại máy có dữ liệu riêng và báo cáo đúng lần chạy như sau.

```powershell
.\.venv\Scripts\python.exe -m src.utils.check_contract_block data/processed/day4/20261220T090836Z-81d5efadf3/report.json data/eval/block_01_contract_probation.jsonl data/eval/pilot_d3/self_reviewed.jsonl
```

Sau khi tạo corpus, cần đối chiếu lại ID chính thức và duyệt nội dung pháp lý. Các kiểm tra tự động hiện tại chỉ xác nhận cấu trúc và phạm vi thời gian của văn bản.
