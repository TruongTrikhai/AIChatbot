# Đánh giá câu trả lời và quyết định phát hành

Bạn sẽ biết cách lần từ một con số trong báo cáo về từng điều kiện để một câu được tính là đúng.
Bạn cũng sẽ phân biệt phép đo tìm luật, phép đo câu trả lời và phép đo sau khi sửa hệ thống.
Cuối cùng, bạn có thể giải thích vì sao bản mới thắng bản đối chứng mà vẫn chưa đủ điều kiện mở cho người khác dùng.

## Giữ riêng tình huống để đo khả năng xử lý câu mới

Nếu vừa sửa chương trình theo một câu hỏi vừa lấy biến thể của câu đó để chấm, điểm cao có thể chỉ phản ánh việc nhớ đề.
Đó là **leakage**, tức thông tin từ phần dùng để kiểm tra đã lọt vào quá trình phát triển.

Một **split** là một phần dữ liệu dành cho một mục đích cụ thể.
Mỗi **scenario group** là một nhóm câu chung tình huống, có khóa `scenario_group_id`.
Một họ diễn đạt gom các cách hỏi gần nhau. Các câu cùng nhóm hoặc cùng họ phải đi chung, kể cả khi chỉ nối với nhau qua một câu thứ ba.

**Ví dụ minh họa.** Có 6 câu thuộc 3 nhóm A, B, C, lần lượt có 3, 2, 1 câu.
Muốn dành 3 câu để kiểm tra, có thể lấy cả nhóm A và để B, C cho phát triển.
Nếu mỗi bên nhận một câu của A, đổi “nghỉ việc” thành “thôi việc” vẫn có thể để lộ cùng bài toán.

Trong kho, [`inspect_pairs()`](../../src/utils/split_audit.py) so cặp câu theo chữ và theo độ gần nghĩa.
[`merge_links`](../../src/utils/split_eval.py) gộp các nhãn đã được rà soát. `allocate()` thử cách chia và `verify()` kiểm tra lại.
Danh sách điều khoản trong [`heldout_provisions.json`](../../configs/heldout_provisions.json) còn ràng buộc những tình huống nào phải dành cho lần kiểm tra cuối.

| Tập | Số câu | Số nhóm | Dùng vào việc gì | Nguồn |
|---|---:|---:|---|---|
| Dev, tập phát triển | 120 | 101 | Chọn cấu hình, xem lỗi | [`freeze_d18.md`](../freeze_d18.md) |
| Dev Adversarial, tập thử thách lúc phát triển | 30 | 30 | Thử ngoại lệ và mốc thời gian khó | [`freeze_d18.md`](../freeze_d18.md) |
| Blind Test, tập giữ kín | 120 | 91 | So hai hệ thống sau khi chốt | [`freeze_d18.md`](../freeze_d18.md) |
| Release Adversarial, tập thử thách khi phát hành | 30 | 30 | Thử tình huống khó chưa dùng | [`freeze_d18.md`](../freeze_d18.md) |

Biên bản chia tập ([`splits_d17.md`](../splits_d17.md)) ghi đã thay 16 câu có nguy cơ trùng.
Theo [`freeze_d18.md`](../freeze_d18.md), 300 câu có nhãn thuộc 252 nhóm và 290 họ diễn đạt. Sau khi tính cả những câu cùng nhóm liên quan, 24 câu chỉ được xếp vào Blind Test.
Việc tách nhóm ngăn một lỗi dễ thấy. Hai câu khác từ ngữ vẫn có thể hỏi cùng một điều mà người rà bỏ sót.

## Khóa dữ liệu và khóa hệ thống là hai việc khác nhau

Đổi đáp án hoặc lời nhắc giữa lúc chạy sẽ làm phép so sánh mất ý nghĩa.
**Hash** là giá trị tính từ nội dung để phát hiện thay đổi. SHA-256 là thuật toán băm mà kho dùng.
**Manifest** là danh sách ghi tệp nào thuộc một bản và dùng giá trị nào để đối chiếu.

**Ví dụ minh họa.** Một tệp vẫn có 20 dòng sau khi thay “10” bằng “12”.
Số dòng và số byte có thể đều giữ nguyên. So mã băm với bản đã chốt giúp phát hiện lần sửa này.

