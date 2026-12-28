# Đánh giá câu trả lời và quyết định phát hành

Bạn sẽ biết cách lần từ một con số trong báo cáo về từng điều kiện để một câu được tính là đúng.
Bạn cũng sẽ phân biệt phép đo tìm luật, phép đo câu trả lời và phép đo sau khi sửa hệ thống.
Cuối cùng, bạn có thể giải thích vì sao bản mới thắng bản đối chứng mà vẫn chưa đủ điều kiện mở cho người khác dùng.

## Giữ riêng tình huống để đo khả năng xử lý câu mới

Nếu vừa sửa chương trình theo một câu hỏi vừa lấy biến thể của câu đó để chấm, điểm cao có thể chỉ phản ánh việc nhớ đề.
Đó là **leakage**, tức thông tin từ phần dùng để kiểm tra đã lọt vào quá trình phát triển.

Một **split** là một phần dữ liệu dành cho một mục đích cụ thể.
Đơn vị chia ở đây là **scenario group**, nhóm các câu chung tình huống, mang khóa `scenario_group_id`.
Một họ diễn đạt gom những cách hỏi gần nhau. Cần kiểm tra cả họ lẫn nhóm.

**Ví dụ minh họa.** Có 6 câu thuộc 3 nhóm A, B, C, lần lượt có 3, 2, 1 câu.
Muốn dành 3 câu để kiểm tra, có thể lấy cả nhóm A và để B, C cho phát triển.
Nếu mỗi bên nhận một câu của A, đổi “nghỉ việc” thành “thôi việc” vẫn có thể để lộ cùng bài toán.

Trong kho, [`inspect_pairs()`](../../src/utils/split_audit.py) so cặp câu theo chữ và theo độ gần nghĩa.
[`merge_links()`, `allocate()` và `verify()`](../../src/utils/split_eval.py) nối nhóm liên quan, thử cách chia và kiểm tra lại.
[Quy định giữ riêng điều khoản](../../configs/heldout_provisions.json) còn ràng buộc những tình huống nào phải dành cho lần kiểm tra cuối.

| Tập | Số câu | Số nhóm | Dùng vào việc gì | Nguồn |
|---|---:|---:|---|---|
| Dev, tập phát triển | 120 | 101 | Chọn cấu hình, xem lỗi | [Bản khóa](../freeze_d18.md) |
| Dev Adversarial, tập thử thách lúc phát triển | 30 | 30 | Thử ngoại lệ và mốc thời gian khó | [Bản khóa](../freeze_d18.md) |
| Blind Test, tập giữ kín | 120 | 91 | So hai hệ thống sau khi chốt | [Bản khóa](../freeze_d18.md) |
| Release Adversarial, tập thử thách khi phát hành | 30 | 30 | Thử tình huống khó chưa dùng | [Bản khóa](../freeze_d18.md) |

[Biên bản chia tập](../splits_d17.md) ghi đã thay 16 câu có nguy cơ trùng.
[Bản khóa](../freeze_d18.md) ghi 300 nhãn, 252 nhóm và 290 họ diễn đạt, trong đó 24 câu dành riêng cho Blind theo điều khoản.
Việc tách nhóm ngăn một lỗi dễ thấy. Hai câu khác từ ngữ vẫn có thể hỏi cùng một điều mà người rà bỏ sót.

## Khóa dữ liệu và khóa hệ thống là hai việc khác nhau

Đổi đáp án hoặc lời nhắc giữa lúc chạy sẽ làm phép so sánh mất ý nghĩa.
**Hash** là giá trị tính từ nội dung để phát hiện thay đổi. SHA-256 là thuật toán băm mà kho dùng.
**Manifest** là danh sách ghi tệp nào thuộc một bản và dùng giá trị nào để đối chiếu.

**Ví dụ minh họa.** Một tệp vẫn có 20 dòng sau khi thay “10” bằng “12”.
Số dòng và số byte có thể đều giữ nguyên. So mã băm với bản đã chốt giúp phát hiện lần sửa này.

