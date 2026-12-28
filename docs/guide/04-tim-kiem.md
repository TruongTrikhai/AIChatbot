# Tìm đúng và đủ các đoạn luật

Bạn sẽ tự tính điểm tìm theo từ, độ giống theo nghĩa và điểm gộp thứ hạng trên một kho nhỏ.
Bạn sẽ biết khi nào máy bỏ qua xếp hạng để tra thẳng điều luật và khi nào cần lấy thêm khoản cha.
Bạn cũng sẽ phân biệt số đoạn được chấm điểm với số đoạn thực sự đến được mô hình trả lời.

## Câu hỏi cần địa chỉ hay cần tìm nội dung?

Người hỏi có khi đã biết chính xác nơi cần đọc. Có khi họ chỉ kể một tình huống.
Nếu dùng cùng một cách tìm, đoạn có nhiều từ trùng có thể đứng cao hơn chính điều người dùng nêu tên.

[`test_exact_all_pieces`](../../tests/test_vector_store.py) dùng câu “điểm b khoản 1 Điều 35 BLLĐ 2019”.
BLLĐ là Bộ luật Lao động. Trong kho giả của kiểm thử, tra đúng địa chỉ trả cả `c` và `c2`.
Câu “nghỉ ngang cần báo trước bao lâu?” lại cần tìm nội dung, sau khi làm rõ những dữ kiện cần thiết.

[`QueryRouter.route`](../../src/rag/query_router.py) phân biệt yêu cầu xem nguyên văn với câu hỏi cần giải thích dù có nhắc số điều.
[`Decision.retrieve`](../../src/rag/query_router.py) chọn `lookup` để tra hoặc `search` để tìm.
Cả hai đều nhận ngày áp dụng. Biết địa chỉ vẫn chưa đủ để bỏ kiểm tra hiệu lực.

### Tra đích danh

**Exact lookup** là tra theo số hiệu và đường đi điều, khoản, điểm.
Máy chọn cả phần nằm dưới địa chỉ yêu cầu rồi trả theo vị trí trong nguồn.
Không có điểm tương đồng nào quyết định đoạn nào trong phần này bị bỏ.

Trong [`test_subtrees_and_component_boundaries`](../../tests/test_vector_store.py), hỏi khoản 1 Điều 35 trả `b, c, c2, d, đ` trong kho giả.
Hỏi riêng điểm d chỉ trả `d`. Điểm đ có mã khác.
[`lookup`](../../src/rag/exact.py) dùng `_document_keys` và `_path` để đọc địa chỉ, rồi so đúng mã hoặc tiền tố có ranh giới.
Hàm yêu cầu làm rõ nếu thiếu tên văn bản, trả trạng thái cần rà với một số sửa đổi và giữ số hiệu thật của nguồn sửa đổi khi thay đoạn.

[Kiểm tra ngược Ngày 13](../retrieval_d13.md) tìm lại đủ các mảnh của **7.468/7.468 phiên bản** điều, khoản, điểm.
Câu tra được dựng từ chính cấu trúc có sẵn. Kết quả không đo khả năng hiểu mọi cách gõ tự nhiên.
Còn một giới hạn ở tầng trên. [`Baseline._execute`](../../src/rag/baseline.py) dừng với `multi_passage_lookup` nếu tra được nhiều đoạn.
Hàm tra có thể tìm đủ cả điều trong khi người dùng chưa nhận được toàn điều ấy.

## Chuẩn bị câu để tìm theo nội dung

Người lao động có thể gõ “tăng ca”, còn văn bản dùng “làm thêm giờ”.
**Query** là câu đưa vào máy tìm. **Query rewrite** là tạo thêm cách diễn đạt để tìm được từ trong tài liệu.

**Ví dụ minh họa.** Câu “Tăng ca 2 giờ ngày nghỉ” được giữ nguyên.
Bản tìm bổ sung nối thêm “làm thêm giờ”. Cả hai vẫn mang số 2 và điều kiện ngày nghỉ.
Nếu thay toàn bộ bằng cụm chuẩn, điều kiện có thể biến mất.

