# Kiểm định tình huống SFT có căn cứ · 23/12/2026

**39/101 tình huống tổng hợp qua kiểm tra tự động, chưa có nhãn do người duyệt xác nhận.** Mỗi tình huống được chọn đều yêu cầu trả lời. Bộ này bổ sung cho [đợt tra cứu trước](sft_recovery.md), lưu riêng và chưa gộp để huấn luyện. [Báo cáo máy và mã băm](sft_scenarios.json) ghi kết quả trước và sau khi sửa.

## Những gì đã thay đổi

Viết câu hỏi theo hoàn cảnh của người lao động, doanh nghiệp, đại diện tập thể và cán bộ phụ trách. Ví dụ, người làm ca hỏi phạm vi thời gian của ca, một bên hòa giải cần ủy quyền, nhà máy muốn biết khi nào kiểm định thiết bị và việc kiểm định cần bảo đảm tiêu chí gì. Không đưa tên, địa chỉ hay hồ sơ cá nhân thật vào câu hỏi.

| Chỉ số | Kết quả |
|---|---:|
| Số câu được chọn lần đầu | 22 |
| Câu viết lại, cố định câu hỏi, nguồn và ngưỡng | 33 |
| Câu được bổ sung sau khi viết lại | 17 |
| Tình huống mới sau kiểm định | 39 |
| Câu có một / hai căn cứ | 33 / 6 |
| Nhận định được liên kết với đoạn nguồn | 45 |
| Chủ đề / điều luật / văn bản | 25 / 36 / 6 |
| Train / val dự thảo | 28 / 11 |

Các câu hai căn cứ kết hợp hai khoản trong cùng điều, chẳng hạn hạn gửi nội dung trước đối thoại và hạn công bố sau đối thoại. Chưa đo suy luận qua nhiều văn bản. Bộ mới chỉ có hành động trả lời, chưa phù hợp làm bộ huấn luyện độc lập. Luật an toàn, vệ sinh lao động và Bộ luật Lao động chiếm 26/39 mẫu. Tập val chỉ có một câu hai căn cứ. Câu trả lời đã được điều chỉnh dựa trên kết quả sàng lọc, vì vậy tỷ lệ đạt không đo khả năng tổng quát hóa của mô hình.

## Kiểm tra căn cứ

Nguồn là kho dự án đã khóa ở mốc hỏi 22/12/2026. Kiểm tra mã băm nội dung, mã phiên bản, nguồn chính thức, giới hạn thời gian và danh sách loại trừ trước khi chọn đoạn. Phân bố theo văn bản có trên Cổng Thông tin điện tử Chính phủ.

