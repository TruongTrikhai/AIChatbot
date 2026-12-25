# Kế hoạch v2.2 · Codex duyệt nhãn cho nghiên cứu

Áp dụng từ 23/12/2026, sau [Ngày 33.5](sft_readiness.md). Chủ dự án giao Codex chịu trách nhiệm rà nhãn và chốt từng trường hợp. **Không cần chờ người dùng ký phiếu hoặc tìm chuyên gia để tiếp tục nghiên cứu và huấn luyện thử nghiệm.** Dự án vẫn giới hạn ở nghiên cứu và hỗ trợ tra cứu.

## 1. Nhãn nào được dùng?

| Trạng thái | Ý nghĩa và cách sử dụng |
|---|---|
| Bản nháp | Chưa kết luận. Giữ nguyên các tệp cũ có `pending_human` và tạo lượt rà mới liên kết tới bản gốc. |
| Nhãn tham chiếu do AI rà (Silver) | Codex đã đối chiếu nguồn, ghi lý do và giải quyết các cờ liên quan. Ghi `review_status=ai_reviewed`, `human_approved=false`. Được xét vào đúng tập nghiên cứu đã chỉ định. |
| Cần sửa, cách ly hoặc loại | Không đưa vào tập được sử dụng. Khi sửa nội dung, liên kết với bản trước và kiểm tra lại trên phiên bản mới. |
| Gold do chuyên gia xác nhận | Chỉ ghi khi thực sự có chuyên gia rà và có biên bản. Hiện chưa có. Báo cáo riêng nếu sau này có người tham gia. |

Nhãn Silver đủ điều kiện về **người duyệt** cho SFT nghiên cứu. Một nhãn đạt không tự cấp quyền huấn luyện cho cả tập. Mẫu thuộc Dev, Blind, Release, bài kiểm tra teacher hoặc tập đối chứng vẫn giữ nguyên vai trò. Các tên lịch sử như *Golden Suite*, *Gold Evidence* và *Oracle* chỉ tập hoặc căn cứ tham chiếu trong thí nghiệm, không chứng minh đã có chuyên gia xác nhận.

## 2. Cách Codex quyết định từng mẫu

1. **Đọc đề trước.** Xác định câu hỏi, ngày sự kiện, chủ thể, điều kiện còn thiếu và hành động phù hợp trước khi xem đáp án và điểm của các mô hình. Với ca đã thấy trước đó, ghi rõ đây là rà lại.
2. **Đối chiếu nguồn.** Kiểm tra đoạn gốc trong corpus đã khóa, số điều, khoản, điểm, phiên bản có hiệu lực, ngoại lệ, quy định chuyển tiếp và dẫn chiếu cần thiết. Gắn từng kết luận với căn cứ. Đối với phép tính, chạy lại Calculator đã kiểm chứng với đúng dữ kiện. Thiếu quy tắc thì loại bài tính khỏi tập.
3. **Kiểm tra hành động.** Chọn `answer` khi chứng minh đủ, `clarify` khi thiếu dữ kiện người hỏi có thể bổ sung, `abstain` khi thiếu căn cứ áp dụng. Dùng `calculate`, `out_of_scope` và `escalate` theo [hướng dẫn gán nhãn](annotation_guideline.md). Phân biệt một đáp án từ chối đúng với một nhãn chưa đủ bằng chứng để duyệt.
4. **Đối chiếu chéo.** Gemini có thể soạn nháp, Claude hoặc một mô hình khác có thể phản biện. Codex đối chiếu lý do với nguồn và ra quyết định cuối. Nếu Codex cũng là tác giả, ghi rõ tự rà và ưu tiên nhờ mô hình khác phản biện. Nếu chỉ có thể tự rà, lưu riêng lượt kiểm tra thứ hai và công bố hạn chế này. Không dùng số phiếu đồng ý để giải quyết mâu thuẫn. Nếu còn hai cách hiểu làm thay đổi kết luận, cách ly mẫu và tiếp tục với phần còn lại.
5. **Ghi quyết định.** Lưu mã mẫu, vai trò của mẫu, mã băm nội dung và ngữ cảnh, phiên bản nguồn, người hoặc mô hình tạo, mô hình rà, thời gian, quyết định, lý do và bất đồng. Ghi riêng kết quả kiểm tra tự động. Mọi thay đổi câu hỏi, nguồn hoặc đáp án đều cần lượt rà mới. Không đưa nhận xét AI vào sổ xác nhận của người thật.

Ví dụ từ [đợt rà Gemini Web](sft_web_review.json), L041 khớp nhầm một phần số tiền. Giữ bản cũ trong danh sách cách ly. Sau khi sửa bộ so khớp, cần xác định lại đoạn đích, soạn lại phản hồi và chạy lại kiểm tra trước khi xét bản mới. Không đổi trạng thái chỉ vì lỗi chương trình đã được sửa.

## 3. Thứ tự triển khai từ Ngày 33.5

