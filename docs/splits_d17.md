# Ngày 17 · Rà trùng và chia bộ đánh giá

Ngày 21/12/2026. Đã xuất bốn tệp riêng trong `data/eval/splits_d17/`. Cả bốn đạt [mức tối thiểu đã định trước](../configs/heldout_provisions.json) trên năm trục. Tất cả 300 nhãn đã được AI rà soát, **0 nhãn được người duyệt độc lập**. Ngày 18 mới lập manifest và khóa hai tập phát hành. Trước đó cũng chỉ dùng hai tập phát triển để thử nghiệm.

| Tập | Câu | Nhóm tình huống | Mục đích |
| --- | ---: | ---: | --- |
| Dev | 120 | 101 | Chọn cấu hình và phân tích lỗi |
| Blind Test | 120 | 91 | Đánh giá cuối cùng |
| Dev Adversarial | 30 | 30 | Thử ngoại lệ và thời điểm trong quá trình phát triển |
| Release Adversarial | 30 | 30 | Kiểm định cuối cùng cùng Blind Test |

## Từ bản Ngày 15 đến bản Ngày 17

- Giữ nguyên bản 300 câu ban đầu. Cách ly 16 câu có nguy cơ lặp tình huống với ví dụ công khai, pilot hoặc giữa các nhóm dự kiến, kể cả các thành viên liên quan của nhóm cũ. Thay bằng 16 câu có mã mới. Các vị trí thử thách giữ đúng phía phát triển hoặc phát hành đã dự kiến từ Ngày 13–14.
- Codex rà các cặp theo sự kiện, yếu tố thay đổi quy tắc, yêu cầu và căn cứ. Sau hai lượt sàng lọc có 134 cặp khác nhau. Trong đó 35 cặp liên quan đến câu đã cách ly, 31 cặp được giữ chung nhóm, 68 cặp có khác biệt thực chất. Số cặp do người rà tay là **0**. Nhật ký riêng giữ lý do từng quyết định.
- Qwen2.5-7B-Instruct Q4_K_M chạy tại máy trên 16 nhãn thay thế, gắn cờ 14. Codex đối chiếu lại cả 14, lưu bất đồng và lý do giữ nhãn. Một số nhận xét của Qwen nhầm việc câu hỏi thiếu thông tin với lỗi của đáp án hỏi lại. Đã tính lại 5 kết quả số học và kiểm tra toàn bộ mã căn cứ, kể cả 7 mã trong nhóm mới. Các quy tắc trong chương trình chỉ kiểm tra dữ liệu mẫu.
- Nguồn đối chiếu cho nhóm mới gồm [Bộ luật Lao động 2019](https://datafiles.chinhphu.vn/cpp/files/vbpq/2019/12/45.signed.pdf#page=46), [bản đối chiếu quy định về nghỉ hằng năm](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/02/18-vbhn-vpqh.pdf#page=43) và [Nghị định 145/2020/NĐ-CP](https://congbao.chinhphu.vn/tai-ve-van-ban-so-145-2020-nd-cp-32732-33806?format=pdf#page=51). Các nhận định pháp lý vẫn cần thẩm định độc lập.
- Bản đầu có 271 nhóm tình huống và 300 họ diễn đạt. Bản mới có **252 nhóm và 290 họ**. [Chương trình chia tập](../src/utils/split_eval.py) nối các câu có chung một trong hai khóa, kể cả liên kết bắc cầu. Không nhóm hay họ nào xuất hiện ở hai tập. Sau khi mở rộng theo nhóm, 24 câu chỉ được xếp vào Blind Test. Trong đó 16 câu có toàn bộ căn cứ thuộc danh sách 15 điều dành riêng, gồm ít nhất hai câu cho mỗi chủ đề lõi.

## Rà câu chữ và ngữ nghĩa

[Bộ sàng lọc](../src/utils/split_audit.py) chuẩn hóa NFKC, gộp chữ hoa và thường, chỉ giữ chữ và số khi so khớp chính xác. Có 0 cặp trùng chính xác ở cả hai lượt. Để tìm câu đổi số liệu, chương trình thay dãy chữ số bằng ký hiệu chung rồi tính hệ số Dice trên các cụm bốn ký tự. Đồng thời BGE-M3 mã hóa toàn bộ câu hỏi và tính cosine từng cặp trên máy.

Đưa vào danh sách rà nếu có trùng chính xác, Dice từ 0,45 hoặc cosine từ 0,78 trong bộ đánh giá và 0,75 khi đối chiếu bên ngoài. Đây là ngưỡng sàng lọc do nhóm thực hiện chọn cho lần rà này. Bản đầu có 130 cặp được gắn cờ, bản sau có 99. Các cặp xuất hiện ở cả hai lượt chỉ tính một lần khi tổng hợp. Đã so sánh với 22 câu pilot và 78 chuỗi công khai lấy từ hướng dẫn, ví dụ truy xuất và kiểm thử trong kho. Không đưa bộ kiểm định giả lập Ngày 16 vào tập chấm.

| Phạm vi bản sau | Số cặp | Trung vị | P95 | P99 | Cao nhất |
| --- | ---: | ---: | ---: | ---: | ---: |
| Trong 300 câu | 44.850 | 0,5102 | 0,6368 | 0,7035 | 0,9344 |
| Giữa các tập khác nhau | 29.700 | 0,5061 | 0,6294 | 0,6948 | 0,8182 |
| Dev với Blind Test | 14.400 | 0,5204 | 0,6467 | 0,7088 | 0,8171 |
| Dev Adversarial với Release Adversarial | 900 | 0,5056 | 0,6410 | 0,7268 | 0,8056 |
| So với pilot | 6.600 | 0,5048 | 0,6316 | 0,6978 | 0,8373 |
| So với ví dụ công khai | 23.400 | 0,4468 | 0,5821 | 0,6465 | 0,8002 |

Các dòng có giao nhau. Hai câu cùng chủ đề có thể gần nhau dù phải áp dụng hai quy tắc khác nhau. Ngược lại, cách diễn đạt rất khác có thể che một tình huống trùng. Các kết quả trên chưa chứng minh đã loại mọi rò rỉ ngữ nghĩa. Cần rà lại độc lập khi có dữ liệu huấn luyện, giữ kín nội dung hai tập phát hành.

## Phân tầng thực tế

Mỗi ô liệt kê số câu theo thứ tự ở cột đầu. Kết quả kiểm tra từng ngưỡng nằm trong phép kiểm tự động. Thống kê được lưu riêng trong `audit.json`.

| Trục và thứ tự | Dev | Blind Test | Dev Adv | Release Adv |
| --- | --- | --- | --- | --- |
| Hợp đồng, lương, nghỉ, chấm dứt, BHXH, BHTN, đa chủ đề, ngoài phạm vi | 18/20/20/21/19/14/2/6 | 21/17/17/20/18/19/2/6 | 3/7/1/3/7/6/2/1 | 3/8/2/4/5/6/1/1 |
| Dễ, vừa, khó | 37/53/30 | 37/50/33 | 0/8/22 | 0/8/22 |
| Một, nhiều, không cần căn cứ | 46/47/27 | 44/48/28 | 6/14/10 | 4/14/12 |
| Hiện tại, lịch sử, chuyển tiếp, chưa hiệu lực, thiếu ngày, ngoài thời gian, không áp dụng | 96/4/3/2/3/3/9 | 94/6/4/1/3/3/9 | 8/3/9/2/2/2/4 | 8/3/9/2/2/2/4 |
| Trả lời, tính, hỏi lại, từ chối, ngoài phạm vi, chuyển chuyên gia | 91/2/13/5/6/3 | 89/3/16/3/6/3 | 20/0/3/3/1/3 | 18/0/5/3/1/3 |

## Chạy lại trước khi khóa

**Cập nhật Ngày 18.** Bản v1 đã khóa. Các lệnh tái tạo dữ liệu bên dưới chỉ áp dụng cho giai đoạn trước khi khóa. Hiện dùng [lệnh kiểm tra bản v1](freeze_d18.md) để đối chiếu mà không cần mở nhãn phát hành.

Dùng seed `20261217`. Với các nhóm thông thường, thuật toán thử 12.000 thứ tự bằng bộ sinh số cục bộ, loại phương án thiếu chỉ tiêu và chọn phương án có tổng bình phương chênh lệch giữa hai tập chia cho tổng số câu của từng hạng mục thấp nhất trong các phương án đã thử.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_split_eval.py
.\.venv\Scripts\python.exe -m src.utils.split_audit
.\.venv\Scripts\python.exe -m src.utils.split_eval
```

Kiểm thử dùng dữ liệu giả. Hai lệnh sau yêu cầu dữ liệu riêng, gồm bản Ngày 15, pilot, danh sách dự kiến, corpus, biên bản trong `data/eval/review_d17/` và vector trong `outputs/day17/`. Nếu cần tạo lại vector, dùng `--encode outputs/day12/cuda/Scripts/python.exe` với lệnh thứ hai. Lệnh cuối mặc định đọc lại bốn tệp và so với kết quả tính lại. Để xuất bản sao trước khi khóa, thêm `--write --dest data/eval/splits_d17_replay` với thư mục chưa tồn tại. Không ghi đè bản cũ.

BGE-M3 và Qwen chạy trên RTX 3050 Laptop. Gemini qua Antigravity chỉ gợi ý tình huống kiểm thử thuật toán chung. Không gửi câu đánh giá cho dịch vụ này trong Ngày 17. [Sổ tài nguyên](../logs/compute_budget.csv) ghi các lượt GPU cục bộ. Ngày 17 dùng 0 CU Colab và 0 giờ Kaggle.
