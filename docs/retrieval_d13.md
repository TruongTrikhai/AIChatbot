# Ngày 13 · Truy xuất và tra cứu theo ngày áp dụng

Ngày 21/12/2026, [VectorStore](../src/rag/vector_store.py) dùng lại [các chỉ mục Ngày 12](indexes_d12.md) của corpus v1. Tất cả lệnh tra cứu đều nhận một ngày áp dụng cụ thể. Tầng gọi phải xác định ngày này từ sự kiện và phạm vi chủ đề.

## Kết quả chạy trên máy

| Chế độ | Cách lấy ứng viên | Số lượt qua |
| --- | --- | ---: |
| E1 | BM25 SQLite với từng bộ tách từ whitespace, word, ngrams | 48/48 |
| E2 | BGE-M3 và Qdrant cục bộ | 16/16 |
| E3 | Hợp nhất thứ hạng hai nguồn bằng RRF với từng bộ tách từ | 48/48 |
| Tra chính xác | Số hiệu, tên luật, điểm, ngày đổi phiên bản, yêu cầu làm rõ | 10/10 |

Bốn truy vấn kiểm tra riêng, trong đó có một câu đối chiếu Ngày 12, được chạy ở 31/12/2025, 01/01/2026, 31/12/2026 và 01/01/2027. Mỗi lượt E1–E3 phải có 10 đoạn khác nhau, còn hiệu lực và khớp phiên bản trong corpus. E3 còn phải có đóng góp của cả hai nguồn trong 10 kết quả. Chưa đo Recall@k hoặc chọn bộ tách từ tốt nhất. Phần đó thuộc Ngày 23.

[Kiểm tra ngược](../src/utils/check_retrieval.py) dựng dẫn chiếu chuẩn từ đường dẫn phân cấp, giới hạn trong chính văn bản nguồn và tra tại ngày bắt đầu hiệu lực. Đã tìm lại đủ các mảnh của 7.468/7.468 phiên bản Điều, Khoản, Điểm. Phép kiểm này không bao gồm các dòng địa bàn ở phụ lục và không đo khả năng hiểu mọi cách diễn đạt tự nhiên.

BGE-M3 chạy ngoại tuyến trên RTX 3050. Cosine của truy vấn đối chứng so với Ngày 12 là 0,9999991. PyTorch ghi nhận đỉnh 1.092 MiB bộ nhớ được cấp phát. [Sổ tài nguyên](../logs/compute_budget.csv) ghi cả thời gian khởi động mô hình. Qwen chạy sáu lô trên CPU và GPU, không đo đỉnh bộ nhớ riêng cho lượt này. Tổng CU Colab và giờ Kaggle phát sinh trong Ngày 13 đều bằng 0.

## Cách sử dụng

```python
from datetime import date
from src.rag.vector_store import VectorStore

when = date(2026, 12, 21)
with VectorStore() as store:
    result = store.lookup("điểm b khoản 1 Điều 35 BLLĐ 2019", when)
    if result.status == "found":
        for chunk in result.chunks:
            print(chunk["version_id"], chunk["verbatim_text"])
    hits = store.search("giao kết hợp đồng lao động", when, "E1", limit=5)
```

- [Tra chính xác](../src/rag/exact.py) nhận từng dẫn chiếu. Tra số hiệu đơn lẻ trả toàn văn có trong kho. Tra Điều hoặc Khoản trả cả phần con theo thứ tự nguồn, giữ nguyên các mảnh văn bản. Phân biệt `d` và `đ`, số 1 và 10. Với `clarify`, xem `reason` và `documents` để hỏi lại. Với `not_found`, không tự đổi phiên bản hoặc lấy đoạn gần nghĩa thay căn cứ.
- E2 và E3 cần hàm `encoder(text)` trả vector BGE-M3 chuẩn hóa L2, 1.024 chiều. Khi thư viện CUDA và Qdrant cùng môi trường, truyền `VectorStore(encoder=BGEEncoder())` với [BGEEncoder](../src/rag/encode_queries.py). Lệnh kiểm tra bên dưới chạy bộ mã hóa ở môi trường CUDA riêng, đưa vector về tiến trình chính bằng đầu vào và đầu ra chuẩn.
- Mỗi nguồn lọc `valid_from <= when < valid_to` trước khi lấy top-k. Ngày kết thúc trống nghĩa là chưa có giới hạn trên. Kiểm tra lại định danh và hiệu lực khi đọc kết quả giúp phát hiện chỉ mục sai phiên bản. Corpus v1 chủ yếu sử dụng hiệu lực cấp văn bản. Cần đọc các điều khoản chuyển tiếp và ngoại lệ trước khi kết luận.
- E3 mặc định lấy 20 kết quả mỗi nguồn, cộng `1 / (60 + hạng)` từ hạng 1, giữ tối đa 25 đoạn. Mỗi danh sách chỉ bỏ một phiếu cho mỗi `chunk_id`. Khi bằng điểm, sắp theo mã đoạn. Nếu truyền `rewritten`, bản gốc vẫn được chạy riêng. E1 và E2 giữ điểm cao nhất của cùng đoạn, E3 cộng phiếu của các danh sách. Mỗi kết quả giữ thứ hạng và điểm gốc. Chưa tự viết lại câu hỏi.