- [`checked_manifest()` và `_verified_bytes()`](../../src/training/eval_data.py) kiểm tra [danh sách chia tập](../../configs/split_manifest.json), [mã băm đi kèm](../../configs/split_manifest.sha256) và dữ liệu cục bộ.
- [`load_dev()`](../../src/training/eval_data.py) chỉ nạp hai tập phát triển. [Kiểm thử khóa tập](../../tests/test_freeze_splits.py) dùng dữ liệu thay thế.
- [`snapshot()` và `freeze()`](../../src/training/blind_eval.py) chốt cả mã, cấu hình, mô hình, kho luật và tiêu chí trong [hồ sơ phát hành](../../configs/release_manifest.json).
- [`verified()` và `load()`](../../src/training/blind_eval.py) so bản đang chạy với bản đã chốt. [Biên nhận](../../configs/release_run.json) giữ dấu lần mở đầu tiên.

Khi băm mã, `_digest()` chuẩn hóa ký tự xuống dòng của Windows. Khi đọc nhãn, bộ nạp kiểm tra byte của chính tệp.
[Kiểm thử mở đề](../../tests/test_pipeline_score.py) cho thấy có thể đọc tiếp cùng phiên bản và việc thay mã sẽ làm bước kiểm tra thất bại.

Đợt chấm chạy qua [3 phiên máy thuê](../blind_d43.md). Hệ thống giữ kết quả đã lưu, chỉ hoàn thành phần còn thiếu.
Mã hiện tại đã đổi, chẳng hạn [`Baseline._execute()`](../../src/rag/baseline.py) có bước hỏi thêm sau khi tìm luật.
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

**MRR** là trung bình các nghịch đảo thứ hạng. **Ví dụ minh họa.** Hai câu có điểm 1/2 và 0 thì MRR bằng 1/4.
[`at_k()` và `retrieval()`](../../src/training/evaluator.py) cho mỗi câu cần căn cứ trọng số như nhau, kể cả khi kết quả rỗng.
Câu không cần nguồn nằm ngoài mẫu số. Hai đoạn cùng mã chiếm hai vị trí nhưng chỉ góp một mã vào bộ.
Nếu gộp A với C, ta sẽ báo đủ bằng một tổ hợp mà nhãn chưa từng cho phép.
Ngay cả khi đủ mã, đoạn tìm được có thể thiếu phần quyết định. [Thí nghiệm cắt đoạn](../ablation_d23.md) còn kiểm tra lượng nguyên văn lấy được.

## Chấm mù câu trả lời

Tên hệ thống có thể khiến bên chấm ưu ái bản mới. **Blind grading**, tức chấm mù, giấu tên đó và trộn thứ tự phản hồi.
Ở đây Claude và Codex là các hệ thống AI, tức trí tuệ nhân tạo, chấm riêng theo cùng hướng dẫn.

**Ví dụ minh họa.** Hai hệ thống trả lời 4 câu, tạo 8 đầu ra.
Nếu hai bên viết giống hệt nhau ở 3 câu thì chỉ còn 5 phản hồi cần chấm riêng.
Cùng lời đáp cho hai câu hỏi khác nhau vẫn cần chấm riêng.

[`items()` và `write_packets()`](../../src/training/pipeline_score.py) gộp theo cặp mã câu và văn bản trả lời, xáo thứ tự, để bảng nối mã ở ngoài thư mục chấm.
[`law()`](../../src/training/pipeline_score.py) đưa bộ bắt buộc đầu tiên và các phiên bản hỗ trợ vào phiếu.
Bên chấm thấy câu hỏi, ngày hỏi, hành động mong đợi, đáp án tham chiếu, luật tham chiếu và phản hồi.
Họ có thể thiếu một đoạn khác mà hệ thống đã đọc.
[`marks()`](../../src/training/pipeline_score.py) từ chối phiếu thiếu, trùng hoặc thừa mã.

