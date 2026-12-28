# Huấn luyện và quyết định giữ mô hình gốc

Bạn sẽ hiểu mô hình có thể học gì từ một mẫu hỏi đáp và phần trọng số nào thay đổi khi học.
Bạn sẽ biết cách đọc biên bản duyệt dữ liệu, kết quả chạy thử và sổ chi phí.
Bạn cũng sẽ phân biệt kế hoạch huấn luyện mô hình trả lời với lần huấn luyện bộ định tuyến sau phát hành.

## Khi nào cần cho mô hình học thêm?

Một câu sai có thể do tìm nhầm luật, chọn sai hành động hoặc đọc sai điều kiện trong đoạn đã tìm.
Mỗi lỗi cần dữ liệu khác nhau. Trước khi cập nhật trọng số, hãy thử giữ nguyên câu hỏi rồi đổi phần thông tin mô hình nhận được.

**Ví dụ minh họa.** Trong 10 câu sai, cấp sẵn đúng luật giúp sửa 6 câu.
Với 4 câu còn lại, nếu mô hình vẫn kết luận khi thiếu dữ kiện thì đưa thêm đoạn luật chưa chắc có ích.
Ta cần xem nó có nhận ra lúc phải hỏi lại hay không.

Trong dự án, **retriever** tìm các đoạn ứng viên, **reranker** chấm lại độ liên quan của từng cặp câu hỏi và đoạn luật.
**Router** chọn hành động, còn **generator** là mô hình sinh văn bản.
[`Baseline._execute()`](../../src/rag/baseline.py) cho thấy một câu có thể dừng trước khi tới bước viết.
Nếu dùng mọi câu sai để huấn luyện bộ sinh, ta sẽ dạy nó sửa cả lỗi của những bước nó không điều khiển.
Thử cấp luật chuẩn cũng chỉ là chẩn đoán. Đổi đoạn luật có thể đổi cả độ dài và độ khó của đầu vào.

## SFT dạy mô hình trả lời thế nào?

Mô hình ngôn ngữ dự đoán phần văn bản tiếp theo. Nó có thể viết trôi chảy mà vẫn chọn sai việc cần làm.
**Fine-tuning** là cập nhật thêm trọng số của mô hình đã học trước.
**SFT** viết tắt của *supervised fine-tuning*, tức tinh chỉnh có giám sát bằng cặp đầu vào và phản hồi mẫu.

Mỗi lượt học cung cấp lời hướng dẫn, câu hỏi có thể kèm luật, rồi phản hồi cần học.
**ChatML** là cách ghi rõ vai trò `system`, `user` và `assistant` cho các phần đó.
**Tokenizer** tách văn bản thành các **token**, đơn vị mô hình xử lý, rồi đổi chúng thành mã số.
**Loss** là đại lượng phạt dự đoán sai. Khi dự đoán token đích, mô hình được nhìn phần đứng trước.

**Ví dụ minh họa.** Có 5 token đầu vào, 2 token trả lời và 1 token kết thúc.
Mô hình đọc cả 8 token, nhưng chỉ 3 vị trí cuối góp vào loss.
Nếu ở vị trí đầu của lời đáp mô hình cho từ đúng xác suất 0,8 thay vì 0,2 thì mức phạt tại đó thấp hơn.

[`encode()`](../../src/training/qlora_v1.py) dựng cả phần đầu và toàn đoạn hội thoại.
Hàm kiểm tra phần đầu khớp từng mã, câu trả lời giải mã lại đúng và có dấu kết thúc hợp lệ.
**Mask** là cách đánh dấu vị trí bỏ qua. [Mã nhãn `-100`](../../src/training/qlora_v1.py) loại phần đầu và phần thừa sau dấu kết thúc khỏi loss.
**Padding** là phần đệm để các chuỗi trong cùng lượt có độ dài bằng nhau.
[`collate()`](../../src/training/qlora_v1.py) che cả phần đệm. [Kiểm thử](../../tests/test_qlora_v1.py) kiểm tra riêng đích học và phần đệm.

Nếu tính cả câu hỏi, phần luật dài có thể chi phối tín hiệu học. Nếu cắt đuôi, mẫu có thể mất điều kiện quyết định.
Mặt khác, che đúng vị trí vẫn có thể dạy mô hình bắt chước một đáp án sai.

## LoRA giữ phần nào cố định?

