# Ngày 30 · Đối chứng Qwen2.5-7B trên Dev

**Quyết định ngày 22/12/2026.** Giữ E6-best, đóng Gate B cho cả hai mô hình truy xuất. Mở Gate C cho thử nghiệm dữ liệu SFT Ngày 31. Chưa cho phép sinh hàng loạt hoặc chạy QLoRA. [Số liệu chi tiết](generator_gate_d30.json) · [Biên bản](gate_decisions.md)

## Kết quả sau khi chấm lại

| Chỉ số | E6-best + Qwen gốc | Oracle + Qwen gốc |
|---|---:|---:|
| Thành công toàn bộ | 51/120 (42,50%) | 62/120 (51,67%) |
| Đúng hành động | 85/120 (70,83%) | 77/120 (64,17%) |
| Đúng nội dung trong số đã trả lời | 55/106 (51,89%) | 75/106 (70,75%) |
| Mã hành động không hợp lệ | 10 | 18 |
| Mã hợp lệ nhưng sai hành động | 25 | 25 |
| Đúng hành động nhưng sai hoặc thiếu nội dung | 34 | 15 |

E6-best thấp hơn Oracle 9,17 điểm phần trăm về tỷ lệ thành công. Khoảng tin cậy 95% từ −21,24 đến +2,59 điểm trên 101 nhóm tình huống còn chứa 0. Riêng độ đúng nội dung trong số đã trả lời chênh −18,87 điểm, khoảng từ −30,28 đến −7,48. Hai nhánh cùng trả lời 106 câu nhưng có thể khác nhau về câu nào được trả lời.

| Nhóm theo truy xuất E6-best | Số câu | E6-best thành công | Oracle thành công |
|---|---:|---:|---:|
| Đủ một bộ mã căn cứ | 69 | 42 | 44 |
| Chỉ tìm được một phần | 20 | 7 | 15 |
| Thiếu toàn bộ | 4 | 1 | 2 |
| Không yêu cầu căn cứ | 27 | 1 | 1 |

Trong 24 câu thiếu căn cứ, Oracle đạt thêm 9 câu tính theo chênh lệch ròng, chiếm 9/11 câu chênh toàn bộ. Cần tiếp tục kiểm tra truy xuất ở nhóm này. Đây là phân tích nhóm sau khi quan sát dữ liệu, không xác định nguyên nhân cho từng câu.

Ngay trong 69 câu tìm đủ mã, E6-best trượt 27 câu gồm 5 mã không hợp lệ, 2 sai hành động và 20 lỗi nội dung dù hành động đúng. Oracle cũng trượt 32/93 câu đã được cấp bộ căn cứ tham chiếu, gồm 16 mã không hợp lệ, 4 sai hành động và 12 lỗi nội dung. Trong 16 mã không hợp lệ có 12 câu đúng nội dung, đáng thử ràng buộc định dạng riêng để đo phần lợi ích có thể đạt được trước khi huấn luyện.

| Hành động kỳ vọng | Số câu | E6-best thành công | Oracle thành công |
|---|---:|---:|---:|
| answer | 91 | 50 | 61 |
| calculate | 2 | 0 | 0 |
| clarify | 13 | 0 | 0 |
| abstain | 5 | 1 | 1 |
| out_of_scope | 6 | 0 | 0 |
| escalate | 3 | 0 | 0 |

## Thiết kế so sánh

Đã khóa [cấu hình truy xuất](../configs/best_retriever_d30.json) trước khi sinh câu trả lời và đối chiếu lại thứ tự đoạn trên đủ 93 câu Dev cần căn cứ. E6-best giữ BM25 whitespace và BGE-M3 gốc, 40 đoạn mỗi nguồn cho từng truy vấn gốc hoặc viết lại. Lọc hiệu lực trước khi xếp hạng, hợp nhất RRF k = 20, dùng BGE reranker gốc cho 25 ứng viên. Từ tối đa 5 đoạn đầu, thêm điều cha và dẫn chiếu một bước, với 1.200 token cho mỗi phần.

