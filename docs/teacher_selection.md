# Ngày 26 · Chọn mô hình sinh dữ liệu

**Ngày chạy 22/12/2026** · [Số liệu tổng hợp](teacher_pilot.json) · [Tiêu chí trước khi chạy](../configs/teacher_pilot.json) · [Câu hỏi giả lập](../configs/teacher_pilot.tsv)

**Chưa chọn teacher để sinh hàng loạt.** Giữ Qwen3-4B làm ứng viên cho lần thử sau. Cả hai mô hình đều trượt tiêu chí đã đặt, đặc biệt là 0/20 câu cần hỏi thêm dữ kiện. Chưa mở Gate B, chưa sinh tập huấn luyện và chưa fine-tune.

## Thiết kế

Hai mô hình trả lời cùng 100 câu tiếng Việt do Codex soạn trước từ 40 đoạn văn bản công khai. Mỗi nhóm có hai đoạn và năm câu. Hai câu cần một căn cứ, một câu cần cả hai, một câu thiếu dữ kiện người hỏi và một câu thiếu quy định trong đoạn. Mẫu bao quát hợp đồng, lương, thời giờ, nghỉ phép, kỷ luật, BHXH và BHTN. Đã loại điều khoản giữ riêng qua `heldout_provisions`, kiểm tra mã băm nội dung, nguồn, ngày rà và hiệu lực theo ảnh chụp corpus v1 tại 22/12/2026. Không đưa dữ liệu Dev, Blind hoặc Release vào yêu cầu sinh. Không có bài tính.

Bộ thử đo khả năng sinh câu trả lời khi đã cung cấp hai đoạn, chưa đo khả năng tự đặt câu hỏi hay tìm văn bản. Cả hai mô hình khác student Qwen2.5-7B nhưng cùng họ Qwen. Kết quả không đại diện cho toàn bộ chatbot. 200 đầu ra chỉ phục vụ thí nghiệm. Mọi mẫu đều có trạng thái `pending_human` và bị chặn khỏi huấn luyện.

## Kết quả

| Chỉ số | Ngưỡng | Qwen2.5-1.5B-Instruct | Qwen3-4B |
|---|---:|---:|---:|
| Định dạng hợp lệ | 98% | 23/100 | 100/100 |
| Đúng hành động | 90% | 4/100 | 79/100 |
| Trả lời đúng nội dung | 90% | 1/60 | 47/60 |
| Mã nguồn tồn tại khi trả lời | 100% | 0/2 | 81/81 |
| Đúng đủ tập căn cứ | 95% | 0/60 | 55/60 |
| Hỏi lại đúng | 90% | 0/20 | 0/20 |
| Từ chối đúng | 90% | 1/20 | 15/20 |
| Diễn đạt tự nhiên, đúng giới hạn | 90% | 17/100 | 96/100 |
| **Đạt đồng thời** | **85%** | **1/100** | **59/100** |

Qwen3-4B hơn 58 điểm phần trăm trên bộ thử này. Khoảng 95% theo nhóm là 49 đến 67 điểm phần trăm. Trong 59 câu đạt có 31/40 câu cần một nguồn, 13/20 câu cần hai nguồn và 15/20 câu cần từ chối. Qwen2.5-1.5B chỉ đạt một câu từ chối. Có 27 câu trả lời trống, 24 đầu ra ngoài JSON, 19 đầu ra bọc Markdown và 7 đầu ra bị cắt theo thứ tự phân loại lỗi.

**Lỗi cần ưu tiên**

1. Qwen3-4B không hỏi lại lần nào. Trong 20 tình huống thiếu dữ kiện, mô hình chọn trả lời cả 20. Chẳng hạn với câu hỏi về ca 9 giờ, mô hình áp dụng một chế độ làm việc khi đề bài chưa cho biết chế độ nào.
2. Mã A/B hợp lệ chưa đủ chứng minh nội dung đúng. Có câu chọn đúng tập nguồn nhưng đảo hai giới hạn, có câu tự thêm số điều không được cung cấp. Cần kiểm tra cả dẫn chiếu viết trong câu trả lời.
3. Khi không có căn cứ, cần phân biệt “đoạn trích chưa cho biết” với khẳng định về toàn bộ luật. Những câu suy rộng như vậy bị trừ điểm nội dung.

Đề xuất thử lại trên nhóm tình huống mới sau khi buộc bước kiểm tra dữ kiện trước khi trả lời, thêm ví dụ phân biệt thiếu dữ kiện và thiếu nguồn, kiểm tra đầu ra có đúng schema và rà các số điều phát sinh. Giữ nguyên bộ thử này để kiểm tra hồi quy. Không dùng điểm pilot để suy ra thay đổi điểm Dev của Ngày 25.

