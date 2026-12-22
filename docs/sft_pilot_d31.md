# Ngày 31 · Thử nghiệm dữ liệu SFT

**Chưa mở sinh hàng loạt và huấn luyện.** Đã dựng 160 mẫu ChatML, trong đó 42 mẫu qua các bước tự động áp dụng cho mình và 118 mẫu bị cách ly. Chưa mẫu nào được người duyệt xác nhận. [Số liệu](sft_pilot_d31.json) · [Biên bản Gate C](gate_decisions.md) · [Bộ tình huống](../configs/sft_pilot_d31.tsv)

## Cách tạo bộ thử

[Ngày 26](teacher_selection.md) chưa chọn được teacher. Theo quyết định Ngày 30, Codex soạn tình huống và các câu trả lời dự thảo từ 26 cặp đoạn khác với 40 đoạn của Ngày 26. Chương trình ghép chúng theo quy tắc, đảo thứ tự đoạn với seed 20261222 và tạo thêm bốn mẫu bằng Calculator. Trường `teacher_model_revision` để null vì không chạy một teacher tạo sinh tự động. Không dùng student để tự chấm. Kết quả đo khả năng kiểm tra dữ liệu và các rủi ro của bộ thử. Chưa đánh giá được năng lực một teacher mới.

Mỗi mẫu có ba vai ChatML, dòng đầu của câu trả lời là mã hành động. Đầu vào dùng cùng các trường ngày hỏi, câu hỏi và đoạn trích như Ngày 25. Lời nhắc riêng của thử nghiệm yêu cầu bám vào nguồn đã cho. Mã phiên bản và mã đoạn của từng nhận định nằm ở phần thông tin kiểm tra. Dạng `calculate` còn nhận kết quả công cụ để diễn đạt lại. Hệ thống lưu ngày tạo, nguồn, mã băm, phiên bản lời nhắc, ngưỡng NLI, điểm, trạng thái rà và nhóm câu. Không đưa đáp án tham chiếu hoặc mã hành động kỳ vọng vào tin nhắn người dùng.

Đã kiểm tra snapshot Ngày 18, lọc điều khoản giữ riêng kể cả đoạn gây nhiễu, kiểm nguồn, hiệu lực đã hiệu chỉnh và đồ thị dẫn chiếu. Trong lúc chuẩn bị, phát hiện bản cũ của khoản 1 Điều 139 vẫn có trong corpus v1 nhưng bị giới hạn thời gian bởi lớp hiệu chỉnh. Đã thay đoạn này trước khi chạy. Không dùng câu hỏi hoặc nhãn Dev, Blind, Release để soạn mẫu. Sàng lọc Ngày 17 chỉ dùng các vector đối chiếu ẩn danh đã kiểm mã băm.

Lượt đầu có 124 mẫu, gồm 20 nhóm sáu câu và bốn bài tính. Sau khi thấy nhiều câu gần với các bộ trước, bổ sung 36 mẫu ở sáu nhóm khác. Giữ nguyên 124 mẫu ban đầu và ngưỡng kiểm tra. Mọi số liệu dưới đây tính trên toàn bộ 160 mẫu. Việc bổ sung có chủ đích nên không thể xem bộ thử là mẫu ngẫu nhiên của truy vấn thực tế.

## Kết quả

| Hành động dự kiến | Đã tạo | Qua sàng lọc tự động | Cách ly |
|---|---:|---:|---:|
| Trả lời | 78 | 10 | 68 |
| Hỏi thêm | 26 | 4 | 22 |
| Từ chối do thiếu căn cứ hoặc sai thời điểm | 26 | 4 | 22 |
| Chuyển chuyên gia | 13 | 11 | 2 |
| Ngoài phạm vi | 13 | 13 | 0 |
| Trình bày kết quả Calculator | 4 | 0 | 4 |
| **Tổng** | **160** | **42** | **118** |

Trong 78 câu trả lời có 52 câu dùng một đoạn kèm đoạn gây nhiễu và 26 câu cần cả hai đoạn. Có 17 câu thiếu quy định cần thiết, 9 câu chỉ được cấp phiên bản chưa có hiệu lực vào ngày sự kiện. Với 26 câu hỏi lại, người dùng thiếu một dữ kiện cần làm rõ. Các nhóm ngoài phạm vi hoặc cần phân xử chứng cứ không kèm trích đoạn.

| Kiểm tra | Đạt / áp dụng | Tỷ lệ |
|---|---:|---:|
| Cấu trúc ChatML và giới hạn độ dài văn bản | 160/160 | 100% |
| Cửa sổ và giới hạn sinh | 160/160 | 100% |
| Trạng thái hiệu lực đúng với kịch bản | 134/134 | 100% |
| Mã nguồn và phiên bản trích dẫn | 82/82 | 100% |
| Tất cả nhận định được verifier hỗ trợ | 52/78 | 66,67% |
| Điều kiện và ngoại lệ theo đồ thị | 80/82 | 97,56% |
| Kết quả khớp khi chạy lại Calculator | 4/4 | 100% |
| Qua kiểm tra trùng lặp theo nhóm | 44/160 | 27,50% |
| Qua mọi kiểm tra áp dụng trước bước trùng lặp | 134/160 | 83,75% |
| Qua mọi kiểm tra tự động áp dụng | 42/160 | 26,25% |

Mỗi bước có mẫu số riêng. Với 9 câu sai thời điểm, điều kiện đạt là tất cả đoạn đều bị bộ kiểm tra thời gian từ chối ở ngày sự kiện và mẫu yêu cầu dừng. Không coi đoạn đó là nguồn hợp lệ để trả lời. Với các câu không phát biểu quy tắc, chưa có bộ chấm độc lập về mức tự nhiên, độ chính xác hành động hoặc tính phù hợp của dữ kiện được hỏi lại. Nhãn hành động đặt trước nên không tính thành độ chính xác của mô hình.