| Việc | Cách thực hiện | Kết quả cần có |
|---|---|---|
| A. Chuyển quy trình duyệt | Tạo sổ quyết định AI riêng và đường đọc nhãn Silver cho phiên bản dữ liệu mới. Giữ nguyên cấu hình pilot cũ, phiếu gốc và mã băm. | Kiểm thử từ chối phiếu sai mã băm, trùng hoặc chưa chốt. Kiểm tra không thể đổi nhận xét AI thành phê duyệt của người thật. |
| B. Xử lý tồn đọng | Codex rà 14 ca teacher, 17 ca bất đồng, 47 mẫu hỗn hợp và toàn bộ 40 câu validation. Đối chiếu 26 cảnh báo Gemini với kết quả kiểm tra tại máy. Gộp theo mã và phiên bản để tránh đếm trùng. | Nhật ký từng quyết định, danh sách cần sửa và lý do cách ly. Không loại câu khó khỏi mẫu số của lượt đánh giá đã khóa. |
| C. Xác nhận teacher | Thực hiện song song với B. Khóa 100 câu mới theo nhóm nguồn chưa dùng để chỉnh teacher. Chốt trước prompt, phiên bản, quy tắc thử lại và [chín ngưỡng](../configs/teacher_pilot.json). | Báo điểm lần đầu và sau thử lại. Chỉ chọn teacher sinh hàng loạt khi đạt cả chín ngưỡng. Kết quả 94/100 trên bộ đã sửa chỉ dùng theo dõi hồi quy. |
| D. Hoàn thiện SFT | Khi teacher đạt, sinh theo lô đến mục tiêu 1.500–3.500 mẫu train và validation. Ưu tiên câu đủ căn cứ, tình huống nhiều điều kiện, nhiều văn bản, ngoại lệ và câu hỏi lại. Kiểm tra toàn bộ bằng L1–L4 khi áp dụng, rà theo mục 2 và kiểm tra phân tầng theo chủ đề, hành động, thời điểm, độ khó và số căn cứ. | Báo cáo số mẫu duy nhất, phân bố, tỷ lệ qua từng bước, lỗi còn lại và nguồn gốc. Tách theo nhóm tình huống và họ diễn đạt, kiểm tra rò rỉ, khóa mã băm hai tập. Không nhân bản mẫu để đủ số. |
| E. Quyết định Ngày 34 | Đối chiếu kết quả D30, xác nhận teacher và dữ liệu, chạy lại `python -m src.utils.freeze_splits --before-training`. Kiểm tra GPU được cấp, bộ nhớ, mặt nạ loss, khôi phục checkpoint và dự toán CU. | Ghi quyết định Gate C mới, phiên bản tập được phép dùng và trần 45 CU cho QLoRA v1. Nếu chưa đạt, tiếp tục pilot hoặc dùng mô hình nền và ghi rõ thí nghiệm bỏ qua. |

**Trạng thái khi ban hành kế hoạch.** Gate C vẫn ở mức thử nghiệm. Chưa chuyển các mẫu cũ sang Silver theo quy trình này. Cờ `human_review_required` trong cấu hình D26 và các kiểm tra `pending_human` thuộc phiên bản cũ. Khi triển khai bước A, dùng cấu hình mới và kế thừa các ngưỡng đo cũ. Không sửa cấu hình lịch sử để làm phép thử cũ đạt. Gate B có quyết định riêng.

## 4. Đánh giá và công bố

- Giữ nguyên tập đánh giá đã khóa. Không dùng dữ liệu Blind hoặc Release để tạo mẫu, rà trước, chỉnh prompt hay chọn ngưỡng. D43 chạy một lần theo kế hoạch. D44 Codex phân tích lỗi trên đầu ra đã khóa, báo riêng các bất đồng về nhãn, không sửa điểm hồi tố.
- Báo cáo số mẫu do AI rà, số mẫu tự rà, số mẫu có phản biện từ mô hình khác và số mẫu có chuyên gia xác nhận. Ghi rõ các nhóm có thể giao nhau. Nêu rủi ro các mô hình cùng mắc lỗi và giới hạn khi đo độ chính xác so với nhãn AI.
- Quy trình này áp dụng cho nhãn nghiên cứu. Việc cập nhật hiệu lực nguồn, phát hành dữ liệu, triển khai công khai và xác nhận chuyên môn vẫn theo các quy trình riêng. Không gửi dữ liệu riêng, nhãn ẩn hay thông tin tài khoản cho dịch vụ ngoài.

## Cập nhật 25/12/2026

Codex hết hạn mức sau khi chốt 95 nhãn cuối. Chủ dự án giao Claude quyết định phần chuẩn bị trước Ngày 34. Nhãn đã chốt không đổi. Nếu có đợt nhãn mới, người quyết định không được là tác giả mẫu và sổ phải ghi đúng tên người quyết định. Bộ kiểm tra sổ hiện chỉ nhận `Codex` nên cần cập nhật mã trước đợt đó.
