# Gán nhãn thử ngày 3

Ngày 20/12/2026, AI gán nhãn 22 tình huống giả lập thuộc 19 nhóm. Sau khi rà chéo và tự kiểm lại sau hai giờ, **3/22 nhãn thay đổi (13,64%)** so với bản nháp. Giữ mục tiêu 300 câu với điều kiện đo lại thời gian của người gán nhãn trong đợt đầu. Không cộng 22 câu này vào chỉ tiêu.

## Phép đo

Bốn chủ đề hợp đồng và thử việc, lương và làm thêm giờ, nghỉ phép, chấm dứt hợp đồng có 4 câu mỗi chủ đề. Sáu câu bổ sung kiểm tra mốc lịch sử, thiếu ngày, ngoài khoảng hỗ trợ, ngoài lĩnh vực, tranh chấp cần chuyên gia và thiếu dữ kiện nghề nghiệp.

| Độ khó | Số câu | Trung bình mỗi câu | Số nhãn sửa |
| --- | ---: | ---: | ---: |
| Dễ | 11 | 4,63 giây | 0 |
| Trung bình | 9 | 4,81 giây | 3 |
| Khó | 2 | 5,58 giây | 0 |
| **Tất cả** | **22** | **4,79 giây** | **3** |

- Tổng thời gian tạo nhãn nháp là 105,42 giây. Trung bình **0,07986 phút/câu**. P90 là **0,08924 phút** (5,35 giây), lấy giá trị thứ 20 trong 22 thời gian xếp tăng dần.
- Đồng hồ đơn điệu `perf_counter_ns` bắt đầu trước lúc mở từng câu và tra phần chữ đã trích từ PDF, dừng khi nhãn nháp qua kiểm tra trường và JSON. Đã chọn trước số điều gợi ý. Không tính khâu soạn câu, tải nguồn, trích chữ, chọn điều và duyệt. Mẫu khó chỉ có 2 câu.
- Codex soạn nhãn. Gemini (`gemini-4-neon-low`) phân loại hành động độc lập, khớp 21/22 với bản nháp. Claude (`claude-sonnet-5-5-low`) xem bản nháp để kiểm tra sự nhất quán. Cả hai lượt chạy qua Antigravity. Codex đối chiếu lại các điểm bất đồng với nguồn.
- Ở lượt rà chéo (`ai_reviewed`), đã sửa 2/22 nhãn (9,09%) về căn cứ và hành động. Codex tự rà lại đủ 22 câu theo [mục 7](annotation_guideline.md) từ 15h34 ngày 20/12/2026, giờ Việt Nam. Bản nháp cuối được lưu lúc 13h33m19s. Khi lưu kết quả lúc 15h35m10s, khoảng cách ngắn nhất từ lúc ghi nháp là 2 giờ 1 phút 50 giây.
- Lượt tự rà (`ai_self_reviewed`) bổ sung khoảng sự kiện cho 1 câu. Hai sửa đổi trước đó được giữ nguyên. Tất cả các lượt đều do AI thực hiện. Chưa có người duyệt độc lập, số đo công sức của người gán nhãn hoặc đánh giá độ chính xác pháp lý.

## Kết quả sau rà soát

| Phân tầng | Số câu |
| --- | --- |
| Chủ đề | Hợp đồng và thử việc 5, lương và làm thêm 6, nghỉ phép 4, chấm dứt hợp đồng 5, BHXH 1, ngoài lĩnh vực 1 |
| Hành động | `answer` 15, `calculate` 2, `clarify` 2, `abstain` 1, `out_of_scope` 1, `escalate` 1 |
| Bằng chứng | 12 câu một căn cứ, 5 câu nhiều căn cứ, 5 câu không yêu cầu truy xuất |
| Thời điểm | 17 hiện hành, 1 lịch sử, 1 thiếu mốc, 1 ngoài khoảng hỗ trợ, 2 không áp dụng |

Tỷ lệ sửa tính theo số ID có ít nhất một thay đổi nội dung chia cho 22. Bổ sung nhận xét hoặc đổi trạng thái duyệt không làm tăng số này.