Cập nhật toàn bộ ma trận trọng số cần bộ nhớ cho cả trọng số, đạo hàm và trạng thái của thuật toán cập nhật.
**LoRA** (*Low-Rank Adaptation*) giữ ma trận gốc W cố định.
Nó học hai ma trận nhỏ A và B để tạo phần điều chỉnh theo dạng B × A, có thêm hệ số co giãn.
Phần học thêm gọi là **adapter**. **Rank** là chiều trung gian giữa hai ma trận.

**Ví dụ minh họa.** W có 6 hàng và 8 cột, tức 48 phần tử.
Chọn rank 2 thì B có kích thước 6 × 2, A có kích thước 2 × 8.
Chỉ cần học 12 + 16 = 28 phần tử để tạo một thay đổi cùng kích thước với W.
Với đầu vào x, có thể tính W x và cộng phần điều chỉnh từ B(A x).

[`run()`](../../src/training/qlora_v1.py) gọi `get_peft_model()` để gắn adapter vào các phép biến đổi đã chọn.
Sau đó mã kiểm tra mọi tham số cho phép cập nhật đều có `lora_` trong tên.
Nếu quên khóa mô hình gốc, nhu cầu bộ nhớ và phạm vi thay đổi sẽ khác hẳn dự toán.
Rank nhỏ cũng giới hạn những thay đổi adapter có thể biểu diễn. Tiết kiệm tham số không đảm bảo tăng chất lượng.

## QLoRA giảm thêm bộ nhớ bằng cách nào?

Ngay cả khi đóng băng trọng số, vẫn phải giữ mô hình gốc trong bộ nhớ để chạy.
**Quantization**, hay lượng tử hóa, biểu diễn trọng số bằng ít bit hơn. Bit là đơn vị nhị phân.
**QLoRA** kết hợp mô hình gốc lượng tử hóa với phần LoRA được huấn luyện ở độ chính xác cao hơn.

**Ví dụ minh họa.** Với 1.000 giá trị, lưu 16 bit mỗi giá trị tốn 16.000 bit, lưu 4 bit tốn 4.000 bit.
Đây chỉ là dung lượng phần số. Còn phải giữ thông tin để đọc lại các giá trị và kết quả trung gian.

[`run()`](../../src/training/qlora_v1.py) nạp nền bằng `load_in_4bit=True`, kiểm tra có lớp `Linear4bit` rồi mới gắn LoRA.
Cờ này thuộc chương trình huấn luyện. [Máy chủ trả lời](../../src/utils/check_baseline.py) dùng `qwen()` đọc tệp mô hình đã lượng tử hóa để suy luận.
**Inference**, hay suy luận, là dùng trọng số hiện có để tạo đầu ra. Bản thân việc nạp mô hình nén không tạo ra lần học.
Nếu chỉ xem dung lượng tệp mô hình để chọn máy, ta dễ bỏ sót bộ nhớ khi học trên chuỗi dài.
Lượng tử hóa cũng làm mất một phần độ chính xác số.

## Đọc cấu hình dự kiến trước khi xem kết quả

**Batch** là nhóm mẫu dùng chung cho một lần cập nhật. **Micro-batch** là phần nhỏ chạy vừa bộ nhớ.
**Gradient** là đạo hàm của loss theo tham số. Có thể cộng dồn gradient qua nhiều phần nhỏ rồi mới cập nhật.
**Epoch** là một lượt đi qua tập học. **Learning rate** điều khiển độ lớn bước cập nhật.

**Ví dụ minh họa.** Với 10 mẫu, mỗi phần nhỏ có 2 mẫu, tích lũy 2 phần mỗi lần, thứ tự cập nhật sẽ là 4, 4, 2 mẫu.
Nhóm cuối nhỏ hơn vẫn được dùng. Không được lấy số lần đọc phần nhỏ làm số lần cập nhật.

| Tham số dự kiến | Giá trị | Diễn giải và nguồn |
|---|---|---|
| Nền | Qwen2.5-7B-Instruct-bnb-4bit | [Tên đầy đủ và bản trọng số cố định](../../configs/qlora_v1.json) |
| Rank, alpha | 16, 32 | [Chiều trung gian và tham số điều chỉnh độ lớn của LoRA](../../configs/qlora_v1.json) |
| Micro-batch, tích lũy | 4, 2 | [Cách gom mẫu](../../configs/qlora_v1.json) |
| Epoch, độ dài tối đa | 3, 1.536 token | [Số lượt và giới hạn từng mẫu](../../configs/qlora_v1.json) |
| Learning rate, warmup | 0,0001 và 0,05 | [Mức học và phần đầu dùng để tăng dần mức học](../../configs/qlora_v1.json) |
| Kiểm tra, lưu, patience | Mỗi 25 bước, mỗi 25 bước, 4 lần | [Patience là số lần đánh giá liên tiếp không cải thiện trước khi dừng](../../configs/qlora_v1.json) |

