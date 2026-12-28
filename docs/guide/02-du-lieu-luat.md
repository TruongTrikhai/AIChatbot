# Từ văn bản gốc đến kho luật có phiên bản

Bạn sẽ biết cách lần từ một đoạn tìm được về tệp nguồn, trang và vị trí trong bản chữ đã xử lý.
Bạn sẽ hiểu vì sao cùng một điều có thể có nhiều mã, vì sao một bản quét đọc được vẫn bị loại và cách xử lý sửa đổi.
Cuối cùng, bạn sẽ biết phần mềm kiểm tra những gì trước khi đổi cả bộ dữ liệu.

## Chọn nguồn trước khi lấy chữ

Nếu chỉ giữ tệp tải về, người sau khó biết đó là bản gốc, bản hợp nhất hay văn bản sắp áp dụng.
**Manifest** là danh mục khai báo nguồn và phạm vi sử dụng.
Mỗi mục mô tả một văn bản, vai trò, ngày tháng, chủ đề và nơi lấy bản chính thức.

Xem mục `blld_2019` trong [`legal_manifest.yaml`](../../configs/legal_manifest.yaml).
Danh mục ghi Bộ luật Lao động số 45/2019/QH14 ban hành ngày **20/11/2019**, có hiệu lực từ **01/01/2021**. Ngày xác minh nguồn là **19/12/2026**.
Ba ngày trả lời những câu hỏi khác nhau. Lấy ngày ban hành làm ngày bắt đầu có thể đưa luật vào quá sớm.

| Trường trong [`legal_manifest.yaml`](../../configs/legal_manifest.yaml) | Khi đọc cần hỏi gì? |
|---|---|
| `doc_slug`, `doc_number` | Chương trình gọi nguồn bằng tên nào, người đọc tra theo số hiệu nào? |
| `official_source_url`, `official_pdf_urls` | Trang giới thiệu và các tệp PDF giữ nguyên bố cục trang nằm ở đâu? |
| `official_source_url`, `official_pdf_urls` | Trang giới thiệu và các tệp PDF, định dạng tài liệu giữ bố cục trang, nằm ở đâu? |
| `text_source_url` | Có thể lấy bản có lớp chữ để đối chiếu ở đâu? |
| `amended_by`, `supersedes` | Văn bản nào sửa nguồn này, nguồn này thay văn bản nào? |
| `last_verified_at` | Lần kiểm tra nguồn ghi trong danh mục là khi nào? |

[`load_legal_manifest`](../../src/ingestion/manifest.py) đọc cấu hình và kiểm tra trường dữ liệu.
[`LegalManifest.get_required_documents`](../../src/ingestion/manifest.py) chọn nguồn cần lấy.
Trạng thái `verified` xác nhận nguồn trong danh mục. Từng khoản vẫn cần kiểm tra hiệu lực riêng.

Theo [`corpus_d10.md`](../corpus_d10.md), từ **17 nguồn**, nhóm đưa **14 văn bản** vào **corpus** v1, tức kho văn bản dùng để tìm kiếm.
Bản hợp nhất giúp đọc các thay đổi cùng chỗ. Dự án tách nó khỏi nguồn gốc dùng để trích.
Hai luật chỉ có bản nhận dạng từ ảnh cũng nằm ngoài kho tìm kiếm.

## Lưu nguyên trạng mỗi lần lấy

Một trang có thể giữ nguyên địa chỉ nhưng đổi tệp đính kèm.
**Crawler** là chương trình thu thập tệp theo danh sách.
**Snapshot** là bộ tệp cùng biên bản tại một lần thu thập.
**Hash** là mã băm tính từ nội dung. Hàm [`sha256`](../../src/ingestion/crawler.py) dùng thuật toán SHA-256 để tạo mã này.

**Ví dụ minh họa.** Một văn bản có 2 tệp. Lần sau vẫn đủ 2 tệp nhưng mã băm tệp thứ 2 đổi.
Đếm tệp sẽ bỏ sót thay đổi. So từng đường dẫn và mã băm cho biết tệp cần mở lại.

[`crawl`](../../src/ingestion/crawler.py) thực hiện các việc sau.