## Cách chấm

- Định dạng hợp lệ yêu cầu một đối tượng JSON thuần với ba trường chuỗi, hành động thuộc danh sách cho phép, nội dung khác rỗng và không bị cắt. Không sửa đầu ra trước khi tính điểm. Lỗi định dạng tính là trượt trên các chỉ số có mẫu số cố định.
- Chấm đúng nội dung trên 60 câu có thể trả lời. Cần đáp đúng từng ý, giữ điều kiện, mốc và đơn vị. Chấm đủ căn cứ riêng trên 60 câu này. Mã A/B chỉ đúng khi trỏ đến chính xác tập đoạn cần dùng, không kể thứ tự. Chỉ số hợp lệ của mã dẫn đếm mã tồn tại trong các đầu ra có hành động `answer`, kể cả khi chọn sai đoạn.
- Mỗi nhóm hỏi lại và từ chối có 20 câu. Cần đúng hành động, không dẫn nguồn, hỏi đúng dữ kiện còn thiếu hoặc nêu rõ nguồn chưa đủ. Độ tự nhiên được chấm riêng, tối đa 65 từ. Điểm toàn mẫu đòi đồng thời đúng định dạng, hành động, nội dung, căn cứ và cách diễn đạt.
- Phiếu chấm ẩn tên mô hình, đảo thứ tự trong nhóm và gắn mã băm với kết quả. Hai chữ số lần lượt đánh giá nội dung và văn phong. Mỗi chữ số nhận 1 khi đạt và 0 khi chưa đạt. Điểm do AI chấm, chưa có người duyệt độc lập. Mẫu không đạt định dạng bị loại trước bước đọc nội dung.
- So sánh ghép cặp bằng cách lấy mẫu lại 20 nhóm có hoàn lại 5.000 lần. Năm câu dùng chung hai nguồn đi cùng nhau. Khoảng 95% mô tả độ biến thiên trong bộ thử nhỏ này với một seed.

Codex đã đọc 123 phản hồi hợp lệ. Claude Sonnet qua Antigravity phản biện thiết kế trước khi chấm. Các lượt yêu cầu rà đáp án qua Antigravity hết thời gian xét duyệt, gồm cả lượt thử mẫu nhỏ. Không có điểm từ giám khảo thứ hai. Cần người rà riêng các trường hợp thiếu dữ kiện, diễn giải điều kiện và dẫn chiếu tự thêm trước khi cân nhắc dùng dữ liệu.

## Tài nguyên

Kaggle chưa tạo job do lệnh gửi không được duyệt kịp thời. Theo yêu cầu chuyển nền tảng, hai mô hình chạy nối tiếp trên cùng Tesla T4 của Colab, Transformers 5.24.1, FP16, batch 8, seed 20261222, giải mã tham lam, tối đa 150 token mới, tắt chế độ suy nghĩ. Mã phiên bản trọng số của lần chạy này được ghim trong `teacher_worker.py` để tái lập.

| Mô hình | Token vào | Token ra | Token ra/giây | Giờ GPU | VRAM đỉnh do PyTorch cấp |
|---|---:|---:|---:|---:|---:|
| Qwen2.5-1.5B | 30.579 | 5.635 | 89,015 | 0,029931 | 3.230 MiB |
| Qwen3-4B | 30.979 | 4.772 | 77,363 | 0,044756 | 8.344 MiB |

Tốc độ đo cả xử lý đầu vào và sinh theo lô, loại thời gian tải mô hình. Giờ GPU tính từ lúc bắt đầu tải mỗi mô hình đến khi nhận xong đầu ra. Colab báo đã ngắt phiên, 0 phiên hoạt động và tốc độ 0 CU/giờ. Số dư trước và ngay sau phiên đều là 199,73 CU, chênh lệch quan sát 0,00 CU. Các lượt kiểm tra phí trễ hết thời gian xét duyệt. Đây là số đo ban đầu, chưa xác nhận chi phí cuối cùng. Nhật ký chỉ tính một lần cho cả hai mô hình.

## Tái lập

Chạy tại thư mục gốc trên máy có corpus v1 và Colab CLI đã đăng nhập. Dùng thư mục kết quả trống cho lần đo mới. Lệnh tạo script chỉ đưa 100 câu, đoạn trích và cấu hình sinh lên Colab. `colab run` tự giải phóng máy khi kết thúc. Kiểm tra số dư trước và sau, chỉ dùng chênh lệch nếu không có phiên khác.