[`plan()`](../../src/training/qlora_v1.py) xáo mẫu theo **seed**, giá trị khởi tạo chuỗi giả ngẫu nhiên, để dựng lại đúng thứ tự.
`schedule()` tăng dần rồi giảm mức học theo đường cosine. `track()` và `finished()` theo dõi loss trên tập kiểm định.
Nếu không tách tập kiểm định, có thể chọn bản nhớ mẫu học tốt nhất.
Đây là [kế hoạch đã bỏ qua](../pre_d34.md). Không có điểm chất lượng của mô hình trả lời học theo bảng này.

## Ai viết và ai duyệt mẫu?

**Teacher** là mô hình soạn phản hồi mẫu. **Student** là mô hình dự kiến học từ phản hồi đó.
Teacher có thể được cấp sẵn nguồn. Student có thể học cả lỗi thiếu ngoại lệ của teacher.
Cần chấm riêng hành động, nội dung, căn cứ và cách hỏi dữ kiện.

**Ví dụ minh họa.** Một teacher chọn đúng hành động ở 9/10 câu nhưng dẫn đủ nguồn ở 6/10.
Nếu chỉ xét hành động, ta có thể giữ cả câu khẳng định thiếu căn cứ.
Một câu cần biết “đã thỏa thuận chưa” cũng chưa đạt nếu nó chỉ hỏi lại ngày đã có.

[`grade()`](../../src/training/teacher_confirm.py) xử lý đợt xác nhận sau khi chốt cách soạn mẫu.
[Biên bản](../silver_release.md) ghi lần đầu đạt 94/100, sau sửa đạt 100/100 trên chính bộ đó.
Điểm sau sửa phản ánh cả quy tắc chỉnh bản nháp và đánh giá của AI, tức trí tuệ nhân tạo.
Không thể lấy nó làm tỷ lệ đúng trên câu hỏi người dùng thật.

| Trạng thái theo [kế hoạch duyệt](../ai_review_plan.md) | Ý nghĩa |
|---|---|
| Nháp | Có nội dung để kiểm tra, chưa có quyết định nhận |
| Silver | AI đối chiếu nguồn, giải thích quyết định, `ai_reviewed` và `human_approved=false` |
| Giữ lại, sửa hoặc loại | Chưa đưa vào tập dùng được. Bản sửa liên kết với bản trước |
| Gold | Chuyên gia đã xác nhận và có biên bản. Kho chưa có nhãn loại này |

[`assemble()` và `close()`](../../src/training/silver_merge.py) gộp các mẫu đã chấp nhận thành bản nghiên cứu.
[`research()`](../../src/training/silver_merge.py) kiểm lại sổ quyết định, mã băm bản trước và từng phần dữ liệu.
Mã băm là dấu kiểm tính từ nội dung để nhận ra tệp đã đổi.
Nếu mất lịch sử duyệt, cùng một bản sửa có thể bị đếm thêm như tình huống mới.
Tên lịch sử như *Gold Evidence* chỉ căn cứ tham chiếu trong thí nghiệm. [Kế hoạch duyệt](../ai_review_plan.md) phân biệt rõ với xác nhận chuyên gia.

## Gate A, B và C quyết định việc gì?

**Gate** là điểm ra quyết định dựa trên điều kiện đặt trước. **Pilot** là lượt thử nhỏ để xem hướng làm có khả thi.
Mỗi gate trả lời một câu hỏi khác nhau. Qua bước chẩn đoán vẫn có thể phải dừng vì dữ liệu yếu.

### Gate A tìm nơi phát sinh lỗi

Nếu chỉ nhìn điểm cuối, ta không biết nên sửa tìm kiếm hay cách trả lời.
So sánh bộ sinh khi tự tìm luật với **Oracle**, đối chứng được cấp đúng luật, rồi kiểm tra cả luồng thực.