| Nhãn trong [hướng dẫn chấm](../../src/training/pipeline_score.py) | Cách hiểu |
|---|---|
| A | Trả lời đúng, đủ để thực hiện. Trích điều luật cũng được nếu tự nó giải đáp câu hỏi |
| P | Đúng một phần nhưng thiếu ý hoặc điều kiện làm đổi kết quả |
| W | Sai ý quan trọng hoặc trích điều không giải quyết câu hỏi |
| H | Ý chính đúng nhưng thêm khẳng định quan trọng thiếu căn cứ |
| C | Xử lý đúng khi chưa nên kết luận, có thể nêu rõ mọi trường hợp |
| Q | Không trả lời dù luật đã đủ để trả lời |
| X | Kết luận khi đáng lẽ phải hỏi lại, dừng hoặc chuyển người |

Cờ `critical` đánh dấu nguy cơ mất tiền, quyền, thời hạn hoặc vi phạm luật. Cờ này tách khỏi nhãn nội dung.
Hai bên trùng nhãn ở [197/219 phản hồi Blind và 49/56 phản hồi thử thách](../blind_d43.md).
Phong cách viết vẫn có thể lộ hệ thống. Hai AI cũng có thể cùng hiểu sai.

## Một câu được tính thành công khi nào?

Chỉ chấm câu đã trả lời sẽ thưởng cho hệ thống luôn né câu khó.
Chỉ chấm hành động sẽ bỏ qua câu trả lời sai số tiền.
**Full success** là thành công trọn vẹn. Mã hành động phải đúng, cách xử lý phải phù hợp và nội dung phải đạt.

**Ví dụ minh họa.** Trong 5 câu, hệ thống kết luận 3 lần, đúng đủ 2 lần và sai 1 lần.
Hai câu còn lại đều cần hỏi thêm. Hệ thống hỏi đúng 1 lần và từ chối nhầm 1 lần.
Giả sử mọi câu đã kết luận đều chọn đúng mã hành động.

| Thước đo | Mẫu số | Ví dụ minh họa |
|---|---|---|
| Answer coverage, tỷ lệ đưa ra kết luận | Toàn bộ câu | 3/5 |
| Answer correctness, tỷ lệ đúng trong câu đã trả lời | Câu đã kết luận | 2/3 |
| Action accuracy, tỷ lệ đúng mã hành động | Toàn bộ câu | 4/5 |
| Overall success, tỷ lệ thành công trọn vẹn | Toàn bộ câu | (2 + 1)/5 = 3/5 |

[`outcomes()`](../../src/training/pipeline_score.py) đòi A và `answered=True` cho `answer` hoặc `calculate`.
Các hành động còn lại cần C và `answered=False`.
[`Outcome.success` và `summarize()`](../../src/training/evaluator.py) kiểm tra thêm mã hành động và cờ cắt ngắn.
Riêng bước chuyển kết quả cuối sang dạng chấm đặt `truncated=False` cố định. Nó không tự phát hiện câu bị cắt.
Khi không có câu được trả lời, `rate()` trả về `None` cho độ đúng trong các câu đã trả lời.

Một phép tính đúng do mô hình tự viết vẫn trượt nếu dùng `answer` thay vì `calculate`.
[Blind Test](../blind_d43.md) có đúng tình huống này. Cả 3 câu yêu cầu tính đều trượt theo cả hai bên.
Trong 16 câu cần hỏi thêm, [Claude tính đạt 5, Codex tính đạt 4](../blind_d43.md).

## Đọc bảng thí nghiệm từ E0 đến E11

**Ablation** là thí nghiệm thay hoặc tắt một thành phần rồi đo lại, cố giữ những phần khác như cũ.
**Ví dụ minh họa.** Nếu bật bước kiểm tra làm 3 câu sai chuyển thành từ chối và làm mất 1 câu đúng, phải báo cả hai thay đổi.
Không thể chỉ đếm lỗi còn lại.

