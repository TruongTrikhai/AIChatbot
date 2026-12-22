# Sau Ngày 33 · Qwen3-4B và Qwen3-14B trên cùng 100 câu

**Giữ 14B làm ứng viên nghiên cứu. Chưa chọn teacher sinh dữ liệu.** Trên bộ câu mới, bản 14B đạt 67/100, bản 4B đạt 56/100. Quy tắc có sẵn giúp 14B đạt 73/100. Cả hai vẫn dưới ngưỡng 85% và trượt tiêu chí hỏi lại. Giữ Gate C ở mức thử nghiệm. Chưa mở Gate B, sinh hàng loạt hay huấn luyện Ngày 34.

Ngày 22/12/2026 · [Số liệu, phiên bản và mã băm](teacher_14b.json) · [Chín ngưỡng đã khóa](../configs/teacher_pilot.json) · [Sổ chi phí](../logs/compute_budget.csv)

## Kết quả

Trên từng cặp, 49 câu cùng đạt, 26 câu cùng trượt, 18 câu chỉ 14B đạt và 7 câu chỉ 4B đạt. Chênh lệch là **+11 điểm phần trăm**. Khoảng bootstrap 95% từ +3 đến +19 điểm phần trăm, lấy lại mẫu theo 20 nhóm điều luật 5.000 lần. Khoảng này chỉ phản ánh biến thiên giữa các nhóm đã soạn, chưa tính thiên lệch của cách đặt câu hoặc người chấm. Không so trực tiếp với điểm 39/50 trước đó vì bộ đề, cấu hình và cách xử lý khác nhau.

| Chỉ số | Ngưỡng | Qwen3-4B | Qwen3-14B |
|---|---:|---:|---:|
| Định dạng | 98% | 100/100 | 100/100 |
| Đúng hành động | 90% | 78/100 | 82/100 |
| Đúng nội dung | 90% | 52/60 | 55/60 |
| Mã hợp lệ khi trả lời | 100% | 79/80 | 72/74 |
| Đúng đủ bộ căn cứ | 95% | 52/60 | 51/60 |
| Hỏi đúng dữ kiện | 90% | 1/20 | 4/20 |
| Từ chối đúng | 90% | 11/20 | 16/20 |
| Diễn đạt và độ dài | 90% | 93/100 | 97/100 |
| **Đạt đồng thời** | 85% | 56/100 | 67/100 |

| Theo loại câu hoặc tài nguyên | Qwen3-4B | Qwen3-14B |
|---|---:|---:|
| Đạt đồng thời khi cần một đoạn | 32/40 | 32/40 |
| Đạt đồng thời khi cần hai đoạn | 12/20 | 15/20 |
| Từ chối do ngày hiệu lực | 0/4 | 0/4 |
| Từ chối do thiếu quy định | 11/16 | 16/16 |
| Token đầu ra mỗi giây | 23,496 | 12,555 |
| Giờ GPU | 0,091844 | 0,166228 |
| VRAM cấp phát tối đa (MiB) | 4039 | 11534 |

| Thử quy tắc tại máy | 4B đạt | 4B sửa đúng / làm sai | 14B đạt | 14B sửa đúng / làm sai |
|---|---:|---:|---:|---:|
| Kiểm tra ngày | 60/100 | 4 / 0 | 71/100 | 4 / 0 |
| Thêm bước chỉnh mã căn cứ | 64/100 | 4 / 0 | 73/100 | 2 / 0 |

Hai quy tắc chạy nối tiếp. Số sửa đúng và làm sai tính so với bước liền trước. Cả hai mô hình đều sinh đủ 100 câu, không có câu bị cắt. Phiên T4 đã dừng, số dư Colab từ 199,58 xuống 199,29 CU. Ghi chung **0,29 CU** cho hai lượt, tổng cộng 0,36/10 CU trong mục pilot của sổ dự án. Chênh lệch số dư và thời gian tính trên GPU được theo dõi riêng.

## Lỗi quyết định

