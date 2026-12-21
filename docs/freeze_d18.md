# Ngày 18 · Khóa bộ đánh giá v1

Đã khóa lúc **11:09:17 ngày 21/12/2026** giờ Việt Nam. [Manifest](../configs/split_manifest.json) ghi seed `20261217`, số byte, số dòng, SHA-256 của từng tệp, nguồn gốc nhãn và mục đích sử dụng. [Mã kiểm tra của manifest](../configs/split_manifest.sha256) là `97e4213714740b36466efdd2ae52b7ab32f30cd4889dc0f876d3b2749b045222`.

| Tập | Câu | Nhóm tình huống | Được dùng khi nào |
| --- | ---: | ---: | --- |
| Dev | 120 | 101 | Từ Ngày 19 để đánh giá và chọn cấu hình |
| Dev Adversarial | 30 | 30 | Khi phát triển để kiểm tra tình huống khó và mốc thời gian |
| Blind Test | 120 | 91 | Một đợt đánh giá cuối ở Ngày 43 |
| Release Adversarial | 30 | 30 | Cùng đợt đánh giá cuối ở Ngày 43 |

## Kiểm tra trước khi khóa

[Chương trình khóa](../src/utils/freeze_splits.py) xác nhận thư mục `data/train/` chỉ có tệp giữ chỗ. Chương trình chạy lại kiểm tra nguồn, thời điểm, số học, loại trùng, phân tầng và chia nhóm của [Ngày 17](splits_d17.md). Nội dung từng tệp trùng từng byte với bản tái tạo trước khi khóa. Không đổi câu hỏi, nhãn hoặc thành viên của tập nào trong Ngày 18.

Có 252 nhóm tình huống, 290 họ diễn đạt và 24 câu dành riêng cho Blind Test theo ràng buộc điều khoản giữ lại. Không nhóm hoặc họ nào bị tách. Kiểm tra trùng nghĩa bằng mô hình và rà soát của AI vẫn có thể bỏ sót các cách diễn đạt khác nhau của cùng tình huống.

## Ai đã rà nhãn

Cả 300 nhãn đều có `annotator=codex_ai`, `reviewer=codex_ai`, `review_status=ai_reviewed` và `human_approved=false`. Các lượt rà ban đầu có 194 cặp Gemini và Claude, 106 cặp Codex và Qwen. Chi tiết tên mô hình và số lượng từng tập có trong manifest. Số người duyệt độc lập là **0**. Việc giữ kín tập để chấm sau này không làm các nhãn do AI soạn và tự rà trở thành đánh giá độc lập.

- 155 nhãn có ít nhất một cờ `CHECK` trong lượt đầu. Trong đó 112 nhãn có lượt kiểm lại ngay trong nhật ký của nhãn và kết quả cuối là `OK`. Còn 43 nhãn có ý kiến đồng ý của một mô hình và lý do xử lý bất đồng, không có lượt kiểm lại riêng trong nhãn.
- Tính thêm hai nhãn được kiểm lại dù lượt đầu không có cờ, tổng cộng 114 nhãn có nhật ký kiểm lại. Tất cả đều kết thúc bằng `OK`.
- Nhật ký riêng Ngày 15 đối chiếu 30 câu về thời điểm của Ngày 14. Qwen gắn cờ 21 câu, Codex ghi lý do giữ từng nhãn. Các lượt này có thể trùng với thống kê trên. Đã kiểm tra mã băm bản gốc, nhận xét và quyết định giữ. Đây là kiểm tra lịch sử xử lý, chưa có thẩm định pháp lý độc lập.
- [Ngày 17](splits_d17.md) đã thay 16 câu có nguy cơ lộ đề hoặc trùng tình huống. Ngày 18 không loại thêm câu nào. Chưa chạy mô hình trả lời trên hai tập phát hành.

## Dùng từ Ngày 19

Bản cục bộ nằm ở `data/eval/v1/`. Thư mục `development/` và `release/` tách riêng. Bốn tệp JSONL và bản sao manifest đều ở chế độ chỉ đọc. Chỉ đưa thống kê và mã băm lên Git. Tệp nguồn và nhật ký cũ vẫn ở máy để lưu lịch sử. Không dùng các bản cũ cho đánh giá hoặc huấn luyện.

```python
from src.training.eval_data import load_dev

dev = load_dev()
dev_adv = load_dev("dev_adversarial")
```

[Bộ nạp](../src/training/eval_data.py) chỉ nhận hai tên tập phát triển. Nó đối chiếu manifest và mã băm của đúng tệp cần nạp trước khi đọc nhãn. Các lệnh tạo lại tập Ngày 17 đã dừng sau khi khóa. Không dùng nhãn đánh giá để sinh mẫu huấn luyện hoặc khai thác mẫu âm.

```powershell
.\.venv\Scripts\python.exe -m src.utils.freeze_splits
.\.venv\Scripts\python.exe -m src.utils.freeze_splits --before-training
.\.venv\Scripts\python.exe -m pytest tests/test_freeze_splits.py
```

Lệnh đầu kiểm tra bản v1 cục bộ bằng số byte, số dòng và SHA-256. Lệnh thứ hai kiểm tra thêm corpus và cấu hình điều khoản giữ riêng trước khi tạo dữ liệu huấn luyện. Hai lệnh này chỉ xử lý tệp phát hành dưới dạng byte. Kiểm thử trên GitHub dùng manifest công khai và dữ liệu giả. Ngày 18 chạy bằng CPU, không dùng Kaggle hoặc CU Colab.

## Nếu có sai lệch

Dừng quy trình phụ thuộc, giữ nguyên bản gặp lỗi và đối chiếu với manifest trong Git. Chỉ khôi phục từ bản sao có đúng mã băm v1. Lệnh khóa từ chối ghi đè. Đã thử đổi một byte trên bản sao của từng tệp phát hành, cả hai đều bị phát hiện. Chế độ chỉ đọc giúp tránh sửa nhầm. Người có quyền truy cập ổ đĩa vẫn có thể mở tệp hoặc thay đổi quyền. SHA-256 dùng để phát hiện thay đổi so với bản mốc.

Trước Ngày 43 phải khóa cả hệ thống đối chứng lẫn hệ thống cuối. Chỉ chấm hai hệ thống trong một đợt trên cùng tập phát hành. Nếu cần sửa sau khi xem kết quả, giữ kết quả cũ và dùng bộ kiểm định mới cho lần xác nhận tiếp theo.