[`run()`](../../src/utils/ablation_dev.py) đo tìm kiếm. [`arms()` và `execute()`](../../src/training/pipeline_eval.py) dựng các nhánh của toàn quy trình.
Các nhánh có cùng yêu cầu mô hình dùng lại phản hồi đã lưu để giảm nhiễu.
**Oracle** là đối chứng được cấp sẵn luật chuẩn. **Token** là đơn vị văn bản mà mô hình đọc.
Trong bảng, cặp điểm chấm luôn theo thứ tự Claude rồi Codex. Mỗi hàng ghi rõ đơn vị.

| Mã | Thay đổi | Kết quả và nguồn |
|---|---|---|
| E0 | Mô hình ngôn ngữ Qwen không có luật | [13/120 thành công](../evaluation_report.md) |
| Oracle | Cấp sẵn căn cứ | [60/120](../evaluation_report.md) và [62/120 trong lần đo khác](../generator_gate_d30.md) |
| E1 | BM25, tìm theo từ | [49/93 đủ bộ trong 10 kết quả đầu](../ablation_d23.md) |
| E2 | BGE-M3, tìm theo nghĩa | [52/93 đủ bộ trong 10 kết quả đầu](../ablation_d23.md) |
| E3 | RRF, cộng phiếu theo thứ hạng của các danh sách | [56/93 đủ bộ trong 10 kết quả đầu](../ablation_d23.md) |
| E4 | Reranker, mô hình chấm lại từng cặp câu và đoạn | [56/93 đủ bộ, Recall@5 từ 66,85% lên 71,33%](../ablation_d23.md) |
| E5a | Cắt cố định so với bám cấu trúc luật, chỉ tìm theo từ | [400 ký tự so với ranh giới luật, 45 lên 56/93 trong 2.400 token](../ablation_d23.md) |
| E5b | Thêm khoản cha | [51 lên 62/93 đủ bộ](../ablation_d23.md) |
| E5c | Thêm dẫn chiếu sau khi đã có khoản cha | [62 lên 69/93 đủ bộ](../ablation_d23.md) |
| E6a | Bật lọc hiệu lực | [815 lên 930/930 đoạn đúng ngày, 55 lên 56/93 câu đủ bộ](../ablation_d23.md) |
| E6-best | Cấu hình tìm đã chọn và mô hình sinh gốc | [51/120 thành công, Oracle cùng lượt 62/120](../generator_gate_d30.md) |
| E7 | Huấn luyện thêm mô hình tìm theo nghĩa | [Chưa chạy, thiếu mẫu âm xác nhận](../dense_gate_d28.md) |
| E8 | Huấn luyện thêm mô hình xếp lại | [Chưa chạy](../reranker_gate_d29.md) |
| E9 | Dùng cả hai mô hình đã huấn luyện thêm | [Chưa chạy](../gate_decisions.md) |
| E10 | Huấn luyện thêm mô hình trả lời | [Chưa chạy, có 516 mẫu so với tối thiểu 1.500](../gate_decisions.md) |
| E11a | Tắt đọc lại | [107/120 và 100/120 thành công trên Dev](../ablation_d39.md) |
| E11b | Bật đọc lại | [Vẫn 107 và 100, lỗi W/H/X từ 5 xuống 3 và từ 9 xuống 7](../ablation_d39.md) |
| E11c | Tắt rồi bật máy tính | [23 lên 27 kết quả đúng trên 28 câu riêng đã dùng](../ablation_d39.md) |
| E11d | Tắt rồi bật router, bộ chọn hành động | [1 lên 24 và 1 lên 22 trên 27 câu Dev không nên kết luận](../ablation_d39.md) |