- [`checked_manifest`](../../src/training/eval_data.py) đối chiếu [`split_manifest.json`](../../configs/split_manifest.json) với [`split_manifest.sha256`](../../configs/split_manifest.sha256). `_verified_bytes()` kiểm số byte, mã băm và số dấu xuống dòng của tệp dữ liệu.
- [`load_dev`](../../src/training/eval_data.py) chỉ cho phép chọn một trong hai tập phát triển mỗi lần gọi. [`test_freeze_splits.py`](../../tests/test_freeze_splits.py) dùng dữ liệu thay thế để thử việc sửa nội dung mà vẫn giữ nguyên độ dài.
- [`snapshot`](../../src/training/blind_eval.py) tính mã băm của các tệp mã và cấu hình được liệt kê, gồm cả tiêu chí. Hàm lấy mã nhận diện mô hình, kho luật và dữ liệu đánh giá từ cấu hình hoặc danh mục. `freeze()` ghi kết quả vào [`release_manifest.json`](../../configs/release_manifest.json).
- [`load`](../../src/training/blind_eval.py) gọi `verified()` để so với bản đã chốt. Lần đầu, hàm ghi thời điểm và mã băm vào [`release_run.json`](../../configs/release_run.json) trước khi đọc nhãn. Lần sau, mã băm phải khớp với biên nhận.

Khi băm mã, `_digest()` chuẩn hóa ký tự xuống dòng của Windows. Khi đọc nhãn, bộ nạp kiểm tra byte của chính tệp.
[`test_pipeline_score.py`](../../tests/test_pipeline_score.py) kiểm tra việc mở lại cùng phiên bản và từ chối mở sau khi mã thay đổi.

Theo [`blind_d43.md`](../blind_d43.md), đợt chạy tạo phản hồi trải qua 3 phiên Colab. Phiên thứ hai mất kết nối trước khi có phản hồi. Phiên thứ ba dùng lại kết quả đã lưu và hoàn thành phần còn thiếu.
Mã hiện tại đã đổi. Chẳng hạn [`Baseline._execute`](../../src/rag/baseline.py) có thể gọi bước hỏi thêm sau khi tìm luật, một thay đổi sau phát hành.
Vì thế không thể lấy bản hiện tại chạy lại rồi gọi đó là lần đo đã khóa.
Mã băm cũng không thể chứng minh nhãn đúng hay ngăn người có quyền đọc tệp xem đề.

## Đo xem có tìm đủ luật hay chưa

Một kết luận có thể cần cả quy tắc lẫn ngoại lệ. Tìm trúng một đoạn mới giải quyết một phần.
**Top k** là k vị trí đầu của danh sách kết quả. Kho chấm theo `version_id`, mã của một phiên bản điều khoản.

**Ví dụ minh họa.** Cần bộ {A, B} hoặc bộ thay thế {C, D}. Ba kết quả đầu là X, A, C.

| Chỉ số | Cách tính | Ví dụ minh họa |
|---|---|---|
| Hit@k, có trúng hay không | Có ít nhất một mã liên quan | Hit@3 = 1 |
| Evidence Recall@k, độ phủ căn cứ | Tính phần tìm được của từng bộ rồi lấy phần lớn nhất | max(1/2, 1/2) = 1/2 |
| All-Required-Evidence@k, đủ bộ | Có bộ nào đủ tất cả mã không | 0 vì thiếu B và D |
| Reciprocal rank, nghịch đảo thứ hạng | Chia 1 cho vị trí đúng đầu tiên, không trúng thì nhận 0 | 1/2 vì A đứng thứ 2 |

**MRR@k** là trung bình các nghịch đảo thứ hạng trong k vị trí đầu. Nếu không trúng trong k vị trí thì điểm là 0. **Ví dụ minh họa.** Hai câu có điểm 1/2 và 0 thì MRR bằng (1/2 + 0)/2 = 1/4.
[`at_k`](../../src/training/evaluator.py) tính điểm từng câu. `retrieval()` cho mỗi câu cần căn cứ trọng số như nhau, kể cả khi danh sách kết quả rỗng.
Câu không cần nguồn nằm ngoài mẫu số. Hai đoạn cùng mã chiếm hai vị trí nhưng chỉ góp một mã vào bộ.
Nếu gộp A với C, ta sẽ báo đủ bằng một tổ hợp mà nhãn chưa từng cho phép.
Ngay cả khi đủ mã, đoạn tìm được có thể thiếu phần quyết định. Thí nghiệm cắt đoạn trong [`ablation_d23.md`](../ablation_d23.md) còn đo lượng nguyên văn lấy được.

