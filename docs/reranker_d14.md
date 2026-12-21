# Ngày 14 · Xếp hạng lại và mở rộng căn cứ

Ngày 21/12/2026, [E4](../src/rag/reranker.py) xếp hạng lại danh sách E3 của [Ngày 13](retrieval_d13.md). [E5b và E5c](../src/rag/expansion.py) có hai công tắc độc lập để thêm điều khoản cha và lần theo dẫn chiếu.

[Bổ sung Ngày 15](router_d15.md) đã kiểm tra đủ 194 lượt vượt ngân sách trang đầu bằng các trang đọc tiếp độc lập và rà lại 30 câu của khối 10.

## Chạy trên hai GPU

Ba truy vấn kiểm tra công khai của Ngày 12, mỗi truy vấn lấy 25 đoạn từ E3 ở ngày 21/12/2026. Đầu vào gồm 75 cặp, 10.223 token trước khi đệm, cùng SHA-256 `8fda2ede36f63a539aea1c5c7b3111f9fb8d31ae4052aba35410611a1c8f7247`. Chỉ câu thử và nội dung các đoạn công khai được đưa vào script Kaggle riêng tư.

| GPU | PyTorch | Transformers | Chấm 75 cặp | Đỉnh cấp phát | Đỉnh dự trữ |
| --- | --- | --- | ---: | ---: | ---: |
| RTX 3050 Laptop | 2.7.1+cu128 | 4.52.4 | 1,317 giây | 1.120 MiB | 1.148 MiB |
| Tesla T4 trên Kaggle | 2.11.0+cu130 | 5.20.2 | 1,578 giây | 1.121 MiB | 1.152 MiB |

Dùng [BAAI/bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3/tree/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e) FP16, lô 4. PyTorch đo bộ nhớ trên một GPU. Thời gian chấm gồm tách token và suy luận, không gồm tải mô hình, khởi động, tìm kiếm hay mở rộng trên CPU. [Sổ tài nguyên](../logs/compute_budget.csv) ghi thời gian từ khi bắt đầu kiểm tra tệp mô hình đến khi chấm xong. Kaggle còn 29,91 giờ GPU sau lượt chạy. Colab không phát sinh CU.

Chênh lệch điểm thô lớn nhất là 0,013671875. Cả ba danh sách top 5 trùng khớp thứ tự giữa hai máy. Đây là kiểm tra khả năng chạy và tính nhất quán. Chưa đo mức cải thiện xếp hạng trên Dev. Phép đo đó thuộc Ngày 23.

### Giao diện

```python
from datetime import date
from src.rag.encode_queries import BGEEncoder
from src.rag.expansion import Expander
from src.rag.reranker import BGEReranker
from src.rag.vector_store import VectorStore

when = date(2026, 12, 21)
with VectorStore(encoder=BGEEncoder(), reranker=BGEReranker()) as store:
    top = store.search("Thời gian thử việc", when, "E4")
    extra = Expander.local(store).expand(top, when, parents=True, references=True)
    print(extra.tokens, extra.context)
```

Ví dụ trên cần môi trường có đủ thư viện tìm kiếm và CUDA. Khi tách môi trường, dùng lệnh kiểm tra ở cuối trang. E4 dùng truy vấn gốc chấm từng `embedding_text`, giữ điểm và thứ hạng E3, ưu tiên thứ tự E3 khi bằng điểm. Mặc định trả 5 đoạn. Giới hạn mặc định 1.024 token mỗi cặp. Cặp vượt giới hạn sẽ báo lỗi để bên gọi xử lý. Không tự cắt ngày hay điều kiện.

## Phần mở rộng trên CPU

| Câu thử | Chỉ cha | Chỉ dẫn chiếu | Cả hai | Token khi bật cả hai |
| --- | ---: | ---: | ---: | ---: |
| Thời gian thử việc | 3 | 6 | 9 | 541 |
| Tiền lương làm thêm giờ | 4 | 1 | 5 | 500 |
| Nghỉ hằng năm | 2 | 1 | 3 | 174 |

Ba cột giữa đếm phiên bản bổ sung. Tắt cả hai luôn trả phần bổ sung rỗng. Ngân sách 1.200 token chỉ dành cho phần thêm, tính lại bằng tokenizer Qwen v1 trên cả chuỗi gồm tiêu đề, ngày, mã quy tắc nếu có, dấu phân cách và nguyên văn. Bên gọi vẫn phải dành chỗ cho câu hỏi, các đoạn E4 và câu trả lời.