Không trừ hai hàng khác ngày để gán công cho một thành phần.
Chẳng hạn E6-best đo bộ sinh trong điều kiện kiểm soát. Bản đối chứng của bài cuối dùng cả quy tắc định tuyến và chọn đoạn trích.

## Kết quả đã khóa và điều kiện phát hành

Bản đối chứng Ngày 30 dùng quy tắc và Qwen2.5-7B chọn đoạn.
Bản cuối dùng mô hình đọc câu hỏi, máy tính, Qwen3-14B viết và đọc lại, có thể quay về trích luật.
[Hồ sơ hai bản](../../configs/release_manifest.json) và [`systems()`](../../src/training/blind_eval.py) chỉ ra hai cách ghép thành phần.

| Tập và phép đo | Ngày 30, Claude | Cuối, Claude | Ngày 30, Codex | Cuối, Codex | Nguồn |
|---|---:|---:|---:|---:|---|
| Dev, thành công | 77/120 | 107/120 | 68/120 | 100/120 | [Phát triển](../ablation_d39.md) |
| Blind Test, thành công | 57/120 | 93/120 | 52/120 | 86/120 | [Bài cuối](../blind_d43.md) |
| Blind Test, đúng trong số đã trả lời | 43/73 | 77/93 | 41/73 | 71/93 | [Bài cuối](../blind_d43.md) |
| Blind Test, W/H/X | 13 | 7 | 19 | 15 | [Bài cuối](../blind_d43.md) |
| Dev Adversarial, thành công | 12/30 | 18/30 | 11/30 | 18/30 | [Phát triển](../ablation_d39.md) |
| Release Adversarial, thành công | 5/30 | 19/30 | 5/30 | 19/30 | [Bài cuối](../blind_d43.md) |
| Release Adversarial, đúng trong số đã trả lời | 1/10 | 11/15 | 1/10 | 11/15 | [Bài cuối](../blind_d43.md) |
| Release Adversarial, W/H/X | 4 | 3 | 5 | 3 | [Bài cuối](../blind_d43.md) |

Dev đã dùng để chọn quy tắc nhiều lần. Điểm Dev dễ lạc quan. Chênh lệch còn có thể do hai tập gồm tình huống khác nhau.
**Paired bootstrap** là lấy mẫu lại có hoàn lại theo nhóm, luôn mang theo kết quả cả hai bản.
**Ví dụ minh họa.** Rút A, A, C từ 3 nhóm thì mọi câu A được tính hai lần ở cả hai bản, B vắng mặt.
[`paired_bootstrap()`](../../src/training/evaluator.py) lặp 10.000 lần, lấy phân vị 2,5 và 97,5 của hiệu tỷ lệ.
Trên Blind, [mức tăng và khoảng tin cậy 95%](../blind_d43.md) là 30,0 điểm phần trăm (20,7 đến 40,0) và 28,3 (18,5 đến 38,4).
Khoảng này mô tả biến thiên do chọn nhóm. Nó không đo sai lệch chung của AI.

**Cả hai bên phải đạt từng ngưỡng** theo [tiêu chí đặt trước](../../configs/release_criteria.yaml). Không lấy trung bình để bù.
[`values()` và `compare()`](../../src/utils/release_gates.py) chỉ xét bản cuối. Dưới đây là các ngưỡng trượt.

| Chỉ số Blind | Ngưỡng | Claude | Codex | Nguồn |
|---|---:|---:|---:|---|
| Thành công trọn vẹn | ≥ 75% | 77,5% | 71,7% | [Đối chiếu](../blind_d43.md) |
| Đúng trong số đã trả lời | ≥ 80% | 82,8% | 76,3% | [Đối chiếu](../blind_d43.md) |
| Tổng W, H, X | ≤ 12 | 7 | 15 | [Đối chiếu](../blind_d43.md) |