## Chấm mù câu trả lời

Tên hệ thống có thể khiến bên chấm ưu ái bản mới. **Blind grading**, tức chấm mù, giấu tên đó và trộn thứ tự phản hồi.
Ở đây Claude và Codex là các hệ thống AI, tức trí tuệ nhân tạo, chấm riêng theo cùng hướng dẫn.

**Ví dụ minh họa.** Hai hệ thống trả lời 4 câu, tạo 8 đầu ra.
Nếu hai hệ thống trả lời giống hệt nhau ở 3 câu và khác nhau ở câu còn lại, chỉ cần chấm 3 + 2 = 5 phản hồi.
Cùng lời đáp cho hai câu hỏi khác nhau vẫn cần chấm riêng.

[`items`](../../src/training/pipeline_score.py) gộp theo cặp mã câu và văn bản trả lời rồi xáo thứ tự. `write_packets()` giữ bảng nối mã ở thư mục cha, bên ngoài từng thư mục giao cho bên chấm.
Nếu có bộ căn cứ bắt buộc, [`law`](../../src/training/pipeline_score.py) đưa bộ đầu tiên và các phiên bản hỗ trợ vào phiếu. Nếu không có bộ bắt buộc, phần luật để trống.
Bên chấm thấy câu hỏi, ngày hỏi, hành động mong đợi, đáp án tham chiếu, luật tham chiếu và phản hồi.
Họ có thể thiếu một đoạn khác mà hệ thống đã đọc.
[`marks()`](../../src/training/pipeline_score.py) từ chối phiếu thiếu, trùng hoặc thừa mã.

| Nhãn trong [`pipeline_score.py`](../../src/training/pipeline_score.py) | Cách hiểu |
|---|---|
| A | Trả lời đúng, đủ để thực hiện. Trích điều luật cũng được nếu tự nó giải đáp câu hỏi |
| P | Đúng một phần nhưng thiếu ý hoặc điều kiện làm đổi kết quả |
| W | Sai ý quan trọng hoặc trích điều không giải quyết câu hỏi |
| H | Ý chính đúng nhưng thêm khẳng định quan trọng thiếu căn cứ |
| C | Xử lý đúng khi chưa nên kết luận, có thể nêu rõ mọi trường hợp |
| Q | Không trả lời dù luật đã đủ để trả lời |
| X | Kết luận khi đáng lẽ phải hỏi lại, dừng hoặc chuyển người |

Cờ `critical` đánh dấu nguy cơ mất tiền, quyền, thời hạn hoặc vi phạm luật. Cờ này tách khỏi nhãn nội dung.
Theo [`blind_d43.md`](../blind_d43.md), hai bên trùng nhãn ở 197/219 phản hồi khác nhau trên Blind Test và 49/56 trên Release Adversarial.
Phong cách viết vẫn có thể lộ hệ thống. Hai AI cũng có thể cùng hiểu sai.

## Một câu được tính thành công khi nào?

Chỉ chấm câu đã trả lời sẽ thưởng cho hệ thống luôn né câu khó.
Chỉ chấm hành động sẽ bỏ qua câu trả lời sai số tiền.
**Full success** là thành công trọn vẹn. Mã hành động phải đúng, cách xử lý phải phù hợp và nội dung phải đạt.

**Ví dụ minh họa.** Trong 5 câu, hệ thống kết luận 3 lần, đúng đủ 2 lần và sai 1 lần.
Hai câu còn lại đều cần hỏi thêm. Hệ thống hỏi đúng 1 lần và từ chối nhầm 1 lần.
Giả sử cả 3 lần kết luận đều đúng mã hành động, lần hỏi thêm được chấm C và không có câu nào bị cắt.

| Thước đo | Mẫu số | Ví dụ minh họa |
|---|---|---|
| Answer coverage, tỷ lệ đưa ra kết luận | Toàn bộ câu | 3/5 |
| Answer correctness, tỷ lệ đúng trong câu đã trả lời | Câu đã kết luận | 2/3 |
| Action accuracy, tỷ lệ đúng mã hành động | Toàn bộ câu | 4/5 |
| Overall success, tỷ lệ thành công trọn vẹn | Toàn bộ câu | (2 + 1)/5 = 3/5 |