## Khối 9 và kiểm soát dữ liệu

30 tình huống giả lập mới gồm 14 câu trả lời có căn cứ, 4 câu hỏi lại, 4 câu từ chối do thiếu căn cứ hoặc ngoài thời gian hỗ trợ, 2 câu ngoài lĩnh vực và 6 câu chuyển chuyên gia. Đã kiểm tra 27 mã phiên bản riêng biệt theo ngày và chủ đề. Nguồn đối chiếu gồm [Bộ luật Lao động 2019](https://vanban.chinhphu.vn/?docid=198540&lang=vi&pageid=27160), [Luật Việc làm 2013](https://vanban.chinhphu.vn/?docid=171410&pageid=27160) và [Luật Bảo hiểm xã hội 2024](https://vanban.chinhphu.vn/?classid=1&docid=211199&pageid=27160&typegroupid=3).

Qwen2.5-7B chạy cục bộ gắn cờ 29/30 câu. Nhiều nhận xét chỉ ra bẫy trong câu hỏi dù đáp án đã xử lý bẫy đó. Codex đối chiếu từng nhận xét, bổ sung trích dẫn rõ số khoản vào một đáp án và kiểm tra lại. Giữ nhật ký bất đồng tại máy. Đây là rà soát bằng AI, chưa có người thẩm định pháp lý độc lập. Gemini qua Antigravity chỉ gợi ý các trường hợp kiểm thử chung, không nhận bộ nhãn.

Tổng cộng 235 câu thuộc 206 nhóm tình huống, trong đó 21 câu vẫn dành riêng cho blind. Hai nhóm ứng viên thử thách có 15 câu mỗi nhóm. [Kiểm tra cách ly](../src/utils/check_adversarial.py) chặn trùng mã, trùng nhóm tình huống, trùng họ diễn đạt và giao với nhóm dành riêng. Nhãn vẫn ở trạng thái `unassigned`. Kiểm tra trùng nghĩa, chia tập và khóa dữ liệu theo kế hoạch Ngày 17–18. Không dùng các câu này cho lượt chạy truy xuất trên.

Mỗi nhóm thử thách còn cần ít nhất 2 câu chuyển tiếp, 1 câu về văn bản chưa có hiệu lực và 1 câu thiếu ngày. Trên toàn bộ 235 câu, chênh lệch so với tổng các mức tối thiểu còn 6 câu chuyển tiếp, 4 câu về văn bản chưa có hiệu lực và 2 câu đa chủ đề. Các mức tổng không bảo đảm đủ từng tập sau khi tách nhóm.

## Chạy lại trên Windows

Cần có chỉ mục, trọng số và môi trường Ngày 12. Lệnh kiểm tra nhãn đọc các tệp riêng trong `data/eval`. CI chỉ dùng dữ liệu giả lập.

```powershell
$previous = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "outputs/day12/segment"
    .\.venv\Scripts\python.exe -m src.utils.check_retrieval --python outputs/day12/cuda/Scripts/python.exe
} finally {
    $env:PYTHONPATH = $previous
}
.\.venv\Scripts\python.exe -m src.utils.check_adversarial
.\.venv\Scripts\python.exe -m pytest -q
```
