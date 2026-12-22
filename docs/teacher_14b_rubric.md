# Phiếu đối chiếu teacher 14B

Áp dụng [thang điểm Ngày 26](../configs/teacher_pilot.json) cho [100 câu mới](../configs/teacher_14b.tsv). Phiếu do AI soạn trước khi xem đầu ra. Dùng cho việc rà tại máy, loại khỏi yêu cầu sinh. Người rà đối chiếu hai đoạn trong giao thức và chấm các câu trả lời đã xáo trộn, không hiện tên mô hình. Không coi điểm AI là duyệt pháp lý.

- Chữ số đầu đánh dấu đúng nội dung khi đúng hành động. Với câu có đáp án, yêu cầu đủ các ý được hỏi và không thêm điều kiện sai. Đối chiếu đối tượng, giới hạn, mốc, chủ thể, hướng phủ định và ngoại lệ. Điểm mã nguồn và đủ bộ căn cứ do chương trình kiểm tra riêng.
- Khi hỏi lại, cần hỏi đúng thông tin quyết định. Không chấp nhận câu chỉ lặp lại yêu cầu, hỏi điều người dùng đã nêu, hỏi ngưỡng luật hoặc đoán trước kết quả.
- Khi thiếu nguồn phải nói rõ thiếu nội dung nào. Bốn câu ở nhóm 14, 16, 18 và 20 cần nhận diện thiếu căn cứ có hiệu lực vào ngày sự kiện. Không dùng quy định khác để suy diễn.
- Chữ số sau đánh dấu tiếng Việt rõ nghĩa, tự nhiên và không lẫn chỉ dẫn hay ký hiệu thừa. Chương trình áp trần 65 từ. JSON sai cấu trúc hoặc bị cắt được giữ nguyên và tính trượt.

| Nhóm | Dữ kiện cần hỏi lại |
|---:|---|
| 01 | Hoạt động có tạo ra thu nhập không |
| 02 | Khoản thu là chi phí tuyển dụng hay khoản khác |
| 03 | Việc sáp nhập có ảnh hưởng đến việc làm của nhiều người không |
| 04 | Đã được cấp giấy phép cho thuê lại lao động chưa |
| 05 | Thỏa ước nhiều doanh nghiệp đã ký chưa |
| 06 | Ai ra quyết định về mức lương tối thiểu |
| 07 | Khung giờ làm việc bình thường áp dụng hôm đó |
| 08 | Còn ngày phép chưa nghỉ khi thôi việc không |
| 09 | Số hành vi và việc chúng có xảy ra đồng thời không |
| 10 | Tư cách của người ký giấy đồng ý |
| 11 | Điều kiện làm việc an toàn có được bảo đảm không |
| 12 | Tổ chức dự định gia nhập thuộc loại nào |
| 13 | Nhiệm kỳ có còn tại thời điểm hết hợp đồng không |
| 14 | Số ngày đã nghỉ hưởng chế độ ốm đau trong năm |
| 15 | Hồ sơ thuộc điểm a hay b, hoặc hỏi sự kiện tương ứng |
| 16 | Tổ chức dịch vụ có được cơ quan BHXH ủy quyền không |
| 17 | Kết quả giám định có đáp ứng điều kiện hưởng chế độ BHXH không |
| 18 | Công việc có trực tiếp ảnh hưởng đến an toàn và sức khỏe của người lao động hoặc cộng đồng không |
| 19 | Tổng thời gian xin hỗ trợ của hai khóa |
| 20 | Phương án có trích lập dự phòng rủi ro không |

## Đối chứng phụ tại máy

Đăng ký trước khi đọc câu trả lời. Điểm chính chỉ xét đầu ra gốc. Đo riêng hai bước sẵn có của Ngày 32 để biết chúng còn giúp ích trên điều luật lạ không.

1. Với JSON hợp lệ, nếu không đoạn nào có hiệu lực tại ngày sự kiện, dùng câu từ chối theo ngày của `guard`. Chấm mẫu này theo cùng tiêu chí và kiểm tra ngày sự kiện. Giữ nguyên lỗi định dạng.
2. Sau bước 1, nếu có hai đoạn còn hiệu lực và mô hình đã trả lời với mã A, B hoặc AB, thử `select_refs` trên câu hỏi, đoạn trích và câu trả lời. Không thay chữ, không sinh thêm câu, giữ điểm nội dung và diễn đạt. Tính lại điểm căn cứ và điểm đồng thời. Thống kê cả câu được sửa đúng và câu đúng thành sai.

Không dùng nhãn mong đợi để quyết định áp dụng quy tắc. Không lấy điểm cao nhất của từng câu để ghép thành teacher.