### Vì sao 118 mẫu bị giữ

- 92 mẫu chỉ có cờ gần trùng. 22 mẫu có cả cờ gần trùng và thiếu hỗ trợ ngữ nghĩa. Hai mẫu về nhận nuôi con còn thiếu nguồn điều kiện theo đồ thị. Hai mẫu khác chỉ thiếu hỗ trợ ngữ nghĩa.
- Tổng cộng có **83 mẫu bị gắn cờ trực tiếp** và 33 mẫu cùng nhóm bị giữ theo. Trong các cờ trực tiếp, 48 mẫu gần vector Ngày 17, 60 mẫu gần câu Ngày 26–27 theo cosine, 23 mẫu tương tự về ký tự sau khi che số. Các nhóm này giao nhau. Không có trường hợp khớp chính xác với câu Ngày 26–27 sau chuẩn hóa. Không suy ra số câu trùng thực sự với bộ kiểm tra ẩn.
- Dùng BGE-M3 với ngưỡng cosine 0,75 cho bộ đối chiếu, 0,78 cho nội bộ, Dice 0,45 cho ký tự đã che số. Theo cách nhóm Ngày 27, các câu dùng chung điều hoặc gần trùng được nối trước khi gắn cờ cho cả nhóm. Có 51 nhóm sau khi nối. Không dùng danh tính hoặc nội dung câu kiểm tra ẩn để viết lại cho qua ngưỡng.
- mDeBERTa chạy trên 52 cặp nhận định và nguồn riêng biệt, tái sử dụng điểm nếu lặp nguyên cặp trong câu đa nguồn. Giữ ngưỡng tạm thời Ngày 24 là 0,998168 cho hỗ trợ và 0,105501 cho mâu thuẫn. Có 37 nhận định được hỗ trợ và 15 chưa đủ căn cứ theo bộ kiểm tra. Cần đọc lại cả hai loại vì NLI có thể bác nhầm hoặc bỏ sót điều kiện. Hai mẫu có cờ đồ thị cần đối chiếu thêm điều kiện được dẫn chiếu trước khi viết lại.
- Bốn bài phép năm đều lấy công thức, đơn vị, số và nguồn từ `annual_leave` phiên bản `d24-1`. Cả bốn đều có cờ cosine Ngày 17. Chạy lại cùng rule chỉ kiểm tra tính nhất quán. Cần chuyên gia rà quy tắc và dữ kiện trước khi dùng làm nhãn.

### Quyết định cho Ngày 32

Trong 42 mẫu chờ rà, 24 mẫu thuộc hai nhóm ngoài phạm vi và chuyển chuyên gia, chỉ 10 mẫu thuộc nhóm trả lời. Không có bài tính hoặc mẫu sai thời điểm nào qua toàn bộ bước tự động. Dùng riêng 42 mẫu này sẽ làm lệch phân bố. Giữ `training_allowed=false` cho cả 160 mẫu. Các ngưỡng chọn teacher Ngày 26 vẫn giữ nguyên. Tỷ lệ qua kiểm tra tự động không thay thế điểm đánh giá teacher.

Ưu tiên rà nguồn điều kiện, mẫu đa căn cứ, ca thời điểm và bài tính. Cần đánh giá teacher trên tình huống độc lập và duyệt phân tầng về hành động, độ tự nhiên, đúng nội dung và căn cứ. Chưa sinh 1.500–3.500 mẫu, chia train/val, tải dữ liệu lên Hub hay chạy QLoRA.

## Tài nguyên và tái lập

Hai lượt chấm NLI và hai lượt mã hóa BGE-M3 dùng RTX 3050 Laptop tại máy, tổng 15.636 token đầu vào, 71,95 giây tính cả khởi động, đỉnh bộ nhớ PyTorch 1.105 MiB. Không chạy Kaggle, Colab hoặc API ngoài. Nhật ký ghi 0 CU, số dư chuyển từ dòng trước. Không có tốc độ sinh teacher để báo cáo.

Cần snapshot và corpus cục bộ, đồ thị, tokenizer Ngày 10, môi trường CUDA và BGE-M3 Ngày 12, vector Ngày 17, trọng số NLI Ngày 24. Chạy từ thư mục gốc trong phiên PowerShell riêng.

```powershell
$env:PYTHONPATH = "outputs/day10/vendor"
$env:OPENBLAS_NUM_THREADS = "1"
$python = ".\.venv\Scripts\python.exe"
& $python -X utf8 -m src.utils.freeze_splits --before-training
if ($LASTEXITCODE) { throw "Snapshot mismatch" }
& $python -X utf8 -m src.training.sft_pilot_d31
if ($LASTEXITCODE) { throw "Pilot failed" }
Get-FileHash outputs/day31/report.json, docs/sft_pilot_d31.json
```

Trong `outputs/day31`, xem `review.md` để rà từng câu, `pilot.jsonl` cho toàn bộ mẫu, `quarantine.jsonl` và `await_review.jsonl` cho hai nhóm tách biệt. Các tệp kết quả và phiếu này chỉ lưu cục bộ. Không chỉnh sửa trực tiếp bản đã khóa. Lần phát lại kiểm tra mã băm đầu vào, cache điểm, nhật ký và kết quả. Khi đo mới, dùng thư mục phiên riêng vì thời gian và mã băm phiên sẽ thay đổi.
