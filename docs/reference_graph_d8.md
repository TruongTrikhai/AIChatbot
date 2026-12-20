# Ngày 8 · Đồ thị dẫn chiếu theo ngày áp dụng

Ngày 20/12/2026, hai lần dựng đồ thị cuối từ [dữ liệu ngày 7](chunker_d7.md) cho cùng SHA-256 `6aee273424bab4f008ca0a8f5231c1fe6782e940200ef2712de0f767f91376ba`. Lượt `20261220T115701Z-849f51d67f` ghép 7.584 mảnh thành 7.540 phiên bản. Có 1.531 phiên bản nguồn chứa tổng cộng 3.294 lượt dẫn chiếu nhận diện được. Không phát hiện mã cha bị thiếu.

## Kết quả và phạm vi

[Bảng theo văn bản](reference_checks_d8.csv) thống kê mọi phiên bản, gồm cả văn bản lịch sử và sắp có hiệu lực. Mỗi lượt sau khi tách danh sách điểm, khoản hoặc điều được tính riêng.

| Trạng thái khi dựng | Lượt | Diễn giải |
| --- | ---: | --- |
| `resolved` | 3.104 | Tìm thấy mã đích trong kho. Phiên bản cụ thể được chọn lúc truy vấn. |
| `unresolved` | 114 | Có 54 lượt dẫn tới 48 mã thuộc 16 văn bản ngoài kho. 58 lượt chỉ nhận diện được tên văn bản ngoài và 2 lượt nêu bản luật khác năm. |
| `ambiguous` | 76 | Có 52 lượt nằm trong ngữ cảnh sửa đổi, 23 lượt chưa rõ bản luật và 1 danh sách không rõ đích. |

[Danh sách 190 lượt cần rà](reference_issues_d8.csv) gồm mã nguồn, vị trí bắt đầu trong văn bản chuẩn hóa NFC và rút gọn khoảng trắng, loại quan hệ, mã đích nếu có và lý do. Bản cục bộ `unresolved.jsonl` có thêm cụm chữ nhận diện được. Chỉ số `normalized_start` dùng để kiểm tra bộ nhận diện. Khi trích dẫn nguyên văn, quay lại các mảnh gốc.

Sáu nhóm quan hệ gồm 2.334 dẫn chiếu nội bộ, 629 dẫn chiếu từ văn bản hướng dẫn đến luật được hướng dẫn, 188 dẫn chiếu khác văn bản, 125 ngoại lệ, 17 chuyển tiếp và 1 định nghĩa. Các số liệu phản ánh kết quả của bộ quy tắc nhận diện theo ngữ cảnh. Chưa có bộ chuẩn độc lập để đo độ chính xác và tỷ lệ bỏ sót. Chỉ dẫn chung đến tên luật mà không có số điều, khoản hoặc điểm nằm ngoài phạm vi bộ nhận diện này.

## Cách chọn phiên bản

Đồ thị lưu danh sách cạnh theo `source_version_id`. Mỗi cạnh có `target_provision_id`, `reference_type` và `resolve_status`. Hàm `resolve` kiểm tra ngày áp dụng của nguồn rồi tìm phiên bản đích thỏa `valid_from <= ngày áp dụng < valid_to`. Kết quả chỉ có `target_version_id` khi xác định được một phiên bản duy nhất. Nếu không có phiên bản phù hợp hoặc có nhiều khoảng chồng nhau, kết quả giữ lý do để người dùng kiểm tra.

Ví dụ thực tế, khoản 2 Điều 139 Luật BHXH 2024 dẫn tới điểm e khoản 3 Điều 57 Luật Việc làm 2013. Kiểm tra ngày 31/12/2025 tìm được mã đích. Ngày 01/01/2026 trả về `no_effective_version` theo mốc của danh mục. Đồ thị không tự chuyển liên kết sang luật khác. Trường hợp khoản 3 Phụ lục NĐ 74/2024 được kiểm tra riêng để bảo đảm đích là `74-2024-ND-CP_PL_3`.