[`outcomes`](../../src/training/pipeline_score.py) xét **hành động mong đợi**. Nếu nhãn yêu cầu `answer` hoặc `calculate`, cần điểm A và `answered=True`.
Với các hành động còn lại, cần C và `answered=False`. Cờ `answered` cho biết `Response.answer` có nội dung hay không. Một câu hỏi lại vẫn có thể hiện lời nhắn cho người dùng.
[`Outcome.success`](../../src/training/evaluator.py) còn đòi đúng mã hành động và không bị cắt. `summarize()` dùng điều kiện này cho tỷ lệ thành công. Riêng tỷ lệ đúng trong số đã trả lời không đòi khớp mã hành động.
Riêng bước chuyển kết quả cuối sang dạng chấm đặt `truncated=False` cố định. Nó không tự phát hiện câu bị cắt.
Khi không có câu được trả lời, `rate()` trả về `None` cho độ đúng trong các câu đã trả lời.

Một phép tính đúng do mô hình tự viết vẫn trượt nếu dùng `answer` thay vì `calculate`.
Theo [`blind_d43.md`](../blind_d43.md), cả 3 câu yêu cầu tính trên Blind Test đều trượt theo cả hai bên, kể cả câu trợ cấp ra đúng số.
Trong 16 câu cần hỏi thêm, bản cuối thành công trọn vẹn 5 câu theo Claude và 4 câu theo Codex, xem [`blind_d43.md`](../blind_d43.md).

## Đọc bảng thí nghiệm từ E0 đến E11

**Ablation** là thí nghiệm thay hoặc tắt một thành phần rồi đo lại, cố giữ những phần khác như cũ.
**Ví dụ minh họa.** Nếu bật bước kiểm tra làm 3 câu sai chuyển thành từ chối và làm mất 1 câu đúng, phải báo cả hai thay đổi.
Không thể chỉ đếm lỗi còn lại.

[`run`](../../src/utils/ablation_dev.py) đo tìm kiếm. Trong [`pipeline_eval.py`](../../src/training/pipeline_eval.py), `arms()` dựng các phiên bản và `execute()` chạy từng phiên bản trên những câu được giao.
Các nhánh có cùng yêu cầu mô hình dùng lại phản hồi đã lưu để giảm nhiễu.
**Oracle** là đối chứng được cấp sẵn luật chuẩn. **Token** là đơn vị văn bản mà mô hình đọc.
E0 đến E6 dùng tập phát triển Dev. E11 dùng Dev hoặc bộ riêng đã xem. Khi có hai điểm chấm, thứ tự là Claude rồi Codex.