[`rewrite`](../../src/rag/query_rewriter.py) dò bảng `GLOSSARY`, bỏ cụm lặp và chỉ nối thuật ngữ chưa có.
[`VectorStore.search`](../../src/rag/vector_store.py) bỏ lượt tìm thứ hai nếu bản bổ sung giống bản gốc sau khi bỏ khoảng trắng ở hai đầu.
[Thí nghiệm Ngày 23](../ablation_d23.md) có **23 câu** sinh thêm truy vấn.
Báo cáo này không tách riêng mức tăng do viết lại.
Gợi ý “đuổi việc” có thể giúp tìm cả chấm dứt hợp đồng lẫn sa thải. Nó chưa xác định người hỏi bị kỷ luật.

## BM25 bắt đầu từ một bảng đếm

Một từ rất thường gặp như “người” ít giúp phân biệt các đoạn.
Một từ hiếm trong kho có thể hữu ích hơn. Ngoài ra, đoạn dài có nhiều cơ hội chứa từ cần tìm.
**BM25** là cách chấm mức liên quan theo từ, có xét độ hiếm, độ dài đoạn và lợi ích giảm dần khi một từ lặp lại.

### Từ câu chữ đến chỉ mục

**Token** là một đơn vị sau khi tách chữ. **Tokenizer** là bộ thực hiện phép tách ấy.
**Inverted index**, hay chỉ mục đảo, cho biết mỗi từ xuất hiện ở các đoạn nào.
Nhờ đó, chương trình không cần đọc lại toàn bộ kho cho mỗi từ.

**Ví dụ minh họa.** Kho có 4 đoạn, mỗi đoạn 4 token sau khi tách. Ta đếm từ “phép”.

| Đoạn | Các token | Số lần có “phép” |
|---|---|---|
| A | nghỉ phép năm nay | 1 |
| B | phép năm nghỉ phép | 2 |
| C | thời giờ làm việc | 0 |
| D | mức lương theo giờ | 0 |

Chỉ mục của “phép” có 2 dòng, một dòng cho A với số đếm 1 và một dòng cho B với số đếm 2.
Tần suất theo đoạn là 2, dù tổng số lần xuất hiện là 3.

[`normalize` và `tokenize`](../../src/rag/bm25.py) chuẩn hóa Unicode, đưa về cùng dạng chữ hoa thường, gom số hiệu và mở rộng viết tắt.
Ví dụ `hđlđ` thành “hợp đồng lao động”.
Cấu hình [`whitespace`](../../configs/settings.py) tách theo khoảng trắng sau chuẩn hóa, giữ dấu.
“Lao động” vì vậy có thể bị tách thành các tiếng riêng.

[`build`](../../src/rag/bm25.py) dùng `embedding_text`, tức đoạn có thêm tiêu đề và đường đi pháp lý.
SQLite là cơ sở dữ liệu lưu trong tệp. SQL là ngôn ngữ để tạo bảng và truy vấn nó.

| Bảng trong [`build`](../../src/rag/bm25.py) | Mỗi dòng hoặc giá trị lưu gì? |
|---|---|
| `docs` | Mã đoạn, phiên bản, cận hiệu lực và độ dài sau tách |
| `postings` | Một từ, mã nội bộ của đoạn và số lần thấy trong đoạn |
| `frequencies` | Số đoạn chứa mỗi từ |
| `meta` | Cấu hình, số đoạn và độ dài trung bình |

Đây là câu SQL trong [`search`](../../src/rag/bm25.py).

```sql
                SELECT d.chunk,d.version,d.length,p.tf FROM postings p JOIN docs d ON p.doc=d.id
                WHERE p.term=? AND d.start<=? AND d.stop>?
```