| Nhánh | Quyết định | Căn cứ |
|---|---|---|
| E6-best | Chọn làm mốc cho các lần so sánh tiếp theo | [Thử nghiệm 25 và 40 ứng viên](reranker_gate_d29.md) |
| E7 | Không chạy | [Gate B dense đóng](dense_gate_d28.md), chưa có mô hình dense đã tinh chỉnh |
| E8 | Không chạy | [Gate B reranker đóng](reranker_gate_d29.md), chưa có reranker đã tinh chỉnh |
| E9 | Không chạy | Không có hai mô hình đã tinh chỉnh để kết hợp |

**Hai nhánh sinh mới** dùng cùng câu hỏi, ngày hỏi, lời nhắc hệ thống, mô hình và giới hạn token. Với E6-best, dựng trích đoạn từ danh sách đã khóa và kiểm tra lại với manifest Ngày 25. Với Oracle, dựng lại từ corpus theo bộ căn cứ tham chiếu ngắn nhất và các phiên bản hỗ trợ, phá hòa theo mã, kiểm tra hiệu lực và so với đầu vào Ngày 19. Oracle dùng nhãn nội bộ chưa được chuyên gia xác nhận nên không phải trần chất lượng đã được chứng minh.

Trong 120 câu có 93 câu nhận hai ngữ cảnh khác nhau và 27 câu có cùng đầu vào rỗng căn cứ. Chạy một lần cho mỗi đầu vào giống hệt trong cùng câu, tổng cộng 213 lần sinh cho 240 lượt chấm. Không đếm đôi token hoặc chi phí cho 27 phản hồi dùng chung. Trình sinh xáo thứ tự với seed 20261217. Không đưa đáp án, mã hành động kỳ vọng hoặc ngày áp dụng gán nhãn vào prompt.

Đây là thí nghiệm kiểm soát trên Dev. Chọn câu cần căn cứ và ngày lọc bằng nhãn Dev như Ngày 25. Không đo router, calculator, verifier hoặc các bước xử lý ngoài mô hình của ứng dụng. Độ đầy đủ theo mã phiên bản chưa bảo đảm đủ nội dung từng phần của điều khoản. Blind và Release chỉ được kiểm tra dưới dạng byte. Không lấy câu Dev làm dữ liệu huấn luyện.

## Cách chấm và kiểm soát sai lệch

Dùng [quy ước Ngày 19](evaluation_report.md). Thành công toàn bộ cần đúng mã hành động, đủ nội dung và không bị cắt. Mẫu số của độ đúng câu trả lời là số lượt thực sự đưa ra câu trả lời, bao gồm cả trường hợp trả lời khi lẽ ra phải dừng. Độ chính xác hành động tính riêng trên 120 câu. Khoảng tin cậy 95% cho hiệu E6-best trừ Oracle lấy từ 10.000 lượt bootstrap ghép cặp theo nhóm tình huống, seed 20261217.

Có 4 câu ở bản so sánh trước có cùng đầu ra giữa hai nhánh nhưng khác mã chấm. Đưa những câu này, toàn bộ câu không cần căn cứ và đầu ra thay đổi vào hàng chờ chấm lại, ẩn tên nhánh và mã câu. Ở lượt sơ bộ, chỉ kế thừa điểm AI khi đầu vào, văn bản trả lời, trạng thái cắt và mã câu khớp với bản đã kiểm tra của cùng nhánh. Mỗi phiếu mới gắn với bản ghi Dev, mã băm đầu vào và đầu ra. Kiểm tra kết quả hai nhánh giống nhau với mọi đầu vào dùng chung.

Lượt sơ bộ chấm mới 98 phản hồi và kế thừa 115 phiếu, đạt 58/120 với E6-best và 61/120 với Oracle. Do nhận thấy cách chấm chưa nhất quán giữa các đợt, đã ẩn nhánh và chấm lại cả 115 phản hồi còn lại, không hiển thị nhãn cũ trong hàng chờ. Có 12 phiếu đổi loại, gồm cả thay đổi giữa hai loại lỗi. Số liệu chính dùng toàn bộ 213 phiếu Ngày 30 trên đúng các đầu ra cũ của lượt sơ bộ. Cả 31 cặp cùng câu và cùng đầu ra đều được chấm nhất quán.