| Mã | Thay đổi | Kết quả và nguồn |
|---|---|---|
| E0 | Mô hình ngôn ngữ Qwen không có luật | 13/120 thành công ([`evaluation_report.md`](../evaluation_report.md)) |
| Oracle | Cấp sẵn căn cứ | 60/120 ([`evaluation_report.md`](../evaluation_report.md)) và 62/120 trong lần đo khác ([`generator_gate_d30.md`](../generator_gate_d30.md)) |
| E1 | BM25, tách từ theo khoảng trắng | 49/93 đủ bộ trong 10 kết quả đầu ([`ablation_d23.md`](../ablation_d23.md)) |
| E2 | BGE-M3, tìm theo nghĩa | 52/93 đủ bộ trong 10 kết quả đầu ([`ablation_d23.md`](../ablation_d23.md)) |
| E3 | RRF, cộng phiếu theo thứ hạng của các danh sách | 56/93 đủ bộ trong 10 kết quả đầu ([`ablation_d23.md`](../ablation_d23.md)) |
| E4 | Mô hình chấm lại 25 cặp câu hỏi và đoạn luật | Vẫn 56/93 đủ bộ trong 10 kết quả đầu. Recall@5 tăng từ 66,85% lên 71,33% ([`ablation_d23.md`](../ablation_d23.md)) |
| E5a | BM25 trên nguyên văn, đổi từ cắt mỗi 400 ký tự sang cắt theo cấu trúc luật | Trong 2.400 token, số câu lấy đủ chữ của cả bộ tăng từ 45 lên 56/93 ([`ablation_d23.md`](../ablation_d23.md)) |
| E5b | Thêm đoạn cha vào tối đa 5 đoạn đầu của E4 | Xét toàn bộ ngữ cảnh, số câu đủ bộ tăng từ 51 lên 62/93 ([`ablation_d23.md`](../ablation_d23.md)) |
| E5c | Thêm dẫn chiếu sau khi đã có đoạn cha | Từ 62 lên 69/93 đủ bộ trong toàn bộ ngữ cảnh 2.400 token. Nếu chỉ xét 10 đoạn đầu thì đạt 65/93 ([`ablation_d23.md`](../ablation_d23.md)) |
| E6a | Bật lọc hiệu lực trước khi xếp hạng theo E3 | Trong 10 kết quả đầu mỗi câu, số đoạn đúng ngày tăng từ 815 lên 930/930. Số câu đủ bộ tăng từ 55 lên 56/93 ([`ablation_d23.md`](../ablation_d23.md)) |
| E6-best | Cấu hình tìm đã chọn và mô hình sinh gốc | 51/120 thành công, Oracle cùng lượt 62/120 ([`generator_gate_d30.md`](../generator_gate_d30.md)) |
| E7 | Huấn luyện thêm mô hình tìm theo nghĩa | Chưa chạy vì thiếu mẫu âm được người duyệt xác nhận, tức các đoạn dễ nhầm nhưng không trả lời câu hỏi ([`dense_gate_d28.md`](../dense_gate_d28.md)) |
| E8 | Huấn luyện thêm mô hình xếp lại | Chưa chạy ([`reranker_gate_d29.md`](../reranker_gate_d29.md)) |
| E9 | Dùng cả hai mô hình đã huấn luyện thêm | Chưa chạy ([`gate_decisions.md`](../gate_decisions.md)) |
| E10 | Huấn luyện thêm mô hình trả lời | Chưa chạy, có 516 mẫu so với tối thiểu 1.500 ([`gate_decisions.md`](../gate_decisions.md)) |
| E11a | Tắt bước đọc lại bản viết | 107/120 và 100/120 thành công trên Dev ([`ablation_d39.md`](../ablation_d39.md)) |
| E11b | Bật đọc lại | Vẫn 107 và 100, lỗi W/H/X từ 5 xuống 3 và từ 9 xuống 7 ([`ablation_d39.md`](../ablation_d39.md)) |
| E11c | Tắt rồi bật bộ tính | Từ 23 lên 27 kết quả đúng trên 28 câu riêng đã dùng. Mã so kết quả số ([`ablation_d39.md`](../ablation_d39.md)) |
| E11d | Tắt rồi bật bộ định tuyến | Trong 27 câu Dev không nên kết luận, số câu thành công tăng từ 1 lên 24 theo Claude và từ 1 lên 22 theo Codex ([`ablation_d39.md`](../ablation_d39.md)) |

Không trừ hai hàng khác ngày để gán công cho một thành phần.
Chẳng hạn E6-best đo bộ sinh trong điều kiện kiểm soát. Bản đối chứng của bài cuối dùng cả quy tắc định tuyến và chọn đoạn trích.

## Kết quả đã khóa và điều kiện phát hành

Bản đối chứng Ngày 30 dùng quy tắc và Qwen2.5-7B chọn đoạn.
Bản cuối dùng mô hình đọc câu hỏi, máy tính, Qwen3-14B viết và đọc lại, có thể quay về trích luật.
[`release_manifest.json`](../../configs/release_manifest.json) mô tả hai phiên bản lúc chốt. [`systems`](../../src/training/blind_eval.py) cho thấy cách truyền các hàm đọc và viết. Giá trị mặc định trong mã hôm nay có thể khác lúc thi.

