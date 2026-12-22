# Chất lượng teacher trước Ngày 33

**Giữ Gate C ở bước thử nghiệm.** Qwen3-4B Q4_K_M kèm các quy tắc hỗ trợ đạt 121/130 câu trên bộ đã dùng để sửa, nhưng chỉ đạt 69/100 khi đổi nhóm điều luật. Chưa chọn teacher, chưa sinh hàng loạt và chưa chạy QLoRA. Các nhãn nội dung và văn phong do Codex chấm, chưa có người duyệt độc lập.

## Đo lại bằng cùng thang điểm

[Ngưỡng khóa trước](../configs/teacher_pilot.json) · [Kết quả chi tiết và ma trận hành động](teacher_candidate_d32.json) · [Báo cáo gốc](data_quality_d32.md)

| Chỉ số | Ngưỡng | D32 gốc | D32 lời nhắc mới | D32 có hỗ trợ | D26 lời nhắc mới | D26 có hỗ trợ |
|---|---:|---:|---:|---:|---:|---:|
| JSON hợp lệ | 98% | 121/130 | 130/130 | 130/130 | 100/100 | 100/100 |
| Đúng hành động | 90% | 81/130 | 90/130 | 128/130 | 76/100 | 91/100 |
| Nội dung đúng | 90% | 49/78 | 58/78 | 71/78 | 49/60 | **51/60** |
| Mã nguồn tồn tại | 100% | 111/111 | 99/99 | 76/76 | 72/72 | 62/62 |
| Đúng đủ căn cứ | 95% | 38/78 | 59/78 | 76/78 | 50/60 | **53/60** |
| Hỏi đúng dữ kiện | 90% | 0/26 | 0/26 | 25/26 | 0/20 | **4/20** |
| Từ chối đúng | 90% | 4/26 | 15/26 | 25/26 | 19/20 | 19/20 |
| Tự nhiên, tối đa 65 từ | 90% | 107/130 | 120/130 | 127/130 | 90/100 | 91/100 |
| Đạt đồng thời | 85% | 26/130 | 62/130 | 121/130 | 61/100 | **69/100** |

D32 gồm 26 nhóm, mỗi nhóm 5 câu. Bộ đối chiếu dùng lại 20 nhóm của [pilot D26](../configs/teacher_pilot.tsv), chạy mới với cùng lớp định dạng ngày và cùng trọng số. Mã điều luật và câu hỏi giữa hai bộ rời nhau. Cả hai bộ đều đã từng được xem và sử dụng, nên vẫn cần bộ mới được khóa độc lập trước khi quyết định chọn teacher. Không cộng hai cột thành một điểm chung. Điểm D26 trong bảng này thuộc lần chạy mới tại máy.

### Các thay đổi đã đo

- [Lệnh thử](../src/training/teacher_candidate.py) dùng lời nhắc có ví dụ, ép cấu trúc JSON ở llama.cpp và lưu đầu ra gốc. Chỉ gửi lời nhắc hệ thống cùng câu hỏi và hai đoạn nguồn cho mô hình. ID chỉ dùng ghép bản ghi. Đáp án mẫu, loại câu, hành động mong đợi và nguồn bắt buộc nằm ngoài đầu vào sinh.
- [Quy tắc hỗ trợ](../src/training/teacher_guard_d32.py) xét ngày sự kiện theo khoảng đóng ở đầu, mở ở cuối. Chỉ hỗ trợ dạng ngày của pilot. Nếu một trong hai đoạn nằm ngoài hiệu lực, hệ thống dừng để rà lại cả cặp. Cách này có thể từ chối thừa khi một đoạn đã đủ.
- Lượt hỏi bổ sung được kích hoạt bằng dấu hiệu ngôn ngữ. Một số điều kiện trong nguồn có mẫu hỏi riêng, phần còn lại dùng câu hỏi do mô hình sinh. Lượt chọn căn cứ đọc lại hai đoạn, kết hợp điểm trùng cụm từ và trích câu ngắn. Các quy tắc này được phát triển khi xem lỗi D32. Trùng cụm từ chưa chứng minh nội dung được nguồn hỗ trợ. Nhánh có hỗ trợ chỉ dùng chẩn đoán, tách khỏi ứng dụng và tập train.
- Thử riêng cách yêu cầu mô hình tự bỏ trống câu hỏi khi không thiếu dữ kiện. Mô hình vẫn hỏi cả 43/43 và 26/26 đầu vào, gồm 17 và 6 trường hợp đáng lẽ phải trả lời hoặc từ chối. Không dùng lượt này để quyết định hành động.

