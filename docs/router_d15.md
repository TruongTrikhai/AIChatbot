# Ngày 15 · Phân tuyến, viết lại câu hỏi và bổ sung căn cứ

Ngày 21/12/2026. [Bộ định tuyến](../src/rag/query_router.py) dùng quy tắc tiếng Việt để chọn một trong sáu hành động, xác định ngày áp dụng và nêu dữ kiện cần hỏi. [Bộ viết lại](../src/rag/query_rewriter.py) giữ nguyên câu gốc và nối thêm cụm từ tra cứu nếu nhận diện được cách nói thông dụng hoặc chữ viết tắt.

## Đọc tiếp căn cứ của Ngày 14

Trong [phép quét một bước](../src/utils/check_reranker.py) trên 7.540 phiên bản, mỗi nguồn được xét tại ngày bắt đầu hiệu lực. Ngữ cảnh đầu tiên giữ nguyên 9.369 lượt bổ sung và dùng tối đa 1.199 token. Có 194 lượt vượt chỗ trống của trang đầu, tương ứng 145 phiên bản đích khác nhau.

| Trường hợp | Lượt | Trang đọc tiếp |
| --- | ---: | ---: |
| Đích vừa một trang riêng | 188 | 188 |
| Cùng một khoản dài 1.276 token, được dẫn từ sáu nguồn | 6 | 12 |
| Tổng | 194 | 200 |

[Expander.followups](../src/rag/expansion.py) tạo từng trang khi được yêu cầu. Cả 194 lượt đã được đọc lại, ghép và so sánh với đúng các mảnh nguồn theo thứ tự. Trang bổ sung dài nhất dùng 1.038/1.200 token theo tokenizer Qwen. Các trang chỉ chứa một phần được đánh dấu `complete=False`, có vị trí đoạn đầu và tổng số đoạn. Nếu một mảnh gốc không vừa ngân sách cùng tiêu đề, quá trình dừng và báo lỗi.

Các trang này phục vụ kiểm tra riêng. Không ghép tất cả vào một lời gọi mô hình. Khi có `deferred`, tầng trả lời cần kiểm tra xem phần thiếu có thể thay đổi kết luận hay không. Nếu thiếu căn cứ ngoại lệ, chuyển `missing_exception_basis` cho bộ định tuyến. Phép đo hoàn tất việc kiểm tra dữ liệu, chưa tự động giải quyết ngoại lệ pháp lý.

## Hành động và giới hạn

| Hành động | Quy tắc v1 |
| --- | --- |
| `answer` | Có thể bắt đầu tra cứu. Khi có dẫn chiếu cụ thể thì gọi tra cứu chính xác. |
| `clarify` | Hỏi lại mốc thời gian, văn bản, địa bàn, loại hợp đồng, nhóm công việc hoặc đầu vào còn thiếu. |
| `calculate` | Nhận diện phép tính lương làm thêm, ngày phép năm hoặc trợ cấp thôi việc. Chỉ cho phép tính khi có đủ dữ kiện và căn cứ đã xác minh. |
| `abstain` | Ngoài phạm vi thời gian, chủ đề tắt, căn cứ thiếu, nguồn cũ hoặc thiếu căn cứ về ngoại lệ. |
| `out_of_scope` | Câu ngoài lĩnh vực. Với câu hỗn hợp, giữ riêng các phần ngoài phạm vi trong `excluded_domains`. |
| `escalate` | Câu cần phân xử chứng cứ mâu thuẫn, nghi giả mạo hoặc phán quyết vụ việc. |

```python
from datetime import date
from src.rag.query_router import QueryRouter
from src.rag.vector_store import VectorStore

router = QueryRouter()
plan = router.route("Tính tiền tăng ca 2 giờ ban ngày ngày thường, lương 60.000 đồng/giờ",
                    date(2026, 12, 21))
if plan.needs_evidence:
    with VectorStore() as store:
        candidates = plan.retrieve(store, "E1", limit=10)
```

Ở lần gọi đầu, `answer` và `calculate` là ý định. Khi `needs_evidence=True`, chưa được kết luận hay tính tiền. Sau khi kiểm tra căn cứ, tầng gọi chuyển trạng thái bằng tham số `evidence`. Chỉ dùng `verified` khi đã xác minh bên ngoài bộ định tuyến. Không lấy trạng thái này từ nội dung câu hỏi. `can_calculate` phải đúng trước khi gọi công cụ tính. Bộ định tuyến chưa thực hiện phép tính hoặc kiểm định trích dẫn.

Thông tin đã xác nhận có thể truyền qua `Facts`. Phiên bản này nhận một số dạng đơn giá giờ, số giờ, loại ngày và ca ban ngày hoặc ban đêm rõ ràng. Với ngày phép và trợ cấp, tầng gọi cung cấp các trường đã chuẩn hóa. Nhiều ngày khác nhau hoặc chỉ nêu tháng cần làm rõ nếu chưa có ngày áp dụng được xác nhận. Bộ quy tắc có thể bỏ sót diễn đạt lạ và không tự suy luận đầy đủ các khoảng chuyển tiếp. Phân giải thời gian và quản lý hội thoại nhiều lượt còn thuộc các ngày sau.

## Đo bảo toàn dữ kiện

