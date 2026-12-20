# Ngày 7 · Chia đoạn, định danh và kiểm tra phiên bản

Ngày 20/12/2026, từ [kết quả kiểm định ngày 6](parser_completeness_d6.md), hệ thống đã tạo **7.584 mảnh** từ 7.540 đơn vị có mã phiên bản. Trong đó có 7.468 đoạn luật và 72 mục địa bàn của ba phụ lục lương. Có 34 đơn vị dài phải tách thành nhiều mảnh. [Số liệu từng văn bản](chunk_checks_d7.csv) ghi riêng trường hợp bị giữ lại. Bản hợp nhất chỉ dùng để đối chiếu.

## Định danh và hiệu lực

- `provision_id` dựa trên số hiệu, điều, khoản và điểm. Ví dụ `45-2019-QH14_D35_K1`. Ký tự `đ` mã hóa thành `dd`. Khi thêm tiền tố điểm `_d`, điểm d có đuôi `_dd` và điểm đ có đuôi `_ddd`. Mục địa bàn có đuôi `_PL_1`, `_PL_2`… theo thứ tự trong từng phụ lục.
- Phiên bản đầu thêm `_v1`, mỗi mảnh thêm `_c01`, `_c02`… Hàm dùng chung trong [settings.py](../configs/settings.py) tạo UUIDv5 từ `version_id + ":" + chunk_id`. Đường dẫn, mã băm nguồn, mốc trang và khoảng ký tự giúp truy ngược từng mảnh. Một khoản có điểm con chỉ chứa đoạn dẫn trong mảnh của chính nó. Khi lấy cả khoản cần lấy thêm các điểm theo `parent_provision_id`, giữ thứ tự `start` và lọc theo phiên bản áp dụng.
- Giới hạn mặc định là 1.200 ký tự Unicode mỗi mảnh, ưu tiên cắt theo dòng và khoảng trắng. Ghép theo thứ tự nguồn khôi phục đúng chữ của từng đơn vị. Chuỗi cho embedding có thêm tiêu đề và hiệu lực. Chỉ dùng `verbatim_text` để trích dẫn.
- Kiểm tra ngày theo `valid_from <= ngày áp dụng < valid_to`. Đầu cuối trống là khoảng mở. Mốc xác minh nguồn trong manifest là 19/12/2026. Lượt này dùng khoảng hiệu lực **cấp văn bản**, đánh dấu `temporal_scope=document`. Mã `v1` ghi nhận bản đầu của dữ liệu đã nhập. Các sửa đổi từng điều vẫn cần đối chiếu.
- Có 43 đoạn thuộc các điều mang tiêu đề chuyển tiếp. Trường `transitional_rules` lưu dấu nguồn và trạng thái chờ diễn giải. Hàm `candidates` có thể giữ riêng phiên bản đã hết hiệu lực khi được chỉ định làm căn cứ chuyển tiếp. Chưa tự suy ra ngoại lệ cho từng hồ sơ.
- Có thể truyền `--versions` với tệp JSON ánh xạ từng `provision_id` sang `number`, `valid_from`, `valid_to` và `provision_hash` đã rà. Hệ thống từ chối mã lạ, chữ nguồn khác mã băm hoặc khoảng vượt hiệu lực văn bản. Sổ SQLite trong thư mục đầu ra lưu định danh và mã băm của các mảnh. Khi chạy lại cùng thư mục, thay nội dung, ranh giới hoặc khoảng ngày của phiên bản đã ghi sẽ bị chặn. Không tự đóng phiên bản đang mở khi có sửa đổi mới. Phải rà lại mốc kết thúc và lập bộ dữ liệu mới khi điều chỉnh lịch sử.

## Đối chiếu 252 đoạn bị giữ trước đó

| Nguồn | Xử lý ở bước chia đoạn |
| --- | --- |
| [NĐ 145/2020](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-145-2020-nd-cp-32732.htm) | Công báo phần 1 trang PDF 82 và phần 2 trang PDF 11 cùng ghi Chương XI trước Điều 92 và 114. Giữ đường dẫn gốc, bỏ nhãn chương gây nhầm trong tiêu đề truy xuất. Đã đưa vào 226 đoạn của Điều 92–115, giữ 8 tiêu đề làm ngữ cảnh. |
| [NĐ 283/2026](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-283-2026-nd-cp-470103/67206.htm) | Hai trang đầu bản ký và Công báo cho thấy các điểm a, b, c theo ngay đoạn dẫn Điều 1, sau đó là khoản 2. Đưa vào 5 đoạn. Gắn điểm trực tiếp vào Điều 1, không bổ sung số khoản. |
| 20 trang OCR | Tiếp tục giữ riêng 13 đoạn gồm 12 đoạn của Luật 52 và 57 năm 2026 cùng một phụ lục chứa hai biểu mẫu xoay ngang. |