**Ví dụ minh họa.** Nếu cả hai nhánh đều trượt 7/8 câu cần hỏi thêm, chỉ tăng số đoạn tìm được khó nhắm trúng lỗi này.
[`failure_breakdown()` và `gate_report()`](../../src/utils/full_generation_d25.py) phân loại lỗi trong phép đo có kiểm soát.
[Biên bản Gate A](../gate_decisions.md) ghi 34/120 câu lệch mã hành động và chỉ 1/27 câu không cần căn cứ thành công.
Đợt đo lại bật định tuyến và kiểm chứng còn phát hiện các bước này chặn quá nhiều câu.
Nếu bỏ qua phép đo cả luồng, ta dễ quy mọi lỗi cho bộ sinh. Bằng chứng này cũng chưa đủ để cho phép huấn luyện tìm kiếm.

### Gate B cần mẫu âm đáng tin

**Positive** là đoạn phù hợp với câu hỏi. **Hard negative** là đoạn trông rất liên quan nhưng thực sự không giúp trả lời.
Một **false negative** ở đây là đoạn đúng bị gán nhầm thành mẫu âm.
Huấn luyện trên nhãn đó sẽ đẩy căn cứ cần dùng ra xa câu hỏi.

**Ví dụ minh họa.** Có 3 đoạn A, B, C cùng nói về trợ cấp.
A nêu điều kiện, B nêu thời gian tính, C áp dụng cho chế độ khác.
Nếu nhãn ban đầu chỉ ghi A, lấy ngay B làm mẫu âm sẽ phạt mô hình vì tìm được phần cần thiết.

[`exclusions()`, `mine()` và `human_labels()`](../../src/training/retriever_mining.py) lọc, tìm ứng viên rồi tách bước xác nhận.
[Kiểm tra mẫu âm](../false_negative_audit.md) ghi 60 câu dự thảo, 35 cách ly, 25 chờ duyệt và 0 mẫu âm được người duyệt xác nhận.
Qua các lượt rà, [12/72 cặp](../false_negative_audit.md) được chuyển sang căn cứ thay thế hoặc bổ trợ.

- [`diagnose()`](../../src/utils/dense_gate_d28.py) đo tìm theo nghĩa. [Tăng độ sâu từ 40 lên 80 hoặc 160](../dense_gate_d28.md) vẫn chỉ đủ căn cứ cho 62/93 câu sau khi giữ 25 đoạn.
- [`analyze()`](../../src/utils/reranker_gate_d29.py) đo xếp lại. [Trong 2.400 token](../reranker_gate_d29.md), tắt đạt 63/93, xếp lại 25 ứng viên đạt 69/93, xếp lại 40 đạt 68/93.

Giữ mô hình gốc. [E7, E8 và E9 chưa chạy](../gate_decisions.md).
Tăng độ sâu chưa giúp trong phép thử này. Ta chưa biết một mô hình học từ mẫu âm tốt có cải thiện hay không.

### Gate C xét dữ liệu cho mô hình trả lời

Hướng sửa chỉ có giá trị khi tập học chứa đủ hành vi cần sửa.
**Ví dụ minh họa.** Tập 100 mẫu gồm 90 bài chép đoạn và 10 bài hỏi lại không cho nhiều cơ hội học cách xử lý thiếu dữ kiện.

[`evaluate()`](../../src/utils/generator_gate_d30.py) đo bộ sinh gốc. [Trong 69 câu đã đủ mã căn cứ, 27 câu vẫn trượt](../gate_decisions.md).
Điều này cho phép làm pilot. Sau đó dự án phải đếm **mẫu được nhận**, tách **train** để học và **validation** để chọn cấu hình.

| Mốc | Số liệu và nguồn |
|---|---|
| Bản nghiên cứu trước | [446 mẫu, 295 train và 151 validation](../silver_release.md) |
| Bản chốt | [516 mẫu, 326 train và 190 validation](../gate_decisions.md) |
| Phân bố | [395 trả lời, 49 hỏi thêm, 57 dừng, 10 ngoài phạm vi, 5 chuyển người](../silver_pre_d34.json) |
| Điểm lệch | [330 mẫu là bài chọn điểm luật](../pre_d34.md) |
| Điều kiện chưa đạt | [Tối thiểu 1.500](../gate_decisions.md), [thiếu 984 và có 0 xác nhận của người](../silver_pre_d34.json) |

[`supply()`](../../src/training/pre_d34_forecast.py) ước lượng nguồn mẫu còn lại.
[Kịch bản dự báo cao nhất là 1.040 mẫu](../pre_d34.md). Đây là dự báo, chưa sinh ra số mẫu đó.
Theo [quyết định chốt](../gate_decisions.md), Gate C chỉ cho thử nhỏ. Dự án bỏ qua QLoRA v1 và phép so E10.
Silver đã đủ về loại người duyệt cho nghiên cứu theo [kế hoạch](../ai_review_plan.md). Vấn đề còn lại là số lượng và cơ cấu.