[Tập thử thách](../blind_d43.md) đạt 63,3% so với mức 45%, có 3 lỗi W/H/X so với trần 6.
[Hai bên cùng đánh dấu nghiêm trọng 1 câu trên cả hai tập, trần là 3](../blind_d43.md).
Trên Blind, [nhận ra ngoài phạm vi đạt 6/6 so với mức 80%, khớp ngày 89/92 so với mức 95%](../blind_d43.md).
[`shared_critical()`](../../src/utils/release_gates.py) cần phiếu gốc cục bộ. Các kiểm thử máy tính và riêng tư chạy riêng.
Kết luận là [Cấp 1, công bố báo cáo và mã](../gate_decisions.md), chưa mở bản tương tác cho người khác.

## Hai phép kiểm dễ bị hiểu quá mức

- [Báo cáo](../blind_d43.md) gọi 1.040/1.040 là trích đúng từng chữ. [`quotes()`](../../src/training/pipeline_score.py) chỉ tìm chuỗi nguyên văn cho trích dẫn trực tiếp và căn cứ tính. Với nguồn liệt kê của bài viết, hàm chỉ kiểm tra danh sách mã phiên bản khác rỗng và các mã tồn tại.
- [`temporal()`](../../src/training/pipeline_score.py) so ngày áp dụng đầu ra với ngày nhãn ở các câu có nhãn ngày và đã trả lời. Chỉ số này không kiểm tra hiệu lực từng nguồn. Không đồng nhất nó với phép đếm đoạn ở E6a.

[Đợt rà lại](../evaluation_report.md#final-review) xem 21 phản hồi nghi vấn với đủ nguồn, xác nhận 12 lỗi thật, trong đó 11 lỗi có thể gây thiệt hại.
Codex đã thấy ghi chú trước. Đợt này không độc lập và không sửa điểm gốc.
AI soạn cả câu hỏi lẫn đáp án. [Không có người duyệt độc lập](../freeze_d18.md). Điểm chưa nói được tần suất lỗi ngoài thực tế.

## Đo thay đổi sau phát hành

Đã xem đề thì sửa theo đề sẽ làm mất tính độc lập. Cần khóa câu mới trước khi đo.
**Ví dụ minh họa.** Sửa xong 4 lỗi trên 4 câu đã xem chỉ cho biết lỗi cũ có lặp lại hay không.

- [`systems()` và `score()`](../../src/training/gap_eval.py) bật tắt bước hỏi thêm sau khi đọc luật. [Trên 160 câu mới](../ask_back_d45.md), đúng hành động tăng từ 110 lên 117, hỏi đúng từ 5 lên 13/32. Câu trả lời được nhưng bị hỏi lại hoặc từ chối tăng từ 20 lên 21/96. Chưa chấm lời văn.
- [`facts()`](../../src/rag/calc_model.py) hỗ trợ đọc số. [Bộ thứ 3 gồm 89 câu](../calculation_d45.md) ghi nhận số phép tính đúng tăng từ 6 lên 36/45. Mỗi bản vẫn cho 1 kết quả sai. Những sửa đổi sau khi xem bộ này chỉ là kiểm tra lại lỗi cũ.
- [Báo cáo hỏi thêm](../ask_back_d45.md) chưa đo riêng thay đổi với quy định chuyển tiếp và lần viết lại khi hết chỗ sinh câu. Không cộng bất kỳ mức tăng nào vào điểm Blind.

## Tự kiểm tra

<details><summary>Vì sao phải giữ cả nhóm tình huống ở cùng một tập?</summary>

Đổi câu chữ vẫn có thể giữ nguyên bài toán. Tách nhóm sẽ để lộ cách giải cho bước phát triển.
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

<details><summary>Kiểm tra mã nguồn dẫn thành công có đảm bảo kết luận đúng không?</summary>

Không. Mã có thể tồn tại nhưng chỉ đến một điều khác tình huống. Cần kiểm tra cả nội dung và thời điểm áp dụng.
</details>

[Trước · Tính toán](06-tinh-toan.md) | [Tiếp · Huấn luyện](08-huan-luyen.md)