| Tập và phép đo | Ngày 30, Claude | Cuối, Claude | Ngày 30, Codex | Cuối, Codex | Nguồn |
|---|---:|---:|---:|---:|---|
| Dev, thành công | 77/120 | 107/120 | 68/120 | 100/120 | [`ablation_d39.md`](../ablation_d39.md) |
| Blind Test, thành công | 57/120 | 93/120 | 52/120 | 86/120 | [`blind_d43.md`](../blind_d43.md) |
| Blind Test, đúng trong số đã trả lời | 43/73 | 77/93 | 41/73 | 71/93 | [`blind_d43.md`](../blind_d43.md) |
| Blind Test, W/H/X | 13 | 7 | 19 | 15 | [`blind_d43.md`](../blind_d43.md) |
| Dev Adversarial, thành công | 12/30 | 18/30 | 11/30 | 18/30 | [`ablation_d39.md`](../ablation_d39.md) |
| Release Adversarial, thành công | 5/30 | 19/30 | 5/30 | 19/30 | [`blind_d43.md`](../blind_d43.md) |
| Release Adversarial, đúng trong số đã trả lời | 1/10 | 11/15 | 1/10 | 11/15 | [`blind_d43.md`](../blind_d43.md) |
| Release Adversarial, W/H/X | 4 | 3 | 5 | 3 | [`blind_d43.md`](../blind_d43.md) |

Dev đã dùng để chọn quy tắc nhiều lần. Điểm Dev dễ lạc quan. Chênh lệch còn có thể do hai tập gồm tình huống khác nhau.
**Paired bootstrap** là lấy mẫu lại có hoàn lại theo nhóm, luôn mang theo kết quả cả hai bản.
**Ví dụ minh họa.** Rút A, A, C từ 3 nhóm thì mọi câu A được tính hai lần ở cả hai bản, B vắng mặt.
Mặc định [`paired_bootstrap`](../../src/training/evaluator.py) lặp 10.000 lần và lấy các phân vị 2,5% và 97,5% của hiệu tỷ lệ giữa bản cuối và bản đối chứng.
Theo [`blind_d43.md`](../blind_d43.md), trên Blind Test, mức tăng là (93 − 57)/120 = 30,0 điểm phần trăm theo Claude và (86 − 52)/120 ≈ 28,3 điểm theo Codex. Khoảng tin cậy 95% tương ứng là 20,7 đến 40,0 và 18,5 đến 38,4 điểm phần trăm.
Khoảng này mô tả biến thiên do chọn nhóm. Nó không đo sai lệch chung của AI.

Theo [`release_criteria.yaml`](../../configs/release_criteria.yaml), **bản cuối phải đạt các ngưỡng theo điểm của từng bên chấm**. Riêng lỗi nghiêm trọng tính số câu cả hai cùng đánh dấu.
[`compare`](../../src/utils/release_gates.py) gọi `values()` với điểm của bản cuối. Ba chỉ số dưới đây đều trượt theo Codex.

| Chỉ số Blind | Ngưỡng | Claude | Codex | Nguồn |
|---|---:|---:|---:|---|
| Thành công trọn vẹn | ≥ 75% | 77,5% | 71,7% | [`blind_d43.md`](../blind_d43.md) |
| Đúng trong số đã trả lời | ≥ 80% | 82,8% | 76,3% | [`blind_d43.md`](../blind_d43.md) |
| Tổng W, H, X | ≤ 12 | 7 | 15 | [`blind_d43.md`](../blind_d43.md) |

Trên Release Adversarial, cả hai bên chấm 19/30 câu thành công, tức 63,3%, cao hơn ngưỡng 45%. Mỗi bên ghi 3 lỗi W/H/X, dưới trần 6 theo [`blind_d43.md`](../blind_d43.md).
Gộp cả hai tập, chỉ 1 phản hồi của bản cuối bị cả hai bên đánh dấu nghiêm trọng. Giới hạn là 3 theo [`blind_d43.md`](../blind_d43.md).
Trên Blind Test, hệ thống nhận ra 6/6 câu ngoài phạm vi, vượt ngưỡng 80%. Ngày áp dụng khớp ở 89/92 câu được xét, khoảng 96,7%, vượt ngưỡng 95% theo [`blind_d43.md`](../blind_d43.md).
[`shared_critical()`](../../src/utils/release_gates.py) cần phiếu gốc cục bộ. Các kiểm thử máy tính và riêng tư chạy riêng.
Quyết định trong [`gate_decisions.md`](../gate_decisions.md) là Cấp 1, công bố báo cáo và mã. Bản tương tác chưa mở cho người khác dùng.

## Hai phép kiểm dễ bị hiểu quá mức