Hai ngoại lệ chỉ áp dụng khi mã SHA-256 của tệp đoạn khớp bản đã rà và đường dẫn đúng phạm vi. Cờ `numbering_note` lưu lý do. Việc rà xác nhận cách định danh. Bản lưu ngày 5 và cảnh báo gốc được giữ nguyên.

## Kết quả thử nghiệm

Hai lượt thành công cho cùng SHA-256 của `chunks.jsonl` là `fa4b35b63f4a28c90edc13ffdb8d19ee7a5b67816f176a628495560fb36ff1c4`. Đã đối chiếu nội dung của từng mảnh với khoảng ký tự trong bản chữ và kiểm tra mã cha. Một lượt trung gian dừng vì thiếu mã văn bản ở mục địa bàn. Đã sửa và thêm kiểm thử hồi quy.

Ghi 7.584 ID vào Qdrant trong bộ nhớ, sau đó ghi lại theo thứ tự đảo ngược. Cả hai lần đều còn 7.584 điểm, khớp mã mảnh và mã băm. Thử riêng với hai phiên bản giả của cùng một điều khoản cũng giữ nguyên bản cũ. Vector giả hai chiều chỉ dùng để thử thao tác ghi. Chưa tạo embedding thật. Kiểm tra hai mốc 01/01/2026 và 01/01/2027 cho thấy bộ lọc đổi đúng bộ phụ lục lương theo ngày.

## 30 câu về chấm dứt hợp đồng

30 câu thuộc 27 nhóm, gồm 10 dễ, 15 trung bình, 5 khó. Có 25 câu trả lời trực tiếp, 2 phép tính, 2 câu cần hỏi thêm và 1 câu ngoài phạm vi thời gian. Hai phép tính kiểm tra hai phía của mốc 6 tháng lẻ bằng `Decimal`, với điều kiện hưởng và thời gian sau khấu trừ đã xác định. Nguồn đối chiếu gồm [Bộ luật Lao động](https://congbao.chinhphu.vn/tai-ve-van-ban-so-45-2019-qh14-30232-29070?format=pdf#page=16), [bản hợp nhất](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/02/18-vbhn-vpqh.pdf#page=15) và [hướng dẫn làm tròn thời gian tính trợ cấp](https://chinhsachonline.chinhphu.vn/quy-dinh-lam-tron-khi-tinh-thoi-gian-huong-tro-cap-thoi-viec-94176.htm).

Đợt mới dùng 36 mã căn cứ khác nhau. Cả 105 câu dùng 114 mã, tất cả đều có trong đầu ra và khớp ngày áp dụng theo khoảng đã nhập. Kiểm tra này chưa xác nhận tính đầy đủ của lập luận pháp lý. Codex soạn nhãn. Gemini Web và Antigravity góp ý kiểm thử bằng dữ liệu giả. Các nhãn vẫn là dự thảo, lưu riêng tại máy và chưa chia tập.

## Chạy lại tại máy

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.ingestion.chunker data/processed/day5/20261220T112146Z-d27032bfb0/report.json data/raw/20261220T063505Z-021080f772/index.json
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_contract_block data/processed/day5/20261220T112146Z-d27032bfb0/report.json data/eval/block_01_contract_probation.jsonl data/eval/pilot_d3/self_reviewed.jsonl --wages data/eval/block_02_wage_overtime.jsonl --leave data/eval/block_03_leave.jsonl --termination data/eval/block_04_termination.jsonl --chunks data/processed/day7/20261220T114303Z-2abf2a441e/report.json
.\.venv\Scripts\python.exe -m pytest -q
```

Thay đường dẫn sau `--chunks` bằng báo cáo của lần chạy muốn kiểm tra. Chỉ dùng thư mục có `report.json`. Sổ `data/processed/day7/identities.sqlite` được dùng chung giữa các lượt trong cùng thư mục gốc. Toàn bộ kiểm thử dùng CPU tại máy, 0 CU Colab và 0 giờ GPU Kaggle.