[`authorize()`](../../src/training/qlora_v1.py) yêu cầu `gate_c="train_v1"`, `training_allowed=true` và mã băm khớp cấu hình cùng hai tệp dữ liệu.
[Kiểm thử](../../tests/test_qlora_v1.py) thay từng điều kiện để kiểm tra việc từ chối.
Hàm này kiểm tra hồ sơ cho phép. Nó không tự đọc luật hoặc tự quyết định mẫu đã đủ tốt.

## Chạy thử có cập nhật trọng số thật không?

Một phiên máy thuê có thể bị ngắt giữa chừng. **Dry run** là chạy thử quy trình bằng dữ liệu giả.
**Checkpoint** là bản lưu trạng thái để học tiếp. Ngoài adapter, cần giữ trạng thái thuật toán cập nhật và bộ sinh số ngẫu nhiên.

**Ví dụ minh họa.** Dự kiến 12 bước, mất kết nối sau bước 8.
Nếu đã lưu trạng thái bước 8, ta tiếp tục từ bước 9. Chỉ nạp lại nền sẽ làm mất phần đã học.

[`messages()`, `encode()` và `run()`](../../src/training/dry_run_d33.py) tạo bài chép mã hàng giả, che nhãn rồi thực sự cập nhật LoRA.
[Biên bản trên Tesla T4](../dry_run_d33.md) ghi 50 bước, lưu ở bước 25 rồi chạy tiếp từ 26 đến 50 bằng tiến trình khác trên cùng máy ảo.
[Thông số thực chạy](../dry_run_d33.md) là rank 8, alpha 16, batch 1, có 20.185.088 tham số học.
[Phép đo](../dry_run_d33.md) ghi 350 token tính loss, 11.850 token bỏ qua, bộ nhớ cấp phát cao nhất 8.886 MiB và chi phí 0,04 CU.
MiB là đơn vị dung lượng theo hệ nhị phân. CU là *compute unit*, đơn vị tính phí tài nguyên của Colab, dịch vụ chạy mã trên máy thuê.

[Đợt khác trên A100](../pre_d34.md) chạy 50 bước giả với batch 8, đỉnh 20.279 MiB, ghi 0,78 CU gồm phí chờ trước đó.
[`run()` trong chương trình dự kiến](../../src/training/qlora_v1.py) tách `probe` dùng dữ liệu giả và `train` cần quyết định Gate C.
Hai phép thử xác nhận khả năng chạy và khôi phục. Chúng không đo chất lượng pháp lý. [Bài T4 không lưu adapter cuối](../dry_run_d33.md).

## Adapter định tuyến đã học rồi bị bỏ

Bộ định tuyến đọc câu hỏi trước khi thấy luật. Nó dễ bỏ qua dữ kiện chỉ quan trọng khi đọc một ngoại lệ.
Dự án thử dạy mô hình nhận ra cặp câu đủ và thiếu dữ kiện, rồi đo riêng nhóm cần hỏi lại.

**Ví dụ minh họa.** Trong 100 câu có 90 câu đủ dữ kiện. Luôn chọn trả lời có thể đúng 90 lần mà không phát hiện câu thiếu nào.
**AUC** là diện tích dưới đường biểu diễn khả năng phân biệt hai lớp khi đổi ngưỡng.
Có thể đọc nó như xác suất xếp câu thiếu dữ kiện cao hơn câu đủ khi rút ngẫu nhiên một câu mỗi loại, chia đôi điểm khi hòa.

[Quyết định 41 và 42](../gate_decisions.md) ghi đã huấn luyện trên 2.808 câu sau phát hành.
[Trên 144 câu kiểm định](../gate_decisions.md), số hành động đúng tăng từ 96 lên 104.
[Trên phần 84 câu dùng xét thiếu dữ kiện](../ask_back_d45.md), AUC là 0,50, tương đương xếp hạng ngẫu nhiên.
[Chạy tại máy](../ask_back_d45.md), bản cũ hỏi đúng 4/38, bản có adapter chỉ 2/38.

