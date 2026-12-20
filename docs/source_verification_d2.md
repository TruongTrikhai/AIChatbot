# Đối chiếu nguồn pháp luật ngày 2

**Kết luận ngày 20/12/2026.** Có thể tải và kiểm tra nguồn của 17 văn bản trong [manifest](../configs/legal_manifest.yaml). Cần xác minh riêng hiệu lực từng điều khoản và độ đầy đủ của văn bản hướng dẫn trước khi dùng làm căn cứ trả lời.

## 1. Bằng chứng kiểm tra

Ngày 19/12 là mốc xác minh ban đầu trong manifest. Ngày 20/12 đã kiểm tra lại toàn bộ 17 trang, 19 PDF gốc và 14 PDF bổ sung từ Công báo. [Sổ kiểm tra nguồn](source_checks_d2.csv) ghi đường dẫn, tên tệp, số trang và SHA-256. Cột `snapshot` là đường dẫn tương đối dưới `outputs/d2_sources/` trên máy kiểm tra. Các bản tải nằm ngoài Git.

- **Nguồn gốc.** Cả 17 trang trả HTTP 200, khớp số hiệu, ngày ban hành và danh sách đính kèm. Có 16 mốc hiệu lực khớp. Cổng chỉ ghi ngày ban hành cho [18/VBHN-VPQH](https://vanban.chinhphu.vn/?pageid=27160&docid=217002). Cả 19 PDF mở được. Mã băm dùng để nhận diện tệp, chưa kiểm định chữ ký số hay hiệu lực toàn văn.
- **Khả năng trích xuất.** `pypdf` 7.3.1 trả chuỗi rỗng cho 786/888 trang, thuộc 16/19 PDF gốc. Poppler chỉ lấy được 0–132 ký tự không tính khoảng trắng trên mỗi tệp trong nhóm này, chủ yếu là thông tin ký. Ba tệp có chữ thuộc Luật BHXH 2024 và NĐ 399/2026, gồm cả phụ lục.
- **Nguồn chữ bổ sung.** Đã tìm được 14 tệp từ [Công báo](https://congbao.chinhphu.vn/) cho 13 văn bản. Poppler lấy được ít nhất 100 ký tự không tính khoảng trắng ở 817/819 trang. Đây là phép sàng lọc. Số ký tự không chứng minh chính xác nội dung hoặc cấu trúc bảng. Thuộc tính `text_source_url` trỏ đến trang tải theo số hiệu. Giữ nguyên nguồn gốc, so khớp nội dung và chỉ lập chỉ mục một lần cho từng phiên bản.
- **Nguồn phụ.** Ngày 19/12 ghi nhận HTTP 403 tại `vbpl.vn`. Ngày 20/12 truy cập được [trang chủ](https://vbpl.vn/) với HTTP 200. Chưa xác minh từng văn bản trên cổng này.

### Điểm cần chú ý khi nhập liệu

| Văn bản | Kết quả và cách xử lý |
| --- | --- |
| [Bộ luật Lao động 2019](https://congbao.chinhphu.vn/van-ban/nghi-quyet-so-45-2019-qh14-30232.htm) | Tiêu đề trang Công báo ghi nhầm loại là “Nghị quyết”. Đối chiếu 45/2019/QH14, nội dung PDF và trang gốc. Giữ loại Bộ luật. |
| [NĐ 145/2020](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-145-2020-nd-cp-32732.htm) | Dùng đủ cả hai tệp theo thứ tự. Trang PDF 16–17 trong phần 2 chứa hai biểu mẫu xoay ngang. Poppler chỉ lấy được đầu trang. Kiểm tra ảnh và bảng riêng. |
| [Luật 52/2026](https://vanban.chinhphu.vn/?pageid=27160&docid=220665) và [Luật 57/2026](https://vanban.chinhphu.vn/?pageid=27160&docid=220671) | Chưa có nguồn chữ đã kiểm tra. Cần tìm lại bản Công báo hoặc OCR và đối chiếu thủ công 9 trang mỗi luật. |

### Hiệu lực và quan hệ sửa đổi

- Trang 1 [bản hợp nhất 18](https://congbao.chinhphu.vn/van-ban/van-ban-hop-nhat-so-18-vbhn-vpqh-468971.htm) liệt kê 71/2025, 113/2025 và 124/2025. Các mốc có hiệu lực khác nhau, trong đó có ngày 01/07/2026. Bản hợp nhất chỉ phục vụ đối chiếu. Khoản 1 Điều 139 [Luật BHXH 2024](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm) sửa Luật ATVSLĐ 84/2015. Căn cứ này đã được gắn lại đúng văn bản.
- Điều 66 [NĐ 283/2026](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-283-2026-nd-cp-470103/67206.htm) đặt mốc chung 10/09/2026 và chấm dứt hiệu lực NĐ 12/2022. Khoản 2–3 đặt điều kiện hiệu lực riêng. Phải xét Điều 67 cho sự kiện chuyển tiếp. [NĐ 399/2026](https://xaydungchinhsach.chinhphu.vn/nghi-dinh-so-399-2026-nd-cp-quy-dinh-muc-luong-toi-thieu-tu-01-01-2027-11926110315241276.htm) thay NĐ 293/2025 từ 01/01/2027.
- Khoản 5, 7 và 8 Điều 1 Luật 52/2026 liên quan đến tiền lương, bảo hiểm và ngày nghỉ lễ. Đã bổ sung nhãn truy vấn. Ngày áp dụng chung theo Điều 6 là 01/03/2027. Đối chiếu riêng chuyển tiếp theo Điều 6 Luật 52 và Điều 2 Luật 57.
- Manifest chưa có bản độc lập của 71/2025, 113/2025, 124/2025, 35/2022 và 10/2024 đang được dẫn trong `amended_by`. Với BHTN lịch sử còn thiếu [NĐ 28/2015](https://vanban.chinhphu.vn/?docid=179249&pageid=27160) và [NĐ 61/2020](https://vanban.chinhphu.vn/?docid=200130&pageid=27160). Khi cần các căn cứ chưa có, gán `abstain` với `insufficient_evidence` hoặc chuyển người duyệt.

## 2. Danh mục đã kiểm tra

| Slug | Số hiệu | Vai trò (`role`) | Ngày ban hành | `valid_from` | `valid_to` (loại trừ) | URL chính thức (`vanban.chinhphu.vn`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `blld_2019` | `45/2019/QH14` | `current` | `2019-11-20` | `2021-01-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=198540) |
| `blld_vbhn_18_2026` | `18/VBHN-VPQH` | `consolidated` | `2026-02-12` | `null` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=217002) |
| `luat_52_2026` | `52/2026/QH16` | `upcoming` | `2026-11-21` | `2027-03-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=220665) |
| `nd_145_2020` | `145/2020/NĐ-CP` | `current` | `2020-12-14` | `2021-02-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=201967) |
| `nd_283_2026` | `283/2026/NĐ-CP` | `current` | `2026-07-15` | `2026-09-10` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=218871) |
| `nd_12_2022` | `12/2022/NĐ-CP` | `historical` | `2022-01-17` | `2022-01-17` | `2026-09-10` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=205182) |
| `nd_293_2025` | `293/2025/NĐ-CP` | `current` | `2025-11-10` | `2026-01-01` | `2027-01-01` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=215832) |
| `nd_74_2024` | `74/2024/NĐ-CP` | `historical` | `2024-06-30` | `2024-07-01` | `2026-01-01` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=210536) |
| `nd_399_2026` | `399/2026/NĐ-CP` | `upcoming` | `2026-11-02` | `2027-01-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=220166) |
| `luat_bhxh_2024` | `41/2024/QH15` | `current` | `2024-06-29` | `2025-07-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=211199) |
| `nd_158_2025` | `158/2025/NĐ-CP` | `current` | `2025-06-25` | `2025-07-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=214189) |
| `nd_159_2025` | `159/2025/NĐ-CP` | `current` | `2025-06-25` | `2025-07-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=214269) |
| `luat_viec_lam_2025` | `74/2025/QH15` | `current` | `2025-06-16` | `2026-01-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=214560) |
| `nd_374_2025` | `374/2025/NĐ-CP` | `current` | `2025-12-31` | `2026-01-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=216493) |
| `luat_viec_lam_2013` | `38/2013/QH13` | `historical` | `2013-11-16` | `2015-01-01` | `2026-01-01` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=171410) |
| `luat_atvsld_2015` | `84/2015/QH13` | `current` | `2015-06-25` | `2016-07-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=180606) |
| `luat_57_2026` | `57/2026/QH16` | `upcoming` | `2026-11-21` | `2027-03-01` | `null` | [Cổng Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=220671) |

---

## 3. Phạm vi sáu chủ đề

Phạm vi chủ đề bao gồm cả hai đầu. Hiệu lực văn bản loại trừ `valid_to`. `enabled` cho phép tìm ứng viên. Khi chưa chứng minh đủ điều kiện và ngoại lệ, hệ thống phải từ chối kết luận.

| Chủ đề (`topic`) | Ưu tiên | Trạng thái | `supported_from` | `supported_to` | Ghi chú biên coverage |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `contract_probation` | `core` | `enabled` | `2021-01-01` | `null` | Trước `2021-01-01` (BLLĐ 2012) → `abstain` |
| `wage_overtime` | `core` | `enabled` | `2024-07-01` | `null` | Lương tối thiểu trước `2024-07-01` (NĐ `38/2022` trở về trước) → `abstain` |
| `leave` | `core` | `enabled` | `2021-01-01` | `null` | Trước `2021-01-01` → `abstain` |
| `termination` | `core` | `enabled` | `2021-01-01` | `null` | Trước `2021-01-01` → `abstain` |
| `social_insurance` | `extended` | `enabled` | `2025-07-01` | `null` | Trước `2025-07-01` (Luật BHXH 2014) → `abstain` |
| `unemployment_insurance` | `extended` | `enabled` | `2015-01-01` | `null` | 2015–2025 chỉ trả lời khi Luật 38/2013 đủ căn cứ. Từ 2026 có Luật 74/2025 và NĐ 374/2025. |

---