- Kiểm tra danh mục đã được duyệt và mã băm trước, sau khi đọc có trùng nhau không.
- Gọi `_assets` để đối chiếu từng nguồn bắt buộc với bảng kiểm kê [`source_checks_d2.csv`](../source_checks_d2.csv).
- Tạo thư mục mới mang mã lần chạy. `Fetcher.get` giới hạn yêu cầu và không tự đi theo chuyển hướng.
- `_collect` lấy tệp, kiểm định dạng và nội dung, tính mã băm rồi lưu tệp và trả thông tin xuất xứ. Chế độ `offline` đọc tệp có sẵn.
- Ghi lỗi theo đường dẫn. Chỉ coi một văn bản là đủ khi mọi tệp dự kiến đều đạt.
- Ghi tệp tạm rồi đổi thành `index.json`, tức biên bản có cấu trúc để chương trình đọc lại.

[`verify`](../../src/ingestion/crawler.py) kiểm lại bộ đã lưu.
[`test_changed_online_pdf_is_preserved_and_never_masked_by_manual_copy`](../../tests/test_crawler.py) giả lập một PDF tải về có mã băm khác dự kiến. Chương trình giữ tệp mới, đánh dấu cần rà và không lấy bản lưu thủ công để thay thế.
Nếu ghi đè bản cũ, ta mất khả năng giải thích vì sao kết quả tìm hôm qua khác hôm nay.
Mã băm khác chỉ cho biết dữ liệu khác. Một thay đổi bố cục cũng có thể làm cả tệp đổi.

## Đọc trang và nhận diện điều, khoản, điểm

Một trang có thể bắt đầu giữa câu. Một điều có thể nằm trên nhiều trang.
**Parser** là chương trình nhận diện cấu trúc từ chuỗi chữ.
Nó cần giữ cả vị trí trên trang lẫn quan hệ giữa các phần.

**Ví dụ minh họa.** Giả sử văn bản có các dòng sau.

> Điều 8. Hồ sơ  
> 1. Hồ sơ gồm các giấy sau  
> a) Đơn đề nghị  
> b) Giấy xác nhận

Phần “Hồ sơ gồm các giấy sau” nằm ở khoản 1.
Điểm b có đường đi Điều 8 → Khoản 1 → Điểm b.
Nếu gom luôn cả hai điểm vào chữ của khoản rồi lại lưu từng điểm, cùng một câu bị tính nhiều lần.
Nếu bỏ câu dẫn, người đọc không biết giấy xác nhận dùng cho việc gì.

[`extract_pdf`](../../src/ingestion/parse_snapshot.py) lấy chữ từ PDF. [`prepare_pages`](../../src/ingestion/parse_snapshot.py) chuẩn hóa xuống dòng, bỏ một số dòng đầu trang, ghép chữ và ghi vị trí từng trang.
[`parse_legal_text`](../../src/ingestion/legal_parser.py) nhận diện điều, khoản, điểm ở đầu dòng và chia văn bản thành các phần không chồng nhau.
**Offset** là vị trí tính từ đầu bản chữ đã chuẩn bị. Python đếm từ 0 theo ký tự Unicode, kể cả ký tự xuống dòng.
`hierarchy_path` lưu đường đi. Cắt `text[start:end]` sẽ lấy từ vị trí `start` đến ngay trước `end`.

Một số bẫy cần kiểm riêng.

| Dòng dễ đọc nhầm | Cách kiểm tra trong dự án |
|---|---|
| Số thập phân hoặc số tiền giống số khoản | [`test_decimals_money_and_cross_references_are_not_markers`](../../tests/test_legal_parser.py) |
| Điều mới được trích trong ngoặc kép của điều sửa đổi | [`test_embedded_amendment_belongs_to_parent`](../../tests/test_legal_parser.py) |
| Biểu mẫu đánh số lại trong phụ lục | [`test_annex_forms_do_not_overwrite_main_articles`](../../tests/test_legal_parser.py) |
| Đúng chữ nhưng gắn sai khoản cha | [`test_same_text_wrong_parent_or_label`](../../tests/test_legal_parser.py) |

[`validate_structure`](../../src/ingestion/legal_parser.py) và [`audit_document`](../../src/ingestion/completeness.py) kiểm cấu trúc và độ đầy đủ.
Bảng lương theo địa bàn có cách đọc riêng trong [`extract_tables`](../../src/ingestion/wage_tables.py).
Theo [`corpus_d10.md`](../corpus_d10.md), kho đã xuất có **72 mục địa bàn lương**.
Đếm đủ mục vẫn có thể sai ranh giới. Xem phạm vi kiểm tra trong [`parser_completeness_d6.md`](../parser_completeness_d6.md).

## Khi trang chỉ là ảnh