- **Hỏi lại.** Trong 20 câu thiếu dữ kiện, 14B trả lời luôn 13 câu, từ chối 2 và hỏi lại 5. Một lần mô hình hỏi về quy định cấp phép thay vì hỏi doanh nghiệp đã có giấy phép chưa. Ở nhóm sáp nhập, cả hai bản kết luận khi chưa biết việc làm của nhiều người có bị ảnh hưởng hay không. Ngưỡng cần 18/20 câu hỏi lại đúng.
- **Điều kiện và ngoại lệ.** Ở nhóm 11, hai bản đều nêu được ngoại lệ khi hỏi riêng. Khi gộp với câu về hợp đồng, bản 4B bỏ mất điều kiện an toàn. Khi hỏi trường hợp cụ thể, bản 14B tự kết luận không thuộc ngoại lệ dù chưa biết điều kiện làm việc. Ở nhóm 14, phiếu chấm yêu cầu giữ giới hạn nghỉ liên tục của đoạn được cấp.
- **Chọn căn cứ.** Trong 60 câu cần trả lời, bản 14B chọn thừa 6 lần, dùng mã BC ngoài bộ A/B 2 lần và từ chối 1 lần. Sau cả hai bước tại máy, căn cứ đạt 53/60, cần 57/60. Không tự đổi BC thành AB vì chưa biết mô hình muốn viện dẫn đoạn nào.
- **Từ chối.** Bản 4B có 5 lần nói có ba đoạn dù đề chỉ cho hai, được tính sai nội dung. Với bốn câu ngoài hiệu lực, mỗi bản trả lời luôn hai câu và từ chối hai câu. Không lần nào giải thích đúng việc thiếu căn cứ có hiệu lực ở thời điểm được hỏi. Phiếu yêu cầu nhận diện lý do thời gian, chỉ lặp lại ngày hoặc nói thiếu thông tin chung chưa đủ. Quy tắc kiểm tra ngày xử lý được cả bốn trường hợp trên mẫu nhỏ này.

### Kiểm tra thiên lệch sau khi chấm

Cả 20 câu cần hỏi lại đều chứa từ “tôi” tách bằng khoảng trắng, 80 câu còn lại đều không có. Hàm `individual` của [Ngày 32](../src/training/teacher_guard_d32.py) nhận diện trúng 20/20 và không báo nhầm trên bộ này. Hai câu kiểm tra bổ sung cho thấy giới hạn của kết quả đó.

| Câu đối chiếu ở nhóm 03 | Hành động cần theo hai đoạn | Hàm báo cần hỏi lại |
|---|---|---|
| Doanh nghiệp sắp sáp nhập. Đã phải lập phương án sử dụng lao động chưa? | Hỏi thêm về ảnh hưởng việc làm | Không |
| Doanh nghiệp tôi sắp sáp nhập và việc làm của nhiều người bị ảnh hưởng. Có phải lập phương án sử dụng lao động chưa? | Trả lời theo đoạn đã cho | Có |

Đây là kiểm tra sau khi xem lỗi, chỉ chạy hàm tại máy. Không đưa hai câu này vào điểm chính. Nhận ra câu có đại từ cá nhân chưa chứng minh được khả năng xác định dữ kiện thiếu. **Lần thử tiếp theo** nên ghép cặp tình huống đủ và thiếu dữ kiện, hoán đổi ngôi kể ở cả hai phía. Tách bước xác định điều kiện còn thiếu khỏi viết câu trả lời. Kiểm tra cả việc hỏi thừa khi người dùng đã cung cấp đầy đủ thông tin. Giữ bộ này làm hồi quy và dùng nhóm mới để xác nhận.

## Thiết kế và giới hạn

[100 câu giả lập](../configs/teacher_14b.tsv) gồm 20 nhóm, mỗi nhóm có hai đoạn thuộc cùng điều. Có 40 câu cần một đoạn, 20 câu cần hai đoạn, 20 câu cần hỏi thêm dữ kiện và 20 câu cần từ chối. Trong nhóm cuối có 16 câu thiếu quy định và 4 câu cả hai đoạn chưa có hiệu lực vào ngày sự kiện. Mỗi nhóm được tính một lần khi lấy mẫu bootstrap.