1. **Thiếu căn cứ, 1 câu.** Bổ sung khoản 1 Điều 24 cho ý thỏa thuận thử việc. Đối chiếu [Bộ luật Lao động](https://congbao.chinhphu.vn/van-ban/nghi-quyet-so-45-2019-qh14-30232.htm) và [bản hợp nhất 18](https://congbao.chinhphu.vn/van-ban/van-ban-hop-nhat-so-18-vbhn-vpqh-468971.htm) cho thấy quy tắc về số lần thử việc thuộc đoạn dẫn Điều 25. Giữ cả đoạn dẫn và khoản quy định thời hạn, bác gợi ý chuyển sang khoản 2 Điều 24.
2. **Sai hành động, 1 câu.** Chuyển từ `answer` sang `calculate` khi cần tính số ngày nghỉ tăng theo thâm niên. Lưu đầu vào, quy tắc và kết quả theo [Điều 114](https://congbao.chinhphu.vn/tai-ve-van-ban-so-45-2019-qh14-30232-29070?format=pdf#page=47). Kiểm tra lại cả hai phép tính bằng `Decimal`, gồm trường hợp làm thêm theo [Nghị định 145/2020](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-145-2020-nd-cp-32732.htm).
3. **Thiếu khoảng sự kiện, 1 câu.** Một câu hỏi nêu tháng 12/2026 nhưng nhãn chỉ lưu ngày tra cứu. Đã thêm `event_start` và `event_end` bao trọn tháng. Kiểm tra từng ngày trong 31 ngày cho thấy cùng một phiên bản áp dụng, giữ nguyên ngày tra cứu và câu trả lời. Hai mốc lương lịch sử và hiện hành đã được đối chiếu với [Nghị định 74/2024](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-74-2024-nd-cp-42170.htm) và [Nghị định 293/2025](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-293-2025-nd-cp-46568.htm). Chưa thử trường hợp chuyển tiếp hoặc văn bản sắp có hiệu lực.

## Điều chỉnh khối lượng từ ngày 4 đến ngày 18

- **Ngày 4.** Bắt đầu với 25 câu về hợp đồng và thử việc. Đề xuất người gán nhãn bấm giờ 10 câu đầu từ lúc đọc đến JSON, tự tìm điều khoản, ghi riêng thời gian duyệt. Ở mức giả định 8 phút/câu, 25 câu cần 3 giờ 20 phút. Chưa dùng tốc độ AI để tăng chỉ tiêu.
- **Ngày 5–15.** Ước tính lại theo số câu từng mức khó nhân thời gian trung bình tương ứng của người gán nhãn, cộng thời gian duyệt. Mốc ban đầu là 40 giờ cho 300 câu trước khi duyệt. Nếu vượt quỹ giờ, giảm số câu có kiểm soát, giữ đủ các hành động, ngoại lệ và mốc chuyển tiếp. Đối chiếu các ID tạm khi có corpus ngày 10.
- **Ngày 17–18.** Loại cả nhóm tình huống trùng pilot trước khi chia tập, kiểm tra phân tầng, giữ riêng dev và blind. Không đưa mẫu thử vào huấn luyện hoặc báo cáo điểm cuối.

## Tính lại trên máy đã chạy

```powershell
.\.venv\Scripts\python.exe -m src.utils.annotation_pilot data/eval/pilot_d3 --self-review
```

Lệnh trên so sánh `drafts.jsonl` với `self_reviewed.jsonl` và kiểm tra thời gian chờ tối thiểu hai giờ trên từng dòng. Bỏ `--self-review` để tái hiện lượt đầu với `reviewed.jsonl`. Cả ba tệp nằm ngoài Git. Mỗi dòng có `pilot_only=true`, `split=unassigned`. Lệnh ghép theo ID, kiểm tra cặp câu, thời lượng, các trường theo hành động và hiệu lực **cấp văn bản** của các căn cứ, rồi chỉ in thống kê tổng hợp. ID điều khoản tạm vẫn cần đối chiếu với corpus. CI dùng mẫu giả riêng.