Ảnh quét không có chuỗi chữ để cắt theo vị trí.
**OCR** (optical character recognition) là nhận dạng chữ từ ảnh.
Phần mềm dựng ảnh trang rồi đoán ký tự. Một chữ số đọc nhầm có thể đổi hẳn thời hạn.

**Ví dụ minh họa.** Nếu ảnh ghi 15 ngày nhưng máy đọc thành 75 ngày, lỗi chỉ nằm ở 1 ký tự.
Cả hai chuỗi đều hợp lệ về hình thức nên kiểm tra kiểu số không phát hiện được.

[`recognize`](../../src/ingestion/scan_pages.py) kiểm mã băm mô hình tiếng Việt, dùng `pdftoppm` dựng ảnh rồi gọi Tesseract để nhận dạng chữ.
[`_parse_one`](../../src/ingestion/parse_snapshot.py) đánh dấu các khối có trang OCR. [`chunk_block`](../../src/ingestion/chunker.py) từ chối khối mang cờ `ocr`.
Theo [`corpus_d10.md`](../corpus_d10.md), **13 khối OCR** được giữ riêng, gồm **8 điều chưa có hiệu lực khi xuất kho**, **4 khối thông tin mô tả** và **1 biểu mẫu**.
AI, tức trí tuệ nhân tạo, đã rà ảnh. Việc rà đó chưa cho phép trích chúng như nguồn gốc.
Hệ quả là hệ thống có thể biết chữ cũ đáng ngờ nhưng chưa đủ căn cứ để đưa chữ mới.

## Đọc mã của một đoạn

Tên điều cho biết địa chỉ. Khi điều ấy đổi chữ hoặc dài quá, ta còn cần biết bản nào và phần nào.
**Chunk** là đoạn nhỏ mà máy có thể tìm riêng. **ID** là mã nhận diện.
Hãy đọc mã trong [`test_distinct_ids_and_exact_provenance`](../../tests/test_chunker.py) từ trái sang phải.

| Mức | Mã theo [`test_chunker.py`](../../tests/test_chunker.py) | Ý nghĩa |
|---|---|---|
| `provision_id` | `45-2019-QH14_D2_K1_ddd` | Điểm đ ở khoản 1 Điều 2 của văn bản trong mẫu |
| `version_id` | `45-2019-QH14_D2_K1_ddd_v1` | Phiên bản của điểm đó |
| `chunk_id` | `45-2019-QH14_D2_K1_ddd_v1_c01` | Đoạn đầu của phiên bản |
| `parent_provision_id` | `45-2019-QH14_D2_K1` | Khoản chứa điểm |

[`provision_id`](../../src/ingestion/chunker.py) thay `/` bằng `-` và `Đ` bằng `D` trong số hiệu. Hàm dùng `D` cho điều, `K` cho khoản và `d` cho điểm.
Chữ “đ” được mã thành `dd` nên sau tiền tố điểm ta thấy `ddd`.
[`chunk_block`](../../src/ingestion/chunker.py) nối số phiên bản và số thứ tự đoạn.
`qdrant_point_id` là mã dùng trong Qdrant, kho tìm bằng dãy số biểu diễn nội dung.

Nếu dùng mã điều khoản làm khóa duy nhất trong kho, ghi đoạn sau có thể đè đoạn trước.
[`test_real_qdrant_local_does_not_overwrite_siblings_or_old_version`](../../tests/test_chunker.py) thử tình huống đó.
Mã riêng cũng không bảo đảm hai đoạn khác chữ. [`corpus_d10.md`](../corpus_d10.md) ghi **7.300** mã băm nội dung khác nhau trên **7.584** đoạn.
Câu trùng chữ ở vị trí pháp lý khác nhau cần giữ nguyên xuất xứ.

## Gắn phiên bản với thời gian

Cùng địa chỉ có thể đổi nội dung vào một ngày xác định.
Quy ước khoảng nửa mở lấy ngày đầu và bỏ ngày cuối.
`valid_to` trống nghĩa là chưa ghi nhận cận cuối.

**Ví dụ minh họa.** Bản A có khoảng [01/01/2024, 01/07/2025), bản B có khoảng [01/07/2025, chưa có cận cuối).
Ngày 30/06/2025 chỉ A đạt. Ngày 01/07/2025 chỉ B đạt.
Lấy cả cận cuối sẽ làm hai bản cùng hợp lệ vào ngày đổi.

[`Version.contains`](../../src/ingestion/chunker.py) dùng đúng phép so sánh sau.