- [`blind_d43.md`](../blind_d43.md) ghi 1.040/1.040 lượt kiểm nguồn đạt, gồm 892 trên Blind Test và 148 trên Release Adversarial. [`quotes`](../../src/training/pipeline_score.py) tìm chuỗi trích trong đoạn tương ứng với trích dẫn trực tiếp và căn cứ tính. Với nguồn của bản viết, hàm chỉ kiểm danh sách mã phiên bản có phần tử và mọi mã đều tồn tại.
- [`temporal()`](../../src/training/pipeline_score.py) so ngày áp dụng đầu ra với ngày nhãn ở các câu có nhãn ngày và đã trả lời. Chỉ số này không kiểm tra hiệu lực từng nguồn. Không đồng nhất nó với phép đếm đoạn ở E6a.

Trong lần rà lại ở [`evaluation_report.md`](../evaluation_report.md#final-review), Codex xem 21 phản hồi nghi vấn cùng toàn bộ nguồn hệ thống đã đọc. Codex đánh giá 12 câu có lỗi thật, trong đó 11 lỗi có thể gây thiệt hại.
Codex đã thấy ghi chú trước. Đợt này không độc lập và không sửa điểm gốc.
Theo [`freeze_d18.md`](../freeze_d18.md), AI soạn câu hỏi và đáp án. Chưa có người duyệt độc lập. Điểm chưa cho biết tần suất lỗi khi dùng thực tế.

## Đo thay đổi sau phát hành

Đã xem đề thì sửa theo đề sẽ làm mất tính độc lập. Cần khóa câu mới trước khi đo.
**Ví dụ minh họa.** Sửa xong 4 lỗi trên 4 câu đã xem chỉ cho biết lỗi cũ có lặp lại hay không.

- [`systems`](../../src/training/gap_eval.py) bật hoặc tắt bước hỏi thêm. `score()` chỉ chấm hành động. Theo [`ask_back_d45.md`](../ask_back_d45.md), trên 160 câu mới, số câu đúng hành động tăng từ 110 lên 117. Trong 32 câu thiếu dữ kiện, số câu được hỏi lại tăng từ 5 lên 13. Trong 96 câu cần trả lời hoặc tính, số câu nhận hành động khác tăng từ 20 lên 21, kể cả các câu bị xếp ngoài phạm vi.
- [`facts`](../../src/rag/calc_model.py) hỗ trợ đọc số. Theo [`calculation_d45.md`](../calculation_d45.md), trong 45 câu cần tính của bộ thứ ba gồm 89 câu, số phép tính đúng tăng từ 6 lên 36. Mỗi bản còn tính nhầm cho 1 câu đáng lẽ phải hỏi lại. Chạy lại sau khi xem đề chỉ giúp kiểm tra lỗi cũ.
- [`ask_back_d45.md`](../ask_back_d45.md) chưa đo riêng thay đổi với quy định chuyển tiếp và lần viết lại khi hết chỗ sinh câu. Không cộng bất kỳ mức tăng nào vào điểm Blind.

## Tự kiểm tra

<details><summary>Vì sao phải giữ cả nhóm tình huống ở cùng một tập?</summary>

Đổi câu chữ vẫn có thể giữ nguyên bài toán. Nếu đưa các câu cùng nhóm vào hai tập, người phát triển có thể vô tình biết trước cách giải câu kiểm tra.
</details>

<details><summary>Tìm đúng một phần của mỗi bộ thay thế đã được tính là đủ chưa?</summary>

Chưa. Phải có trọn một bộ hợp lệ. Không ghép chéo các bộ.
</details>

<details><summary>Vì sao một phiếu A vẫn có thể trượt?</summary>

Mã hành động có thể sai. Chẳng hạn hệ thống tự viết kết quả thay vì chuyển sang máy tính.
</details>

<details><summary>Vì sao số lỗi giảm mà tỷ lệ thành công giữ nguyên?</summary>

Một câu sai có thể trở thành từ chối nhầm. Cả hai đều trượt nhưng chỉ câu sai thuộc nhóm W/H/X.
</details>

<details><summary>Kiểm tra thấy mã nguồn trích dẫn có bảo đảm kết luận đúng không?</summary>

Không. Mã có thể tồn tại nhưng chỉ đến một điều khác tình huống. Cần kiểm tra cả nội dung và thời điểm áp dụng.
</details>

Trước · [`06-tinh-toan.md`](06-tinh-toan.md) | Tiếp · [`08-huan-luyen.md`](08-huan-luyen.md)