| Ngày áp dụng | Chọn được phiên bản | Chưa xác định | Mơ hồ |
| --- | ---: | ---: | ---: |
| 31/12/2025 | 2.387 | 60 | 76 |
| 01/01/2026 | 2.472 | 76 | 76 |
| 09/09/2026 | 2.472 | 76 | 76 |
| 10/09/2026 | 2.611 | 99 | 69 |
| 20/12/2026 | 2.611 | 99 | 69 |
| 01/01/2027 | 2.611 | 98 | 69 |

Bảng này xét riêng các nguồn đang trong khoảng hiệu lực ở từng ngày. Dữ liệu ngày 7 dùng mốc cấp văn bản. Khi điều kiện chuyển tiếp đã được xác nhận từ bên ngoài, bên gọi có thể truyền `Transition` gồm mã phiên bản nguồn, mã điều khoản đích, mã phiên bản quy định chuyển tiếp và ngày sự kiện trước đó để tra đích. Hệ thống kiểm tra hiệu lực của nguồn chuyển tiếp, chặn mốc tương lai và báo mơ hồ khi nhiều quy tắc cùng được chọn. Chưa tự suy luận điều kiện chuyển tiếp từ nội dung hồ sơ. Các ca có nhiều phiên bản của cùng một mã và điều kiện chuyển tiếp dùng dữ liệu giả trong kiểm thử.

## 25 câu BHXH

Có 22 nhóm tình huống, 8 câu dễ, 13 trung bình và 4 khó. Gồm 22 câu trả lời trực tiếp, 2 câu cần hỏi thêm và 1 câu nằm trước ngày hỗ trợ 01/07/2025. Đợt này dùng 27 mã căn cứ từ [Luật BHXH 2024](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm), [NĐ 158/2025](https://vanban.chinhphu.vn/?pageid=27160&docid=214189) và [NĐ 159/2025](https://congbao.chinhphu.vn/tai-ve-van-ban-so-159-2025-nd-cp-45253-57094?format=pdf#page=2).

Cả 130 câu dự thảo của 5 đợt dùng 141 mã căn cứ khác nhau. Tất cả khớp mã phiên bản và ngày áp dụng trong dữ liệu đã chia. Cần duyệt nội dung pháp lý và kiểm tra trùng ngữ nghĩa trước khi khóa tập. Codex soạn nhãn. Gemini Web và Antigravity góp ý trường hợp kiểm thử đồ thị bằng ví dụ giả. Nhãn và toàn bộ chữ trích lưu ngoài Git.

## Chạy lại

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.ingestion.reference_graph data/processed/day7/20261220T114303Z-2abf2a441e/report.json
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_contract_block data/processed/day5/20261220T112146Z-d27032bfb0/report.json data/eval/block_01_contract_probation.jsonl data/eval/pilot_d3/self_reviewed.jsonl --wages data/eval/block_02_wage_overtime.jsonl --leave data/eval/block_03_leave.jsonl --termination data/eval/block_04_termination.jsonl --chunks data/processed/day7/20261220T114303Z-2abf2a441e/report.json --social-insurance data/eval/block_05_social_insurance.jsonl
.\.venv\Scripts\python.exe -m pytest -q
```

Sau khi tạo đồ thị, dùng thư mục chứa `report.json` vừa in ra để thay mã lượt chạy dưới đây.

```python
from datetime import date
from pathlib import Path
from src.ingestion.reference_graph import ReferenceGraph

graph = ReferenceGraph.load(Path("data/processed/day8/20261220T115701Z-849f51d67f/reference_graph.json"))
for edge in graph.resolve("41-2024-QH15_D139_K2_v1", date(2026, 1, 1)):
    print(edge["target_provision_id"], edge["resolve_status"], edge["reason"])
```