```python
    def contains(self, when: date):
        return self.valid_from <= when and (self.valid_to is None or when < self.valid_to)
```

[`version_for`](../../src/ingestion/chunker.py) mặc định lấy mốc của văn bản. Mốc riêng phải gắn đúng mã băm phần chữ và nằm trong khoảng của nguồn.
[`init_registry`](../../src/ingestion/chunker.py) và [`register`](../../src/ingestion/chunker.py) dùng SQLite, cơ sở dữ liệu lưu trong tệp.
SQL là ngôn ngữ dùng để khai báo bảng và truy vấn các dòng.
Bảng `versions` lưu mã phiên bản, mã điều khoản, khoảng ngày và dấu nhận diện. Bảng `points` giữ quan hệ giữa mã kho và đoạn.
Với cùng mã điều khoản, `register` từ chối hai khoảng giao nhau. Mỗi khoảng phải bắt đầu trước khi khoảng kia kết thúc thì mới có giao. Cận cuối để trống được hiểu là không giới hạn.
[`test_no_overwrite_even_out_of_order`](../../tests/test_chunker.py) nạp bản mới trước bản cũ, rồi nạp lại cả hai. Kiểm thử còn kiểm tra việc từ chối đổi chữ tại cùng mã phiên bản và thêm khoảng chồng lấn.

Theo [`corpus_d10.md`](../corpus_d10.md), mọi đoạn của kho v1 đều mang `temporal_scope=document`, tức dùng mốc của văn bản.
Muốn biết khoản bị sửa sớm hơn phải đọc thêm lớp hiệu chỉnh.

## Cắt đoạn và giữ hai cách biểu diễn chữ

Đoạn quá dài tốn chỗ đọc. Cắt giữa các ý lại dễ làm mất điều kiện.
**Chunking** là chia chữ thành đoạn. Dự án lấy ranh giới pháp lý trước, sau đó mới xét độ dài.

**Ví dụ minh họa.** Với chuỗi `abc def ghi` và giới hạn 8 ký tự, chỗ trống cuối trong cửa sổ nằm sau `def`.
Đoạn đầu gồm `abc def` và khoảng trắng ngay sau đó, tổng cộng 8 ký tự. Đoạn sau là `ghi`, dài 3 ký tự.
Ghép lại được đủ 11 ký tự, kể cả khoảng trắng.

Nếu còn chữ sau cửa sổ, [`spans`](../../src/ingestion/chunker.py) tìm dấu xuống dòng cuối. Nếu không thấy hoặc dấu này nằm trước vị trí `start + limit // 2`, hàm tìm dấu cách cuối. Nếu không có chỗ tách hợp lệ, hàm cắt đúng giới hạn.
Trong [`chunker.py`](../../src/ingestion/chunker.py), `chunk_block` mặc định dùng giới hạn 1.200 ký tự.
[`chunk_block`](../../src/ingestion/chunker.py) lưu trang, vị trí, mã băm đoạn và mã băm cả đơn vị nguồn.
Theo [`corpus_d10.md`](../corpus_d10.md), khi xuất kho nhóm đã ghép lại các đoạn của **34 đơn vị dài** để kiểm tra.

| Trường | Dùng ở đâu | Nếu dùng nhầm |
|---|---|---|
| `verbatim_text` | Giữ đúng chữ để cắt lại và trích | Đoạn ngắn có thể thiếu tên văn bản khi tìm |
| `embedding_text` | Thêm số hiệu, tên, đường đi và hiệu lực để tìm theo từ và theo nghĩa | Người đọc có thể tưởng tiêu đề do máy ghép là lời luật |

**Embedding** là dãy số đại diện cho nội dung.
[`prepare`](../../src/ingestion/corpus.py) kiểm tra phần thân có khớp nguyên văn không. Sau đó hàm chuẩn hóa cả `embedding_text` theo dạng Unicode NFC để thống nhất cách mã hóa dấu.
Theo [`corpus_d10.md`](../corpus_d10.md), **263 đoạn** có dấu tách rời.
Sau chuẩn hóa, đừng lấy vị trí trên bản tìm kiếm để cắt bản gốc.
Một ký tự hiển thị có thể được tạo từ nhiều thành phần Unicode.

## Theo dẫn chiếu và sửa đổi

Một khoản có thể chỉ ghi “theo quy định tại…” nên đọc riêng sẽ thiếu căn cứ.
**Reference graph** là đồ thị dẫn chiếu. Nút biểu diễn phiên bản. Cạnh biểu diễn quan hệ từ nguồn đến địa chỉ cần đọc.
Đến lúc có ngày áp dụng, chương trình mới chọn phiên bản đích phù hợp.