### Lỗi quan trọng

Ba ca hồi quy D32 đều chuyển đúng hành vi. Ca `7768126d8c337bb6` hỏi lại liệu các công việc có giá trị như nhau. Ca `91364b612532fb21` dừng do cả hai đoạn chưa có hiệu lực vào ngày sự kiện. Ca `426db0aea0eb1a3b` chỉ ra thiếu căn cứ cho nghĩa vụ công dân. Cả 9/9 ca ngoài hiệu lực đã dừng đúng.

Trên D26, trong 20 ca thiếu dữ kiện, hệ thống chọn hỏi lại 15 lần, trả lời luôn 4 lần và từ chối 1 lần. Chỉ 4 câu hỏi lại lấy đúng thông tin. Ví dụ khi cần xác định quan hệ với người kết hôn, mô hình lại hỏi ngày cưới. Trong 60 câu cần trả lời, có 3 câu thừa nguồn, 1 câu thiếu nguồn và 3 câu không được trả lời. Vẫn có câu nhầm chiều phủ định hoặc bỏ sót ngoại lệ. Việc có mã trích dẫn hợp lệ chưa bảo đảm câu trả lời đúng.

**Điều kiện thử tiếp.** Ưu tiên mô hình khác hoặc cơ chế xác định thông tin đã biết và còn thiếu từ từng điều kiện trong nguồn. Khóa một bộ mới 100–200 câu theo nhóm điều luật trước khi chạy. Trên cùng mẫu số như D26, cần tối thiểu 54/60 nội dung, 57/60 căn cứ, 18/20 lượt hỏi đúng và 85/100 đạt đồng thời, đồng thời giữ năm tiêu chí còn lại. Sau đó cần người có chuyên môn duyệt. 160 mẫu ChatML D32 vẫn gồm 42 mẫu chờ rà, 118 cách ly và 0 mẫu được duyệt. Không sử dụng bản chia thử để huấn luyện.

## Phát lại tại máy

Cần corpus và snapshot gốc, mô hình ở `outputs/day32`, llama.cpp ở `outputs/day11`, các dự đoán và phiếu chấm cục bộ. Mọi bản ghi chi tiết nằm dưới `outputs/day32_fix01/{regression,transfer}`. Mỗi thư mục con có biên bản giao thức và dự đoán. Các tệp `*_failures.json` liệt kê mã câu và tiêu chí trượt. [Bộ kiểm thử](../tests/test_teacher_candidate.py) chạy được độc lập với mô hình.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -X utf8 -m src.utils.freeze_splits --before-training
if ($LASTEXITCODE) { throw 'Snapshot mismatch' }
& $py -X utf8 -m src.training.teacher_candidate generate
& $py -X utf8 -m src.training.teacher_candidate review
& $py -X utf8 -m src.training.teacher_candidate report
& $py -X utf8 -m pytest -q tests/test_teacher_candidate.py --tb=short
```

Lệnh `generate` tận dụng cache đúng giao thức. Lệnh `review` tạo hai phiếu theo thứ tự đã xáo trộn. Khi chạy mới, cần chấm trước bước `report`. Đối chiếu từng câu với nguồn trong `local/protocol.json`. Tạo `raw_marks.json` và `guarded_marks.json` theo [hàm kiểm tra D26](../src/training/teacher_review.py), gắn `sheet_sha256` bằng `teacher_pilot.digest` của phiếu tương ứng và `reviewer` là `codex_ai` cho lượt chấm AI. Mỗi chỉ số bắt đầu từ 0 có đầu ra hợp lệ nhận hai chữ số 0 hoặc 1, lần lượt cho nội dung và văn phong. Mọi phiếu gắn với kết quả cụ thể. Đổi mô hình, lời nhắc hoặc quy tắc cần thư mục chạy mới. Báo cáo không mở quyền huấn luyện.

Tám phiên RTX 3050 Laptop dùng tổng 500,90 giây, đỉnh bộ nhớ GPU quan sát được 2.961 MiB, 268.731 token vào, 13.474 token ra, 0 CU Colab. Chi phí gồm cả hai lượt thử hỏi bổ sung bị loại. Xem [sổ tính toán](../logs/compute_budget.csv).