[22 câu kiểm tra độc lập](../src/utils/check_queries.py) bao phủ cả sáu hành động. Cả 22 hành động khớp kỳ vọng của bộ thử. Có 18 câu được bổ sung từ khóa. Ví dụ, “tăng ca” gợi ý “làm thêm giờ”. “Đuổi việc” gợi ý cả chấm dứt hợp đồng và kỷ luật sa thải, chưa xác định người dùng thuộc trường hợp nào.

| Dữ kiện nhận diện trong 18 câu được viết lại | Số câu có dữ kiện | Số câu mất dữ kiện |
| --- | ---: | ---: |
| Ngày và thời điểm | 8 | 0 |
| Số tiền | 9 | 0 |
| Điều kiện, phủ định | 13 | 0 |

Mỗi câu có thể xuất hiện ở nhiều dòng. Phép đo so khớp chuỗi và số lần xuất hiện sau chuẩn hóa Unicode, chữ hoa và khoảng trắng. Có kiểm thử đối chứng cố ý làm sai ngày, bỏ một trong hai số tiền giống nhau và bỏ phủ định. Cách đo này chưa đánh giá đầy đủ sự thay đổi nghĩa. Chưa dùng câu đánh giá để chọn từ khóa.

11 câu cần truy xuất có cả bản gốc và bản viết lại. Trên RTX 3050, đã mã hóa 22 chuỗi bằng BGE-M3, chạy BM25 và Dense cho mỗi bản, hợp nhất bốn bảng thứ hạng E3 theo mã đoạn. BGE reranker dùng câu gốc chấm 275 cặp và trả 5 đoạn khác nhau mỗi câu. Đỉnh bộ nhớ PyTorch cấp phát là 1.092 MiB cho mã hóa và 1.125 MiB cho xếp hạng lại, chạy tuần tự. [Sổ tài nguyên](../logs/compute_budget.csv) ghi số đo tại máy. Ngày 15 không mở Kaggle hoặc Colab. Gemini qua Antigravity chỉ gợi ý ca kiểm thử tổng quát.

## 300 câu trước khi khóa tập

Khối 11 có 35 câu, bao gồm 6 câu chuyển chuyên gia, 4 câu đa chủ đề, 5 câu chuyển tiếp và 3 câu có văn bản chưa hiệu lực. Các nhóm này có giao nhau. Đã đối chiếu 33 mã phiên bản của khối mới. Nguồn kiểm tra gồm [Bộ luật Lao động 2019](https://vanban.chinhphu.vn/?docid=198540&lang=vi&pageid=27160), [Luật BHXH 2024](https://congbao.chinhphu.vn/van-ban/luat-so-41-2024-qh15-42576.htm), [Luật Việc làm 2025](https://vanban.chinhphu.vn/?classid=1&docid=214560&orggroupid=1&pageid=27160), [Nghị định 159/2025](https://vanban.chinhphu.vn/?classid=1&docid=214269&pageid=27160&typegroupid=4), [374/2025](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-374-2025-nd-cp-468724.htm), [293/2025](https://xaydungchinhsach.chinhphu.vn/nghi-dinh-so-293-2025-nd-cp-quy-dinh-muc-luong-toi-thieu-doi-voi-nguoi-lao-dong-lam-viec-theo-hop-dong-lao-dong-119251110172808433.htm) và [399/2026](https://chinhphu.vn/?classid=1&docid=220166&pageid=27160).

Qwen cục bộ gắn cờ cả 35 câu mới ở lượt đầu, kể cả khi lời giải thích đồng ý với đáp án. Lượt hai tách rõ căn cứ, câu hỏi và đáp án cho cả 65 câu của Ngày 14–15. Mô hình gắn cờ 21/30 câu cũ và 12/35 câu mới. Một câu đối chứng sai được phát hiện, tách khỏi bộ đánh giá. Codex đọc lại từng trường hợp và giữ đáp án sau đối chiếu với nguồn. Có nhận xét sai về thứ tự ngày và đánh đồng ngày ban hành với ngày có hiệu lực. Không dùng số cờ làm tỷ lệ lỗi pháp lý. Nhật ký lưu tại máy và vẫn ghi chưa có người duyệt độc lập.

[Bộ kiểm tra](../src/utils/check_balance.py) xác nhận 300 câu thuộc 271 nhóm tình huống, gồm 240 câu thông thường và 60 câu thử thách. Theo hành động có 222 câu trả lời, 33 hỏi lại, 5 tính toán, 14 từ chối, 14 ngoài phạm vi và 12 chuyển chuyên gia. Tìm được một cách phân bổ 120/120 đạt đủ năm trục chỉ tiêu, giữ 21 câu dành riêng cho blind và không tách nhóm tình huống hoặc họ diễn đạt đã khai báo. Không lưu cách chia này. Hai nhóm thử thách dự kiến đạt 30/30. Kiểm tra trùng nghĩa và khóa tập chính thức còn ở Ngày 17–18.

## Chạy lại

Các lệnh kiểm tra tích hợp cần dữ liệu và chỉ mục cục bộ từ Ngày 10–14. CI dùng kiểm thử giả lập.

```powershell
.\.venv\Scripts\python.exe -m src.utils.check_balance
.\.venv\Scripts\python.exe -m src.utils.check_queries --python outputs/day12/cuda/Scripts/python.exe
$previous = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "outputs/day10/vendor"
    .\.venv\Scripts\python.exe -m src.utils.check_reranker --cloud outputs/day14/kaggle/result.json --full
} finally {
    $env:PYTHONPATH = $previous
}
.\.venv\Scripts\python.exe -m pytest -q
```