| Văn bản | Số câu |
|---|---:|
| [Luật An toàn, vệ sinh lao động](https://vanban.chinhphu.vn/?pageid=27160&docid=180606) | 14 |
| [Bộ luật Lao động](https://vanban.chinhphu.vn/?pageid=27160&docid=198540) | 12 |
| [Luật Bảo hiểm xã hội](https://vanban.chinhphu.vn/?pageid=27160&docid=211199) | 5 |
| [Nghị định 145/2020/NĐ-CP](https://vanban.chinhphu.vn/?pageid=27160&docid=201967) | 4 |
| [Luật Việc làm](https://vanban.chinhphu.vn/?pageid=27160&docid=214560) | 3 |
| [Nghị định 374/2025/NĐ-CP](https://vanban.chinhphu.vn/?pageid=27160&docid=216493) | 1 |

Mỗi câu có thêm một đoạn gây nhiễu, ưu tiên cùng điều rồi đến đoạn gần về từ ngữ trong cùng văn bản. Đảo vị trí bằng seed cố định. Trình kiểm tra Ngày 31 kiểm tra từng nhận định bằng NLI Ngày 24, trích dẫn, hiệu lực và đồ thị dẫn chiếu. Kiểm tra bổ sung đối chiếu chữ số và một số đơn vị như ngày làm việc, tháng và phần trăm với chính đoạn được viện dẫn. Phép kiểm tra này chưa đánh giá số viết bằng chữ hay quan hệ giữa các đại lượng.

Với mỗi nhận định, bỏ căn cứ đã gán rồi kiểm tra từng đoạn còn lại và cả phần ghép. Cả 69 lượt thử trên 39 câu được chọn đều không còn đạt ngưỡng hỗ trợ. Phép thử đánh giá khả năng phân biệt nguồn của bộ kiểm tra NLI. Chưa có đánh giá độc lập về tính đầy đủ của ngoại lệ, diễn giải hoặc mức độ trả lời đúng trọng tâm.

**62 câu giữ riêng** gồm 43 câu có cảnh báo trùng hoặc cùng nhóm, 17 câu chỉ trượt NLI, một câu chỉ trượt phép thử bỏ căn cứ và một câu trượt cả hai. Không gỡ cảnh báo trùng bằng cách viết lại câu hỏi.

## Kiểm tra rò rỉ

Kế thừa cách phân tập theo điều của bộ trước. Sàng lọc với 570 câu kiểm soát và 1.500 câu tra cứu cũ, cùng 416 vector khóa của Ngày 17. Với bộ khóa chỉ dùng cosine. Cấm dùng lại điều hoặc đoạn nguồn ở tập đối diện, kể cả đoạn gây nhiễu. Giữ ngưỡng cosine 0,75 với bộ đối chiếu, 0,78 trong bộ mới và Dice sau che số 0,45 khi có văn bản. Không phát hiện cảnh báo trong 741 cặp được giữ, gồm 308 cặp chéo có cosine lớn nhất 0,715747. Kiểm tra tự động vẫn có thể bỏ sót các cách diễn đạt tương đương.

## Rà tại máy và phát lại

Mở `outputs/sft_scenarios/scenarios.html` để rà 39 tình huống, sáu câu nhiều căn cứ ở đầu. Đối chiếu câu trả lời, từng nhận định, mã phiên bản đề xuất, toàn văn các đoạn, thời điểm, điều kiện và ngoại lệ. Xem các mẫu bị giữ ở `outputs/sft_scenarios/scenario_holds.html`. Tải phiếu JSON có tên người duyệt, nhãn và lý do. Phiếu không tự cấp quyền huấn luyện.

Hai đầu vào riêng tại `data/train/scenario_v1/` là `sft_scenarios.tsv` và `sft_scenario_edits.json`. Bảng TSV có bốn cột `source`, `topic`, `question`, `answer`. Mỗi mã nguồn gồm số văn bản, điều và khoản nếu có, phân cách bằng dấu chấm. Mỗi mã trong danh sách phân cách bằng dấu phẩy ứng với một nhận định phân cách bằng dấu gạch đứng. Bản sửa gắn với mã băm đầy đủ của dòng gốc. Để phát lại cần các đầu vào riêng, dữ liệu và mô hình cục bộ của đợt trước, cùng bộ nhớ đệm của lượt này.

```powershell
$py = ".\.venv\Scripts\python.exe"
$env:PYTHONPATH = "outputs/day10/vendor"
$env:OPENBLAS_NUM_THREADS = "1"
& $py -X utf8 -m src.utils.freeze_splits --before-training
if ($LASTEXITCODE) { throw "Snapshot mismatch" }
& $py -X utf8 -m src.training.sft_scenarios
if ($LASTEXITCODE) { throw "Scenario replay failed" }
Get-FileHash outputs/sft_scenarios/v1/report.json, docs/sft_scenarios.json
& $py -X utf8 -m src.training.sft_receipts scenarios
```

Để nhập phiếu đã tải, thêm đường dẫn sau tên hàng đợi `scenarios` hoặc `scenario_holds`. Sổ phiếu dùng chung thư mục `outputs/sft_recovery/receipts` và tách theo mã băm gói.

Bản đầu, các bản thử viết lại, tập giữ riêng và hai phần dự thảo chỉ lưu trong `outputs/sft_scenarios/v1/`. Không cộng bản đầu và bản thử vào số mẫu duy nhất. Mọi mẫu đều có `training_allowed=false`. Ba lượt tính trên RTX 3050 tại máy, 0 CU Colab. Gate C vẫn ở bước thử nghiệm.
