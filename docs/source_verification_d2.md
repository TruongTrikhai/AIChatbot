# Báo cáo Đối chiếu Nguồn Pháp luật Chính thống — Ngày 2 (`D2`)

> **Ngày xác minh trực tiếp:** `2026-12-19`  
> **Cổng nguồn chính thức đã kiểm tra:** `https://vanban.chinhphu.vn/` (HTTP `200 OK` toàn bộ 17 văn bản, kèm tệp PDF ký số trên `datafiles.chinhphu.vn`) và kiểm tra khả năng truy cập tự động `https://vbpl.vn/` (trả về `HTTP 403 Forbidden` đối với automated client → cần giữ `vanban.chinhphu.vn` làm nguồn crawl tự động chính và hỗ trợ manual fallback ở D3).  
> **Tệp manifest đã cập nhật:** [legal_manifest.yaml](file:///d:/Chatbot/configs/legal_manifest.yaml) (`manifest_version: "1.0.0-d2"`, `approved_for_ingestion: true`).

---

## 1. Các Phát hiện Trọng yếu khi Đối chiếu Trực tiếp (`F01`, `F02`, `V21-05`)

Việc đối chiếu trực tiếp tại ngày `2026-12-19` đã phát hiện **4 thay đổi pháp lý thực tế** mà nếu bỏ qua (chỉ giữ danh mục nháp ban đầu) sẽ gây sai lệch hiệu lực nghiêm trọng:

1. **Nghị định `12/2022/NĐ-CP` đã hết hiệu lực từ `10/09/2026`:**
   - Đã bị thay thế toàn bộ bởi **Nghị định `283/2026/NĐ-CP`** (ban hành `15/07/2026`, hiệu lực `10/09/2026`, `docid=218871`).
   - Hành động: Chuyển `12/2022/NĐ-CP` sang `role: "historical"` với `valid_to: "2026-09-10"` (quy ước loại trừ), đồng thời thêm `283/2026/NĐ-CP` là văn bản hiện hành (`role: "current"`).
2. **Nghị định `399/2026/NĐ-CP` đã ban hành nhưng chưa có hiệu lực (`upcoming`):**
   - Ban hành `02/11/2026`, hiệu lực từ `01/01/2027` (`docid=220166`), thay thế **Nghị định `293/2025/NĐ-CP`** (hiện hành toàn năm 2026, `valid_to: "2027-01-01"`).
   - Đây là dữ liệu thực tế hoàn hảo cho temporal edge-case của `V21-05` (*văn bản đã ban hành nhưng chưa có hiệu lực tại `applicable_date = 2026-12-19`*).
3. **Văn bản hợp nhất & Luật sửa đổi cuối năm 2026 cho BLLĐ 2019, Luật Việc làm và Luật ATVSLĐ:**
   - Bổ sung **Văn bản hợp nhất `18/VBHN-VPQH`** (`12/02/2026`, `docid=217002`) hợp nhất các sửa đổi của BLLĐ 2019 đến đầu năm 2026 (`41/2024/QH15`, `71/2025/QH15`, `113/2025/QH15`, `124/2025/QH15`).
   - Bổ sung **Luật `52/2026/QH16`** (`21/11/2026`, hiệu lực `01/03/2027`, `docid=220665`) sửa đổi BLLĐ & Luật Việc làm, và **Luật `57/2026/QH16`** (`21/11/2026`, hiệu lực `01/03/2027`, `docid=220671`) sửa đổi Luật ATVSLĐ — cả hai đều mang `role: "upcoming"`.
4. **Đủ văn bản hướng dẫn cốt lõi cho 2 chủ đề mở rộng (`social_insurance`, `unemployment_insurance`):**
   - `social_insurance`: Đã xác minh **NĐ `158/2025/NĐ-CP`** (BHXH bắt buộc, `docid=214189`) và **NĐ `159/2025/NĐ-CP`** (BHXH tự nguyện, `docid=214269`) đi cùng Luật BHXH `41/2024/QH15` (cùng hiệu lực `01/07/2025`).
   - `unemployment_insurance`: Đã xác minh **NĐ `374/2025/NĐ-CP`** (hướng dẫn BHTN, `docid=216493`) đi cùng Luật Việc làm `74/2025/QH15` (cùng hiệu lực `01/01/2026`) và giữ Luật `38/2013/QH13` cho giai đoạn lịch sử `2015-01-01` → `2025-12-31`.

---

## 2. Bảng Tổng hợp 17 Văn bản Đã Xác minh (HTTP `200 OK`)

| Slug | Số hiệu | Vai trò (`role`) | Ngày ban hành | `valid_from` | `valid_to` (loại trừ) | URL chính thức (`vanban.chinhphu.vn`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `blld_2019` | `45/2019/QH14` | `current` | `2019-11-20` | `2021-01-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=198540` |
| `blld_vbhn_18_2026` | `18/VBHN-VPQH` | `consolidated` | `2026-02-12` | `2026-02-12` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=217002` |
| `luat_52_2026` | `52/2026/QH16` | `upcoming` | `2026-11-21` | `2027-03-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=220665` |
| `nd_145_2020` | `145/2020/NĐ-CP` | `current` | `2020-12-14` | `2021-02-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=201967` |
| `nd_283_2026` | `283/2026/NĐ-CP` | `current` | `2026-07-15` | `2026-09-10` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=218871` |
| `nd_12_2022` | `12/2022/NĐ-CP` | `historical` | `2022-01-17` | `2022-01-17` | `2026-09-10` | `https://vanban.chinhphu.vn/?pageid=27160&docid=205182` |
| `nd_293_2025` | `293/2025/NĐ-CP` | `current` | `2025-11-10` | `2026-01-01` | `2027-01-01` | `https://vanban.chinhphu.vn/?pageid=27160&docid=215832` |
| `nd_74_2024` | `74/2024/NĐ-CP` | `historical` | `2024-06-30` | `2024-07-01` | `2026-01-01` | `https://vanban.chinhphu.vn/?pageid=27160&docid=210536` |
| `nd_399_2026` | `399/2026/NĐ-CP` | `upcoming` | `2026-11-02` | `2027-01-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=220166` |
| `luat_bhxh_2024` | `41/2024/QH15` | `current` | `2024-06-29` | `2025-07-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=211199` |
| `nd_158_2025` | `158/2025/NĐ-CP` | `current` | `2025-06-25` | `2025-07-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=214189` |
| `nd_159_2025` | `159/2025/NĐ-CP` | `current` | `2025-06-25` | `2025-07-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=214269` |
| `luat_viec_lam_2025` | `74/2025/QH15` | `current` | `2025-06-16` | `2026-01-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=214560` |
| `nd_374_2025` | `374/2025/NĐ-CP` | `current` | `2025-12-31` | `2026-01-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=216493` |
| `luat_viec_lam_2013` | `38/2013/QH13` | `historical` | `2013-11-16` | `2015-01-01` | `2026-01-01` | `https://vanban.chinhphu.vn/?pageid=27160&docid=171410` |
| `luat_atvsld_2015` | `84/2015/QH13` | `current` | `2015-06-25` | `2016-07-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=180606` |
| `luat_57_2026` | `57/2026/QH16` | `upcoming` | `2026-11-21` | `2027-03-01` | `null` | `https://vanban.chinhphu.vn/?pageid=27160&docid=220671` |

---

## 3. Phạm vi Chủ đề & Khoảng Lịch sử Hỗ trợ (`V21-05`)

| Chủ đề (`topic`) | Ưu tiên | Trạng thái | `supported_from` | `supported_to` | Ghi chú biên coverage |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `contract_probation` | `core` | `enabled` | `2021-01-01` | `null` | Trước `2021-01-01` (BLLĐ 2012) → `abstain` |
| `wage_overtime` | `core` | `enabled` | `2024-07-01` | `null` | Lương tối thiểu trước `2024-07-01` (NĐ `38/2022` trở về trước) → `abstain` |
| `leave` | `core` | `enabled` | `2021-01-01` | `null` | Trước `2021-01-01` → `abstain` |
| `termination` | `core` | `enabled` | `2021-01-01` | `null` | Trước `2021-01-01` → `abstain` |
| `social_insurance` | `extended` | `enabled` | `2025-07-01` | `null` | Trước `2025-07-01` (Luật BHXH 2014) → `abstain` |
| `unemployment_insurance` | `extended` | `enabled` | `2015-01-01` | `null` | Lịch sử `38/2013/QH13` đến `2025-12-31`, hiện hành `74/2025/QH15` + `374/2025/NĐ-CP` từ `2026-01-01` |

---

## 4. Khuyến nghị Kỹ thuật cho Ngày 3 (`crawler.py`)

- Sử dụng `official_source_url` (`vanban.chinhphu.vn`) để lưu HTML metadata snapshot và tải toàn bộ tệp PDF ký số trong `official_pdf_urls` (`datafiles.chinhphu.vn`), tính `SHA-256` (`content_hash`) cho từng snapshot.
- Do `vbpl.vn` chặn automated HTTP (`403 Forbidden`), thiết kế `crawler.py` hỗ trợ **manual snapshot import** cho bất kỳ văn bản nào cần bổ sung từ `vbpl.vn` hoặc nguồn cục bộ.