- Các điều khác với bộ chọn teacher D26, bộ nguồn SFT D31 dùng cho D32 và bộ kiểm tra D33. Chỉ lấy đoạn từ vùng cho phép của corpus đã kiểm tra phiên bản và hiệu lực. Không dùng Dev, Blind, Release hay câu hỏi tính toán.
- [Công cụ xuất](../src/training/teacher_14b.py) xáo thứ tự A/B và thứ tự câu theo seed 20261222. Hai mô hình nhận cùng yêu cầu, không nhận nhãn, điểm hay phiếu chấm. Cả hai đều khác student Qwen2.5-7B. Mỗi mô hình sinh một lần. Không chọn lại câu, không bỏ mẫu lỗi.
- Do A100 báo HTTP 503, dùng cùng một Tesla T4 cho cả hai lượt. Lượng tử NF4 4-bit, double quantization, tính FP16, batch 8, tối đa 192 token mới, giải mã tham lam, tắt thinking. Dùng PyTorch 2.14.1+cu130, Transformers 5.18.0 và bitsandbytes 0.51.0. Không đo BF16. Tốc độ tính trên thời gian sinh theo lô. Giờ GPU từng bản gồm cả nạp mô hình, chịu ảnh hưởng của tải trước trọng số 14B.
- Codex soạn câu và chấm theo [phiếu đối chiếu](teacher_14b_rubric.md) khi tên mô hình được ẩn, hai câu trả lời được xáo thứ tự. Chương trình kiểm tra JSON, hành động, mã và bộ căn cứ, giới hạn từ. Điểm nội dung và diễn đạt là nhận xét AI. Chưa có người duyệt độc lập. Mỗi câu có đủ hai đoạn được cung cấp sẵn nên đây chỉ là phép đo khâu trả lời.
- Điểm gốc tách khỏi phép thử phụ dùng quy tắc D32. Quy tắc ngày thay câu hợp lệ bằng mẫu từ chối đã kiểm tra nếu cả hai đoạn đều ngoài hiệu lực. Bước kế tiếp có thể đổi mã căn cứ theo cụm từ chung, giữ nguyên nội dung. Không sửa lỗi JSON và không loại mẫu khỏi mẫu số.

## Phát lại tại máy

Dùng cùng phiên bản kho mã và corpus. `export` khóa cấu hình, mã chạy và câu hỏi. Dùng thư mục trống cho thí nghiệm mới. Trên Colab chỉ cần [worker](../src/training/teacher_worker.py) và `outputs/teacher14/nf4/requests.json` trong cùng thư mục làm việc. Chạy `python -u teacher_worker.py` ở đó, đưa hai tệp `teacher_0.json` và `teacher_1.json` về thư mục `nf4` rồi kiểm tra bằng `review`. Dừng GPU sau khi kiểm tra đủ kết quả.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -X utf8 -m src.training.teacher_14b export nf4
# Sau khi có hai tệp kết quả từ GPU
& $py -X utf8 -m src.training.teacher_14b review nf4
```

Đối chiếu `review.json` với [phiếu chấm](teacher_14b_rubric.md). Lưu `marks.json` với `reviewer` bằng `codex_ai`, `sheet_sha256` của lần chạy và `marks` ánh xạ chỉ số từng đầu ra hợp lệ sang chuỗi hai chữ số. Câu trùng phải có điểm giống nhau. Lệnh dưới dùng số dư đo được của đúng phiên này. Nếu chạy một phiên mới, thay cả hai số. Phát lại trên đầu ra cũ không ghi trùng chi phí.

```powershell
& $py -X utf8 -m src.training.teacher_14b score nf4 --balances 199.58 199.29
```

So sánh `report.json` với [bản đã công bố](teacher_14b.json). Mở `outputs/teacher14/nf4/comparison.html` để xem từng cặp sau khi chấm, gồm nguồn, câu hỏi và tiêu chí trượt. Toàn bộ phản hồi, phiếu chấm và trang so sánh chỉ lưu tại máy. Cả 200 đầu ra ở trạng thái `pending_human` và bị loại khỏi huấn luyện. Bộ SFT Ngày 32 vẫn còn 118 mẫu cách ly, 42 mẫu chờ rà và 0 mẫu được người duyệt xác nhận.