- Mặc định đi một bước. Mỗi bước ưu tiên ngoại lệ và điều kiện, chuyển tiếp, định nghĩa, văn bản hướng dẫn, các dẫn chiếu khác rồi điều khoản cha. Nhận diện điều kiện bằng từ khóa gần vị trí dẫn chiếu có thể bỏ sót ngữ cảnh.
- Dùng tập phiên bản đã thăm để chống lặp. Mỗi đích phải khớp duy nhất theo ngày. Bỏ qua cạnh chưa giải quyết, mơ hồ hoặc mới định vị. Chỉ dùng ngày khác nếu bên gọi truyền quy tắc chuyển tiếp đã xác nhận và đồ thị chấp nhận. Ngày đích được giữ cho bước kế tiếp.
- Kiểm tra riêng từng phiên bản ở ngày bắt đầu hiệu lực trên toàn bộ 7.540 phiên bản. Đã thêm 9.369 lượt, bỏ qua 194 lượt vì không đủ chỗ cho trọn đích, đỉnh 1.199 token. Các lượt bị bỏ qua có lý do trong `skipped`. Đây là số lần gặp khi duyệt từng nguồn, không phải số điều khoản khác nhau. Nếu thiếu ngoại lệ cần thiết, tầng trả lời phải kiểm tra lại độ đủ căn cứ.

## Khối 10

Đã bổ sung 30 tình huống gồm 18 câu chuyển tiếp, 4 câu có văn bản chưa hiệu lực, 2 câu thiếu ngày, 2 câu lịch sử, 2 câu hiện hành và 2 câu ngoài khoảng hỗ trợ. Đã kiểm tra 37 mã phiên bản. Câu có văn bản sắp hiệu lực dùng ngày ban hành và ngày hiệu lực trong manifest để nhận diện yếu tố gây nhiễu. Chỉ đưa căn cứ có hiệu lực vào tập bắt buộc.

Nguồn đối chiếu gồm [Luật BHXH 2024](https://vanban.chinhphu.vn/?classid=1&docid=211199&pageid=27160), [Nghị định 159/2025](https://vanban.chinhphu.vn/?classid=1&docid=214269&pageid=27160&typegroupid=4), [Luật Việc làm 2025](https://vanban.chinhphu.vn/?classid=1&docid=214560&orggroupid=1&pageid=27160), [Nghị định 374/2025](https://vanban.chinhphu.vn/?docid=216493&orggroupid=2&pageid=27160) và [Nghị định 283/2026](https://vanban.chinhphu.vn/?classid=1&docid=218871&orggroupid=2&pageid=27160). Các mốc lương tối thiểu được đối chiếu với [Nghị định 74/2024](https://vanban.chinhphu.vn/default.aspx?docid=210536&pageid=27160), [293/2025](https://vanban.chinhphu.vn/?classid=1&docid=215832&pageid=27160&typegroupid=4) và [399/2026](https://vanban.chinhphu.vn/?docid=220166&pageid=27160&typegroupid=4).

Đã thay một tình huống trùng câu cũ trước khi chốt bản nháp v2. Lượt rà theo lô của Qwen trả thiếu kết quả nên đã chạy riêng từng câu, kể cả câu thay thế. Qwen gắn cờ 19/30 câu cuối. Codex đối chiếu từng trường hợp và giữ đáp án của bản v2. Một số nhận xét của Qwen nhầm ngày, số văn bản hoặc nhầm yêu cầu gây nhiễu với câu trả lời. Giữ nhận xét và lý do xử lý tại máy. Gemini qua Antigravity chỉ góp ý tình huống kiểm thử thuật toán. Chưa có chuyên gia pháp lý duyệt độc lập.

Tổng 265 câu thuộc 236 nhóm tình huống. 21 câu vẫn dành riêng cho blind. Hai nhóm ứng viên thử thách đủ 30 câu mỗi nhóm và đạt các mức tối thiểu. Chưa ấn định split, chưa khóa dữ liệu. Trong 35 câu còn lại của hai tập thông thường, cần ít nhất 4 câu chuyển chuyên gia, 2 câu đa chủ đề, 2 câu chuyển tiếp và 2 câu có văn bản chưa hiệu lực. Các tiêu chí có thể cùng xuất hiện trong một câu. Ngày 17–18 còn phải rà trùng nghĩa, kiểm tra phân bổ theo nhóm và khóa các tập.

## Chạy lại trên máy

Giữ nguyên chỉ mục Ngày 12, tokenizer Qwen Ngày 10 và đồ thị đã rà. Đặt ba tệp `model.safetensors`, `config.json`, `tokenizer.json` từ bản ghim ở trên trong `outputs/day14/reranker`. Bộ chấm kiểm tra SHA-256 cả ba tệp trước khi nạp. Dùng lệnh dưới đây cho máy có môi trường CUDA riêng.

```powershell
$previous = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "outputs/day10/vendor"
    .\.venv\Scripts\python.exe -m src.utils.check_reranker --python outputs/day12/cuda/Scripts/python.exe --full
    .\.venv\Scripts\python.exe -m src.utils.check_reranker --cloud outputs/day14/kaggle/result.json --full
} finally {
    $env:PYTHONPATH = $previous
}
.\.venv\Scripts\python.exe -m src.utils.check_temporal
.\.venv\Scripts\python.exe -m pytest -q
```

Lệnh thứ hai dùng kết quả Kaggle đã tải về. Có thể thêm `--prepare` ở lệnh đầu để tạo lại script độc lập trong `outputs/day14/kernel`. Lệnh này không gửi tác vụ lên mạng. Trình kiểm tra nhãn đọc dữ liệu riêng tại máy, CI dùng dữ liệu giả lập.