```powershell
$py = '.\.venv\Scripts\python.exe'
$colab = '.\outputs\day12\colab-cli\Scripts\colab.exe'
& $py -X utf8 -m src.utils.freeze_splits --before-training
& $py -X utf8 -m src.training.teacher_pilot
& $colab usage
& $colab run --gpu T4 --timeout 480 outputs/day26/colab.py | Out-File outputs/day26/colab-run.log -Encoding utf8 -NoClobber
& $colab usage
& $py -X utf8 -m src.training.teacher_colab outputs/day26/colab-run.log
& $py -X utf8 -m src.training.teacher_review review
```

Để ghi chi phí vào sổ, thêm `--balances BEFORE AFTER` khi nhập kết quả, thay hai giá trị bằng CU đo được. Trong `outputs/day26/review/marks.json`, ghi `reviewer`, `sheet_sha256` do bước review xuất và `marks` ánh xạ từng chỉ số hợp lệ trong `worksheet.json` sang chuỗi hai chữ số. Xem các đoạn đối chiếu tại `outputs/day26/independent/packet*.json`. Sau khi rà đủ, chạy `& $py -X utf8 -m src.training.teacher_review grade`. Toàn bộ câu trả lời, phiếu chấm và nhật ký chi tiết giữ tại máy.

## Ngày 32 · Thử lại Qwen3-4B

[Báo cáo Ngày 32](data_quality_d32.md) ghi nhận bản GGUF Q4_K_M chạy cục bộ với lời nhắc kiểm tra ngày và dữ kiện, đạt 26/130 câu theo tiêu chí đồng thời. Không có câu hỏi lại đúng trong 26 tình huống thiếu dữ kiện. Giữ quyết định chưa chọn teacher để sinh hàng loạt. Bộ câu và cấu hình khác Ngày 26 nên đây là phép đo riêng.

## Trước Ngày 33 · Kiểm tra trên hai bộ câu

[So sánh lời nhắc và quy tắc hỗ trợ](teacher_candidate_d32.md) cho thấy điểm hỏi lại đạt 25/26 trên bộ đã dùng để sửa nhưng chỉ đạt 4/20 khi đổi nhóm nguồn. Chưa chọn Qwen3-4B cho sinh hàng loạt. Giữ nguyên các ngưỡng và yêu cầu duyệt độc lập.

## Ngày 33 · Hỏi lại và đối chiếu ngoài hai bộ cũ

[Thử nghiệm mới](dry_run_d33.md#teacher) đạt 122/130 trên D32 và 87/100 trên D26 sau khi dùng cả hai bộ để sửa. Trên 50 câu khác điều luật, hỏi đúng dữ kiện 5/10 và đạt đồng thời 38/50 trước rà, 39/50 sau rà. Chưa chọn teacher. Cần thử ứng viên khác trên bộ khóa mới trước khi sinh hàng loạt.

## Sau Ngày 33 · So sánh Qwen3-4B và Qwen3-14B

[Thử nghiệm trên Colab T4](teacher_14b.md) với cùng 100 câu từ 20 điều mới cho kết quả 56/100 và 67/100. Bản 14B đạt 55/60 về nội dung nhưng chỉ hỏi đúng 4/20. Kiểm tra ngày và hiệu chỉnh mã căn cứ nâng điểm đồng thời lên 73/100. Giữ 14B làm ứng viên nghiên cứu. Chưa chọn teacher. Bộ mới có thiên lệch về ngôi kể nên cần kiểm tra cặp đủ và thiếu dữ kiện có cùng ngôi kể trước khi kết luận về khả năng hỏi lại.

## Sau Ngày 33 · Phân tích dữ kiện trước khi viết

[Thử nghiệm hai bước](teacher_staged.md) trên 100 câu mới đạt 89/100 lần đầu, 96/100 khi viết gọn 7 câu và 97/100 khi tính thêm một nhãn căn cứ đã đính chính. Gemini phân tích và viết, Claude Sonnet chấm, Claude Opus đối chiếu riêng 5 câu còn vướng. Hỏi lại đúng 18/20, vừa đủ ngưỡng, 18/20 cặp thiếu và đủ dữ kiện cùng đạt. Điểm sau điều chỉnh chưa được xác nhận trên một bộ hoàn toàn khác. Giữ quy trình làm ứng viên để người duyệt kiểm tra, chưa chọn teacher sinh hàng loạt.

## Rà lại năm bất đồng trước Ngày 34

[Đề xuất xử lý](sft_recovery.md) gồm ba phản hồi giữ nguyên, một phản hồi bổ sung giới hạn ngoại lệ và hai câu thử thay cho một câu mơ hồ. Giữ nguyên điểm 97/100 đã công bố, chờ người duyệt.