`JOIN` ghép dòng đếm với thông tin đoạn qua mã nội bộ.
Các dấu hỏi nhận từ, ngày đầu và ngày cuối cần phủ.
Mã còn loại phiên bản bị sửa, bị giữ lại hoặc nằm ngoài tập chủ đề cho phép.
Thống kê độ hiếm và độ dài trung bình vẫn lấy trên toàn chỉ mục. Lọc ngày không tính lại các thống kê đó.

### Tính điểm bằng tay

Gọi `N` là số đoạn, `df` là số đoạn chứa từ, `tf` là số lần từ xuất hiện trong đoạn đang chấm.
`dl` là độ dài đoạn, `avgdl` là độ dài trung bình.
**IDF** (inverse document frequency) là trọng số lớn hơn cho từ xuất hiện ở ít đoạn.
[`search`](../../src/rag/bm25.py) dùng logarit tự nhiên và các hằng [`k1 = 1.2`, `b = 0.75`](../../src/rag/bm25.py).

```text
IDF = ln(1 + (N - df + 0.5) / (df + 0.5))
K = k1 × (1 - b + b × dl / avgdl)
điểm của từ = IDF × tf × (k1 + 1) / (tf + K)
```

**Ví dụ minh họa.** Tiếp tục kho 4 đoạn ở trên với truy vấn chỉ gồm “phép”.

- `N = 4`, `df = 2` nên `IDF = ln(1 + 2.5 / 2.5) = ln(2)`.
- Mọi đoạn có `dl / avgdl = 4 / 4 = 1` nên `K = 1.2`.
- A được `ln(2) × 2.2 / 2.2 = ln(2)`.
- B được `ln(2) × 4.4 / 3.2 = 1.375 × ln(2)`.
- C và D không xuất hiện trong danh sách của từ này. B đứng trên A nhưng điểm chưa gấp đôi.

Vẫn trong ví dụ, nếu một đoạn dài gấp đôi trung bình thì `K = 1.2 × (0.25 + 0.75 × 2) = 2.1`.
Với cùng `tf`, mẫu số lớn hơn làm điểm của đoạn dài giảm.
`k1` điều chỉnh mức bão hòa khi lặp từ. `b` điều chỉnh mức phạt theo độ dài.

[`bm25.search`](../../src/rag/bm25.py) cộng đóng góp của các từ khác nhau trong câu hỏi.
Hàm dùng tập hợp nên gõ lặp cùng một từ trong câu hỏi không nhân số phiếu.
BM25 tốt khi có từ đặc trưng hoặc số hiệu. Nếu hai cách diễn đạt không có từ chung, cần thêm đường tìm khác.

## Tìm theo nghĩa với BGE-M3 và Qdrant

Câu “bị cho nghỉ” có thể liên quan đến “chấm dứt hợp đồng”.
**Embedding** là dãy số, còn gọi là vector, biểu diễn nội dung.
**Dense retrieval** tìm bằng các vector có nhiều thành phần mang thông tin.
Mô hình mã hóa câu và đoạn riêng để có thể tính trước vector của cả kho.

**Cosine similarity** đo độ giống về hướng của hai vector.
Chuẩn hóa L2 nghĩa là chia vector cho độ dài Euclid của nó.
Khi cả hai có độ dài đơn vị, cosine bằng tổng các tích thành phần tương ứng.

**Ví dụ minh họa.** Câu hỏi có vector `(1, 0)`.
Đoạn A có `(3, 4)`, độ dài `5`, nên sau chuẩn hóa là `(3/5, 4/5)`.
Đoạn B có `(0, 1)`. Điểm A bằng `1 × 3/5 + 0 × 4/5 = 3/5`. Điểm B bằng `0`.
A đứng trước B. Những tọa độ này chỉ dùng để học phép tính.