**Ví dụ minh họa.** Khoản A dẫn tới khoản B. B có 2 phiên bản liên tiếp.
Đồ thị giữ địa chỉ B. Cùng một cạnh có thể đưa người đọc đến bản cũ vào tháng 5 và bản mới vào tháng 8 nếu đổi vào tháng 7.

[`extract`](../../src/ingestion/reference_graph.py) và [`assemble`](../../src/ingestion/reference_graph.py) nhận diện cụm dẫn và tạo đồ thị.
[`ReferenceGraph.resolve`](../../src/ingestion/reference_graph.py) kiểm tra hiệu lực của nguồn. Với cạnh nội bộ đã xác định địa chỉ, hàm chỉ trả mã đích khi tìm thấy đúng một phiên bản có hiệu lực vào ngày cần xét.
Theo [`backlog_review_d8.md`](../backlog_review_d8.md), nhóm tìm được đích cho **186 trong 190 lượt cần rà**. **4** lượt còn lại là tiêu đề trích lại nên không tạo cạnh.
Định vị được chữ, tức `located`, chưa chứng minh chữ ấy áp dụng cho hồ sơ.

Hai bảng `REPLACEMENTS` và `STOPS` trong [`amendments.py`](../../src/ingestion/amendments.py) ghi một ví dụ sửa đổi.

- `38-2013-QH13_D57_K3_de_v1` là điểm e cũ. Mã đặt cận dừng **01/07/2025**.
- `41-2024-QH15_D139_K2_v1` là khoản chứa chữ thay thế. Nó vẫn mang địa chỉ của văn bản sửa đổi.
- [`corrected_interval`](../../src/ingestion/amendments.py) thu hẹp khoảng. `STARTS` còn có thể đẩy ngày bắt đầu của một khoản về sau.
- [`DatedGraph.effective`](../../src/ingestion/dated_references.py) xét lại các mốc. [`DatedGraph.resolve`](../../src/ingestion/dated_references.py) gắn `review_only` cho liên kết chỉ để đọc và để trống mã phiên bản đích.

[`held`](../../src/ingestion/amendments.py) chỉ nhận mã phiên bản và kiểm tra xem bản v1 có thuộc diện bị ảnh hưởng theo danh sách sửa đổi từ ảnh hay không. `corrected_interval` mới giới hạn cận cuối của các bản này ở **01/03/2027** hoặc sớm hơn.
Cách này tránh tiếp tục đưa chữ cũ khi chưa xác minh được chữ mới.
Các bảng sửa đổi được khai báo cụ thể. Chúng không tự phát hiện mọi thay đổi pháp luật.

## Phát hiện thay đổi trước khi cập nhật

Chèn một câu vào đầu tệp có thể làm mọi vị trí phía sau dịch đi.
So theo địa chỉ pháp lý và nội dung giúp tách thay đổi chữ khỏi thay đổi vị trí.

**Ví dụ minh họa.** Khoản đầu dài thêm 10 ký tự. Vị trí mở đầu khoản sau tăng từ 80 lên 90 nhưng chữ giữ nguyên.
So riêng vị trí sẽ báo nhầm cả khoản sau.

[`load_snapshot`](../../src/ingestion/updater.py) và [`compare`](../../src/ingestion/updater.py) đọc hai bản đã phân tích và tạo danh sách cần rà.
[`test_one_modified_clause_does_not_invalidate_following_offsets`](../../tests/test_updater.py) dùng dữ liệu giả với một khoản dài thêm. Chỉ khoản đổi chữ được đánh dấu.
Theo [`update_d9.md`](../update_d9.md), hai lần phân tích cùng nguồn có **8 khối** đổi ranh giới nhưng toàn văn không đổi.
[`simulate_clause`](../../src/ingestion/updater.py) tạo sửa đổi giả. Kết quả đánh dấu đúng **1 khoản** trong [`update_d9.md`](../update_d9.md) là kết quả mô phỏng.
Hàng đợi này chưa quyết định chữ nào được dùng hay ngày đổi luật.

## Chuyển đồng thời năm kho

Nếu đổi chữ trước khi đổi chỉ mục, máy có thể tìm đúng mã nhưng đọc nhầm nội dung.
**Atomic release** là chuyển cả bộ dữ liệu sang bản mới trong một thao tác. Tệp `current.json` đóng vai trò con trỏ, ghi tên thư mục đang dùng.
Khi đọc qua con trỏ, chương trình thấy trọn bộ cũ hoặc trọn bộ mới.