Điểm tổng tăng nhưng mục tiêu chính không đạt. [`ModelRouter.route()`](../../src/rag/model_router.py) hiện kết hợp mô hình gốc với quy tắc.
[`pipeline()`](../../api/engine.py) không nạp adapter này. Kho có [dòng chi phí huấn luyện](../../logs/compute_budget.csv), không thấy tệp trọng số hay chương trình huấn luyện riêng của lần đó.
[`AnswerWriter.gap()`](../../src/rag/answer_writer.py) chuyển việc phát hiện thiếu dữ kiện sang sau khi tìm luật.
[Trên 160 câu mới](../ask_back_d45.md), hỏi đúng tăng từ 5 lên 13/32. Đây là kết quả của bước đọc luật, chưa đo chất lượng lời văn.

## Đọc sổ chi phí

Chi phí có thể phát sinh ngay cả khi mô hình chưa trả lời. Hãy tách hạn mức, dự toán và tiền đã ghi.
**Ví dụ minh họa.** Hạn mức 10 CU, đã ghi 8 CU, dự kiến thêm 3 CU thì tổng dự kiến 11 CU vượt trần.
[`check_planned_run()`](../../src/utils/compute_logger.py) kiểm tra cả trần từng mục và trần chung.
`append_run()` ghi phiên, `summarize_cu_by_stage()` cộng cột `cu_used`. Chương trình không tự dừng máy thuê.

| Khoản | Trần CU | Đã ghi CU kể cả sau phát hành | Nguồn |
|---|---:|---:|---|
| Thử nhỏ | 10 | 1,24 | [Trần](../../configs/settings.py), [sổ](../../logs/compute_budget.csv) |
| Huấn luyện tìm theo nghĩa và xếp lại | 20 mỗi mục | 0 mỗi mục | [Trần](../../configs/settings.py), [sổ](../../logs/compute_budget.csv) |
| QLoRA v1, sau dùng cho hỏi thêm | 45 | 7,95 | [Trần](../../configs/settings.py), [sổ](../../logs/compute_budget.csv) |
| QLoRA v2 dự phòng | 25 | 0 | [Trần](../../configs/settings.py), [sổ](../../logs/compute_budget.csv) |
| Đánh giá và xuất kết quả | 20 | 19,93 | [Trần](../../configs/settings.py), [sổ](../../logs/compute_budget.csv) |
| Dự trữ | 60 | 0,52 | [Trần](../../configs/settings.py), [sổ](../../logs/compute_budget.csv) |

[Báo cáo phát hành](../research_report.md) ghi 21,6 trong 200 CU. Các dòng `D45-post` của [sổ chi phí](../../logs/compute_budget.csv) phát sinh sau mốc đó.
Riêng dòng `router-lora-train1-l4` ghi [0,98 CU](../../logs/compute_budget.csv). Cùng mục chi còn có nhiều lượt chạy mô hình để thử hỏi thêm.
Vì vậy không thể lấy toàn bộ khoản QLoRA làm chi phí huấn luyện adapter.
Câu hỏi liệu tinh chỉnh bộ sinh có giúp hay không vẫn bỏ ngỏ. Một lần chạy thành công về kỹ thuật không trả lời được câu hỏi đó.

## Tự kiểm tra

<details><summary>Vì sao che phần luật khỏi loss mà mô hình vẫn dùng được luật?</summary>

Mô hình vẫn đọc phần luật làm bối cảnh. Mask chỉ loại trách nhiệm dự đoán lại phần ấy khỏi loss.
</details>

<details><summary>LoRA và lượng tử hóa tiết kiệm ở đâu?</summary>

LoRA giảm số tham số phải cập nhật. Lượng tử hóa giảm dung lượng biểu diễn trọng số nền.
</details>

<details><summary>Vì sao chưa được coi đoạn ngoài đáp án là mẫu âm?</summary>

Nó có thể thay thế hoặc bổ trợ căn cứ ban đầu. Gán âm sai sẽ phạt việc tìm đúng đoạn đó.
</details>

<details><summary>Silver được nhận có đủ để khởi chạy học không?</summary>

Chưa. Cần quyết định cho cả tập và mã băm đúng với cấu hình cùng các tệp học, kiểm định.
</details>

<details><summary>Lần học định tuyến để lại bài học gì?</summary>

Đo riêng hành vi muốn sửa. Khi dữ kiện quyết định nằm trong luật, cho mô hình đọc luật trước có thể hữu ích hơn học từ câu hỏi đơn lẻ.
</details>

[Trước · Đánh giá](07-danh-gia.md) | [Tiếp · Hệ thống và vận hành](09-he-thong-va-van-hanh.md)