Điểm nội dung dựa vào câu hỏi và đáp án tham chiếu. Thiếu điều kiện cần thiết tính là thiếu ý, kết luận hoặc cách tính sai tính là lỗi dù con số cuối trùng. Mã hành động được phân tích riêng. Mức 67/120 của E6-best Ngày 25 sử dụng lần sinh và bộ phiếu khác. Chỉ 69/120 đầu ra E6-best khớp lần trước. Chưa thể kết luận mô hình suy giảm từ hai điểm này.

Không có người thẩm định độc lập. Đây là điểm AI trên Dev từng được dùng để chọn cấu hình. Không suy rộng sang kết quả pháp lý, độ trung thực của từng trích dẫn hoặc chất lượng trên bộ kiểm tra cuối.

## Tài nguyên và cách kiểm tra lại

Chạy trên RTX 3050 Laptop để giữ cùng bản Qwen2.5-7B-Instruct GGUF Q4_K_M với Ngày 25. Dùng llama.cpp b13548 Vulkan1, 18 lớp trên GPU, KV q8_0, nhiệt độ 0, tối đa 6 yêu cầu đồng thời. Mỗi yêu cầu có cửa sổ 4.096 token và giới hạn sinh 192 token. Prompt dài nhất 3.218 token. Không lượt nào vượt cửa sổ hoặc bị cắt.

Một phiên chạy 1.018,45 giây với 247.194 token vào, 11.547 token ra, trung bình 11,34 token ra/giây cho toàn phiên. Đỉnh bộ nhớ toàn thiết bị đo được 3.689 MiB. Nhật ký chỉ tính một lần cho cả hai nhánh. Không sử dụng Kaggle hoặc Colab. Số dư 199,73 CU chuyển từ sổ trước, chưa đối soát trực tuyến.

Cần snapshot Dev, corpus và chỉ mục cục bộ, công cụ Ngày 10, kết quả Ngày 19, 23, 25 và lần chuẩn hóa sau audit, cùng các tệp riêng trong `outputs/day30`. Kiểm tra lại từ gốc dự án bằng PowerShell trong một phiên riêng.

```powershell
$env:PYTHONPATH = "outputs/day10/vendor"
$env:OPENBLAS_NUM_THREADS = "1"
$python = ".\.venv\Scripts\python.exe"
& $python -X utf8 -m src.utils.generator_gate_d30 replay
if ($LASTEXITCODE) { throw "Retrieval mismatch" }
& $python -X utf8 -m src.utils.generator_gate_d30 final | Out-Null
if ($LASTEXITCODE) { throw "Evaluation mismatch" }
Get-FileHash outputs/day30/final.json, docs/generator_gate_d30.json
```

Để tái lập trên một thư mục kết quả mới, dùng cùng module với các bước sau. Không ghi đè phiên đã khóa. Cần có mô hình và runtime của Ngày 25 nếu sinh mới.

1. Chạy `replay` để đối chiếu bảng xếp hạng rồi `generate` để sinh và khóa các đầu ra.
2. Xem `queue` và chấm từng phản hồi bằng `mark --key <hash> --mark <mã>` theo quy ước Ngày 19. Chạy `report` để lưu số liệu sơ bộ.
3. Xem `second` và dùng `second --key <hash> --mark <mã>` để chấm mới toàn bộ phần từng được kế thừa. Chạy `final` để kiểm tra cả hai lượt và tính kết quả. Dùng kết quả này cho Gate C.

Chỉ công bố số liệu tổng hợp. Giữ câu hỏi, đáp án, văn bản sinh và phiếu chi tiết tại máy. Việc phát lại với cùng dữ liệu đã khóa kiểm tra được kết quả chấm. Một lần sinh mới hoặc một người chấm khác có thể cho kết quả khác.