**Ví dụ minh họa.** Bản A có 100 đoạn, bản B có 101.
Nếu kho chữ đã sang B nhưng chỉ mục còn 100 mã của A, đoạn mới chưa thể tìm được theo từ.
[`consistent`](../../src/ingestion/releases.py) đối chiếu từng kho như sau.

| Thành phần trong danh sách `STORES` của [`releases.py`](../../src/ingestion/releases.py) | Điều được kiểm |
|---|---|
| `corpus.jsonl`, mỗi dòng là một bản ghi | Mã đoạn duy nhất và mã băm nguyên văn |
| `bm25.sqlite`, chỉ mục BM25 để tìm theo từ | Cặp đoạn và phiên bản trong bảng `docs`, mã băm corpus trong `meta` |
| `dense`, chỉ mục tìm theo nghĩa | Mã đoạn và mã băm nội dung trên điểm Qdrant |
| `graph.json`, đồ thị | Tập nút trùng tập phiên bản |
| `rules.json`, quy tắc tính | Mọi mã căn cứ đều có trong tập phiên bản |

[`Releases.stage`](../../src/ingestion/releases.py) yêu cầu đủ năm kho và tên người duyệt. Hàm sao chép dữ liệu vào thư mục tạm, ghi mã băm rồi đổi tên thư mục.
`promote` khóa thao tác đổi, xác minh tệp, so các kho và chạy **regression test**, tức kiểm thử xem bản mới có làm hỏng hành vi cũ không.
Hàm kiểm do bên gọi cung cấp phải trả đúng `True`. Sau đó mã kiểm lại tệp.
[`_write`](../../src/ingestion/releases.py) ghi ra tệp tạm, đẩy dữ liệu xuống đĩa rồi gọi `os.replace` để thay `current.json`.
`Reader.get` nạp lại khi tên bản thay đổi. `rollback` kiểm tra tên và mã băm của bản trước rồi đổi con trỏ về bản đó, không chạy lại kiểm thử hồi quy.

[`test_an_interrupted_switch_leaves_the_old_release`](../../tests/test_releases.py) mô phỏng gián đoạn lúc đổi.
[`test_no_store_can_move_alone`](../../tests/test_releases.py) kiểm trường hợp các kho lệch nhau.
Kiểm tra mã băm không chứng nhận nội dung pháp lý hay chất lượng dãy số.
Trong dịch vụ, [`pipeline`](../../api/engine.py) mở kho trực tiếp theo cấu hình. Hàm này chưa gọi `Reader.get`.
Không thể kết luận dịch vụ đang chạy tự đổi dữ liệu khi thay `current.json`.

## Tự kiểm tra

<details><summary>Tại sao tệp thay mã băm chưa chắc là sửa luật?</summary>

Đổi cách trình bày cũng đổi dữ liệu tệp. Cần so lại chữ và địa chỉ điều khoản bằng [`compare`](../../src/ingestion/updater.py).
</details>

<details><summary>Biết mã phiên bản có đủ để chỉ ra đúng trang trích không?</summary>

Một phiên bản có thể chia nhiều đoạn. Cần chọn đoạn rồi xem trang, vị trí và nguyên văn của nó.
</details>

<details><summary>Vì sao không trích thẳng từ `embedding_text`?</summary>

Bản này có tiêu đề do chương trình thêm và có thể đã chuẩn hóa dấu. `verbatim_text` giữ đúng chữ ở vị trí đã ghi trong văn bản sau bước chuẩn bị trang.
</details>

<details><summary>Khi nào có thể chặn một khoản dù văn bản vẫn còn hiệu lực?</summary>

Khi khoản có mốc dừng riêng, bắt đầu muộn hoặc nằm trong phần bị giữ lại để chờ kiểm tra sửa đổi.
</details>

<details><summary>Kiểm thử hồi quy thất bại thì người đọc qua con trỏ thấy gì?</summary>

[`Releases.promote`](../../src/ingestion/releases.py) dừng trước khi thay con trỏ. Người đọc vẫn thấy bộ cũ.
</details>

Trước Tổng quan [`01-tong-quan.md`](01-tong-quan.md) | Tiếp Thời gian và định tuyến [`03-thoi-gian-va-dinh-tuyen.md`](03-thoi-gian-va-dinh-tuyen.md)