[`BGEEncoder.__call__`](../../src/rag/encode_queries.py) dùng BGE-M3, mô hình biến văn bản thành vector.
Mã lấy biểu diễn tại vị trí đầu gọi là **CLS**, rồi chuẩn hóa L2.
[`validate_vectors`](../../src/rag/dense.py) kiểm thứ tự mã, dữ liệu số thực `float32`, tính hữu hạn, độ dài đơn vị và **1.024 chiều**.
Nếu xáo thứ tự mã và vector, máy có thể tính đúng độ gần nhưng trả chữ của đoạn khác.

**Qdrant** là kho lưu và tìm vector. Mỗi **point** là một bản ghi gồm mã, vector và **payload**, tức dữ liệu đi kèm để lọc hoặc nhận diện.
[`build` và `payload`](../../src/rag/dense.py) lưu điểm theo tập hợp gọi là **collection**, dùng khoảng cách dựa trên cosine.
[`search`](../../src/rag/dense.py) truyền điều kiện thời gian, phiên bản loại trừ và chủ đề khi có vào `query_points`.
[`VectorStore._dense`](../../src/rag/vector_store.py) kiểm vector câu hỏi trước khi tìm.

[Báo cáo đối chiếu](../ablation_d23.md) ghi thứ tự **40 kết quả đầu** khớp cách tính cosine trực tiếp trên **116/116 chuỗi**.
Điều đó xác nhận phép tìm trên các chuỗi thử. Hai chế độ bảo hiểm khác nhau vẫn có thể rất gần nhau về nghĩa.
Cosine không đo xác suất người hỏi đủ điều kiện.

## Gộp theo thứ hạng bằng RRF

Một điểm BM25 và một điểm cosine có thang đo khác nhau.
**Hybrid retrieval** là kết hợp tìm theo từ và theo nghĩa.
**RRF** (reciprocal rank fusion) gộp theo thứ tự đứng trong mỗi danh sách, tránh phải đổi hai loại điểm về cùng đơn vị.

Với mỗi danh sách chứa đoạn, cộng `1 / (k + vị trí)`.
Vị trí bắt đầu từ [1 sau khi bỏ trùng](../../src/rag/vector_store.py). Đoạn vắng mặt không có phiếu.
`k` càng lớn thì chênh lệch giữa các vị trí gần nhau càng nhỏ.

**Ví dụ minh họa.** Dùng [`k = 20` của dự án](../../configs/settings.py) với hai danh sách ngắn tự đặt.

| Đoạn | Theo chữ | Theo nghĩa | Tổng RRF trong ví dụ |
|---|---|---|---|
| A | 1 | Vắng | `1/21` |
| B | 2 | 2 | `1/22 + 1/22 = 1/11` |
| C | Vắng | 1 | `1/21` |

B đứng đầu dù không thắng riêng danh sách nào.
A và C bằng điểm. [`rank`](../../src/rag/vector_store.py) dùng mã đoạn tăng dần để phá hòa.
[`test_rrf_first_vote_scale_and_stable_ties`](../../tests/test_vector_store.py) kiểm phiếu, thang điểm và thứ tự ổn định.
Kiểm thử này gọi `rank` mà không truyền `k`, nên dùng giá trị mặc định 60 của hàm. Khi phục vụ, dự án truyền `k = 20` từ cấu hình.

Nếu bản viết lại khác câu gốc, mỗi bản có thể sinh cả danh sách theo từ lẫn theo nghĩa. Mỗi danh sách cho một đoạn tối đa một phiếu.
Ở chế độ chỉ tìm theo từ hoặc chỉ theo nghĩa, [`rank`](../../src/rag/vector_store.py) lấy điểm lớn nhất giữa các bản truy vấn.
RRF bỏ qua khoảng cách điểm ban đầu. Một đoạn rất nổi bật ở đúng một nhánh vẫn có thể thua đoạn trung bình xuất hiện nhiều lần.

## Đọc lại từng cặp để xếp hạng

Sau khi gộp, nhiều đoạn đúng chủ đề nhưng chưa sát câu hỏi.
**Reranker** là mô hình xếp lại danh sách ngắn.
**Cross-encoder** đọc câu hỏi và đoạn trong cùng một đầu vào để các từ hai phía tác động trực tiếp lên nhau.

**Ví dụ minh họa.** Danh sách gộp có B, A, C.
Mô hình chấm từng cặp với câu hỏi được B là 2, A là 5, C là −1.
Thứ tự mới là A, B, C. Nếu D bị loại trước đó, chấm lại không thể đưa D vào.

[`rerank`](../../src/rag/reranker.py) ghép câu gốc với `embedding_text` của từng ứng viên.
[`BGEReranker.__call__`](../../src/rag/reranker.py) dùng [BAAI/bge-reranker-v2-m3](../../configs/best_retriever_d30.json).
Nó trả **logit**, điểm số thô để sắp thứ tự. Điểm này chưa chuyển thành xác suất.
Mã gom các cặp có độ dài gần nhau, chấm theo lô rồi trả điểm về thứ tự ban đầu.
Cặp quá giới hạn mặc định [1.024 token](../../src/rag/reranker.py) gây lỗi để tránh âm thầm mất phần cuối.

Hàm lưu điểm và hạng cũ trong `Hit`, bản ghi kết quả tìm, rồi sắp giảm dần theo điểm mới.
Bằng điểm thì giữ thứ tự gộp. [`test_e4_uses_full_fusion_list_and_original_query`](../../tests/test_reranker.py) kiểm cả câu đầu vào và danh sách được chấm.
Đọc chung từng cặp tốn công hơn dùng lại vector đã tính. Vì vậy chỉ chấm một nhóm ứng viên.

## Mở rộng sang khoản cha và dẫn chiếu

Điểm tìm được có thể chỉ ghi mức hưởng. Khoản cha mới nói ai được hưởng.
**Expansion** là lấy thêm đoạn bằng quan hệ pháp lý đã ghi trong đồ thị.
**Seed** là đoạn xuất phát. **Hop** là một lần đi theo quan hệ đến nút khác.

**Ví dụ minh họa.** Điểm A thuộc khoản B và dẫn đến điều C. C lại dẫn đến D.
Với 1 bước, máy có thể lấy B và C. Muốn đi từ A qua C đến D cần 2 bước.
Nếu chỉ lấy thêm đoạn cùng từ với A, câu dẫn ở B có thể không xuất hiện.

[`Expander._neighbors`](../../src/rag/expansion.py) chỉ nhận cha có đúng một phiên bản hiệu lực.
Nó đọc các dẫn chiếu theo ngày và giữ riêng liên kết cần người kiểm tra.
[`Expander.expand`](../../src/rag/expansion.py) duyệt theo chiều rộng, nghĩa là xét hết các đích gần trước khi đi xa hơn.
Ở cùng độ sâu, bảng `PRIORITY` ưu tiên ngoại lệ và điều kiện trước chuyển tiếp, định nghĩa, hướng dẫn, dẫn chiếu thông thường rồi cha.
Hàm ghi nhớ bộ đích, ngày và quy tắc để tránh đi vòng.

### Chỗ đọc có giới hạn

**Token budget** là lượng chữ tối đa tính theo bộ tách của mô hình đọc.
[`qwen_counter`](../../src/rag/expansion.py) đếm bằng bộ tách Qwen. Độ dài ký tự hay số tiếng của BM25 không thay thế được số này.

**Ví dụ minh họa.** Phần mở rộng còn 300 token. Một đích dài 340 token, đích tiếp dài 180 token kể cả tiêu đề và phân cách.
Máy để riêng đích 340, nhận đích 180 nếu toàn chuỗi vẫn vừa.
Không thể coi đích đầu đã được đọc chỉ vì đồ thị đã tìm thấy nó.

[`expand`](../../src/rag/expansion.py) tính lại chi phí cả chuỗi dự kiến, không cắt ngang phiên bản đích.
`deferred` giữ đích quá dài. `skipped` ghi lý do bỏ. `reading_links` là liên kết chỉ để xem.
`followups` có thể chia trang xem riêng ở ranh giới đoạn. Các trang đó không tự nhập vào phần mô hình đã đọc.
[`test_paged_overflow_recovers_exact_chunks_without_changing_budget`](../../tests/test_reranker.py) kiểm giới hạn này.

## Đọc cấu hình theo nơi sử dụng

Cùng tên tham số nhưng giá trị mặc định của hàm phụ có thể khác giá trị được truyền khi chạy.
[`VectorStore.search`](../../src/rag/vector_store.py) mặc định tìm kết hợp. [`Baseline.run`](../../src/rag/baseline.py) mặc định yêu cầu thêm xếp hạng lại.

| Bước | Cấu hình được chọn |
|---|---|
| Tách chữ và lấy ứng viên | [`whitespace`, 40 đoạn mỗi danh sách BM25 và 40 mỗi danh sách theo nghĩa](../../configs/settings.py) |
| Gộp | [RRF với `k = 20`, giữ 25 ứng viên](../../configs/settings.py) |
| Xếp hạng lại | [Mặc định trả 5 đoạn](../../configs/settings.py) |
| Cấu hình thí nghiệm chốt | [Tối đa 5 đoạn đầu, 1.200 token gốc, 1.200 token mở rộng, 1 bước, bật cha và dẫn chiếu](../../configs/best_retriever_d30.json) |
| Nhánh viết hiện tại | [Xin 25 kết quả, ưu tiên tối đa 5 đoạn trong 1.200 token, mở rộng thêm 1.200 token](../../src/rag/answer_writer.py) |
| Nhánh trích hiện tại | [Mở rộng tối đa 1 bước với 1.200 token, sau đó ép cả yêu cầu chọn đoạn vào 3.500 token](../../src/rag/baseline.py) |

[`_ranked`](../../src/rag/answer_writer.py) còn nối các ứng viên còn lại sau phần ưu tiên và bỏ trùng.
[`Library.select`](../../src/rag/answer_context.py) chọn chữ để viết theo [ngân sách riêng 3.600 token](../../src/rag/answer_writer.py).
Đừng xem tổng ngân sách của thí nghiệm là trần chung của mọi nhánh.
[`D13_RETRIEVAL`](../../configs/settings.py) lưu cấu hình cũ để tái tạo thí nghiệm trước. Dịch vụ dùng `settings.retrieval`.

## Đọc tác động đo được

**Dev** là tập dùng lúc phát triển. **Ablation** là thí nghiệm thay một thành phần để so kết quả.
**Top k** là k vị trí đầu. **Recall@k** là tỷ lệ căn cứ lấy được trong nhóm đầu, chọn bộ hợp lệ có độ phủ cao nhất.
**Đủ bộ** đòi trọn ít nhất một bộ được chấp nhận. Hai phần của hai bộ thay thế không ghép tùy ý.

**Ví dụ minh họa.** Đáp án chấp nhận {A, B} hoặc {C, D}. Tìm được A và C cho độ phủ tốt nhất 1/2.
Có trúng căn cứ nhưng chưa đủ bộ. Thêm B sẽ hoàn thành bộ đầu.

[Thí nghiệm Ngày 23](../ablation_d23.md) dùng ngày chuẩn của **93 câu cần nguồn**. Nó không chạy định tuyến, tra đích danh, viết hoặc kiểm câu trả lời.

| Phương án theo [bảng xếp hạng](../ablation_d23.md) | Recall@5 | Đủ bộ trong 10 đoạn đầu |
|---|---|---|
| [E1, BM25 theo khoảng trắng](../ablation_d23.md) | 59,23% | 49/93 |
| [E1, tách từ tiếng Việt bằng underthesea](../ablation_d23.md) | 59,59% | 43/93 |
| [E1, n-gram, tức cụm từ và ký tự liền nhau](../ablation_d23.md) | 62,54% | 48/93 |
| [E2, tìm theo nghĩa](../ablation_d23.md) | 69,09% | 52/93 |
| [E3, gộp RRF](../ablation_d23.md) | 66,85% | 56/93 |
| [E4, xếp lại](../ablation_d23.md) | 71,33% | 56/93 |

[Báo cáo](../ablation_d23.md) chọn theo đủ bộ trước. E4 giúp **3 câu** nhưng mất bộ ở **3 câu** khác.
Có [31 câu thiếu ngay trong 25 ứng viên](../ablation_d23.md). Chỉ đổi thứ tự sẽ không cứu được nhóm này.

| Can thiệp trong [thí nghiệm mở rộng](../ablation_d23.md) | Đủ bộ trong toàn phần đã lấy | Riêng câu cần nhiều căn cứ |
|---|---|---|
| [Chỉ dùng đoạn xuất phát](../ablation_d23.md) | 51/93 | 9/47 |
| [Thêm cha](../ablation_d23.md) | 62/93 | 17/47 |
| [Chỉ thêm dẫn chiếu](../ablation_d23.md) | 59/93 | 17/47 |
| [Thêm cả hai](../ablation_d23.md) | 69/93 | 24/47 |
| [Dùng cùng 2.400 token để lấy thêm kết quả xếp hạng](../ablation_d23.md) | 60/93 | 18/47 |

Với cả hai loại mở rộng, nếu chỉ xét [10 đoạn đầu thì đạt 65/93](../ablation_d23.md).
[Thử ranh giới E5a](../ablation_d23.md) tăng từ **45/93** khi cắt **400 ký tự** lên **56/93** khi theo cấu trúc trong cùng **2.400 token**.
Phép thử đó chỉ tìm theo từ trên nguyên văn. Một căn cứ được tính khi đã lấy đủ mọi ký tự của phiên bản, không kể khoảng trắng.
[Thử bộ lọc E6a](../ablation_d23.md) tăng số đoạn đúng ngày từ **815/930** lên **930/930**.
Các kết quả dùng tiêu chí khác nhau. Không cộng các mức tăng để dự đoán số câu trả lời đúng.

## Tự kiểm tra

<details><summary>Vì sao gõ lặp một từ trong câu hỏi không làm điểm BM25 tăng theo?</summary>

[`search`](../../src/rag/bm25.py) đổi từ truy vấn thành tập hợp. Tần suất trong công thức là số lần từ xuất hiện trong đoạn.
</details>

<details><summary>Hai vector đã chuẩn hóa được so bằng cách nào?</summary>

Nhân các thành phần tương ứng rồi cộng. Với độ dài đơn vị, kết quả là cosine.
</details>

<details><summary>Vì sao RRF có thể đưa đoạn đứng nhì lên đầu?</summary>

Đoạn có thể nhận phiếu ở nhiều danh sách, trong khi từng đoạn đứng đầu chỉ xuất hiện ở một danh sách.
</details>

<details><summary>Reranker có lấy lại được căn cứ nằm ngoài danh sách gộp không?</summary>

Không. Nó chỉ đổi thứ tự các cặp đã nhận. Bước mở rộng có thể tìm thêm qua quan hệ nếu có đường dẫn hợp lệ.
</details>

<details><summary>Tại sao số câu đủ bộ trong toàn ngữ cảnh có thể cao hơn khi chỉ xét nhóm đầu?</summary>

Một căn cứ bổ sung có thể đứng sau giới hạn vị trí nhưng vẫn vừa ngân sách token. Nó chỉ được tính khi tiêu chí cho phép xét toàn ngữ cảnh.
</details>

[Trước · Thời gian và định tuyến](03-thoi-gian-va-dinh-tuyen.md) | [Tiếp · Trả lời và kiểm chứng](05-tra-loi-va-kiem-chung.md)
