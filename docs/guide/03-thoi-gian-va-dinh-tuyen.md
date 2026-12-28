# Chọn ngày áp dụng và hướng xử lý câu hỏi

Bạn sẽ phân biệt ngày hỏi, ngày xảy ra sự việc và ngày dùng để tìm luật.
Bạn sẽ biết cách hệ thống xử lý khoảng thời gian, hồ sơ chuyển tiếp và câu hỏi thiếu dữ kiện.
Bạn cũng sẽ lần được quyết định của bộ định tuyến từ câu gõ không dấu đến lượt bổ sung thông tin.

## Tách ba loại ngày

Một người có thể hỏi hôm nay về việc đã xảy ra từ năm trước.
Có khi quy tắc chuyển tiếp còn yêu cầu xét hồ sơ ở một ngày khác.
Nếu chỉ giữ một ngày, ta không thể biết vì sao máy chọn bản luật cũ hay vì sao nó báo nguồn quá hạn.

| Trường | Câu hỏi cần trả lời | Công dụng |
|---|---|---|
| `query_date` | Người dùng hỏi hôm nào? | Hiểu “hôm qua”, kiểm tra lần xác minh nguồn |
| `event_date` | Sự việc xảy ra hôm nào? | Ghi sự kiện người dùng thuật lại |
| `applicable_date` | Cần đọc luật ở mốc nào? | Chọn phiên bản để tìm và kiểm tra căn cứ |

Trong [`test_no_event_default_and_confirmed_override`](../../tests/test_temporal_resolution.py), ngày hỏi là **21/12/2026**, ngày sự kiện **31/12/2025**, ngày áp dụng do bên gọi xác nhận **01/01/2026**.
Hệ thống giữ cả ba.
Đây là dữ liệu kiểm thử cách truyền ngày. Kiểm thử không kết luận mọi hồ sơ cuối năm đều dùng luật năm sau.

[`temporal.resolve`](../../src/rag/temporal.py) nhận câu và các trường ngày do bên gọi truyền.
Sau khi kiểm ngày và mâu thuẫn, với một sự kiện đơn lẻ, hàm ưu tiên ngày áp dụng đã xác nhận, sau đó đến ngày sự kiện.
Nếu không có dấu hiệu thời gian cần làm rõ, hàm dùng ngày hỏi.
Quyền cung cấp `applicable_date` thuộc bên gọi đáng tin cậy. Hàm không chứng minh cơ sở pháp lý để bên gọi chọn ngày đó.

### Đọc ngày trong câu

Ký hiệu văn bản có số năm, nhưng đó thường là năm của văn bản.
Máy che số hiệu trước khi tìm ngày, đổi cách viết tương đối thành ngày lịch rồi mới xét mốc nào có nghĩa.

| Câu trong [kiểm thử thời gian](../../tests/test_temporal_resolution.py) | Kết quả của nhánh quy tắc |
|---|---|
| [“Lương hôm qua” khi hỏi 21/12/2026](../../tests/test_temporal_resolution.py) | Ngày sự kiện 20/12/2026 |
| [“BHTN theo 74/2025/QH15”](../../tests/test_temporal_resolution.py) | Không có ngày sự kiện, dùng ngày hỏi |
| [“BHTN 31/12/2025 hoặc 01/01/2026”](../../tests/test_temporal_resolution.py) | Hỏi lại vì có nhiều khả năng |
| [“BHXH 29/02/2025”](../../tests/test_temporal_resolution.py) | Hỏi lại vì ngày không tồn tại |

BHTN là bảo hiểm thất nghiệp. BHXH là bảo hiểm xã hội.
[`calendar_day`](../../src/rag/temporal.py) đổi “hôm qua”, “hôm kia”, “ngày mai” theo ngày hỏi.
[`test_ambiguous_or_invalid_does_not_default_to_today`](../../tests/test_temporal_resolution.py) còn kiểm tra không được tìm khi ngày chưa rõ.
Câu có ngày ký hợp đồng và ngày nghỉ việc vẫn khó. Hai ngày hợp lệ chưa nói ngày nào quyết định.

## Lọc đúng bản trước khi xếp hạng

**Temporal filter** là bộ lọc theo thời gian.
Nó loại phiên bản chưa bắt đầu hoặc đã dừng trước khi các đoạn tranh vị trí trong danh sách tìm được.
Nếu lọc quá muộn, các bản hết hiệu lực có thể chiếm hết chỗ của bản đúng.

**Ví dụ minh họa.** Kho có A từ 01/01/2024 đến trước 01/07/2025 và B từ 01/07/2025 chưa ghi ngày dừng.

| Ngày cần xét trong ví dụ | A | B |
|---|---|---|
| 30/06/2025 | Giữ | Loại vì chưa bắt đầu |
| 01/07/2025 | Loại vì chạm cận cuối | Giữ |
| Cả khoảng 30/06/2025 đến 01/07/2025 | Không phủ hết | Không phủ hết |

Ngày đầu của phiên bản được tính. Ngày `valid_to` bị loại.
Khoảng sự kiện lại tính cả ngày đầu lẫn ngày cuối.
Muốn dùng một phiên bản xuyên suốt khoảng, phải thỏa `start <= first <= last < stop`.

[`Decision.filters` và `retrieve`](../../src/rag/query_router.py) chuyển ngày và cận cuối sang kho. Bộ lọc chủ đề chỉ được thêm khi có chủ đề bị loại.
[`bm25.search`](../../src/rag/bm25.py) tìm theo chữ và [`dense.search`](../../src/rag/dense.py) tìm theo nghĩa đều xét thời gian.
[`VectorStore.search`](../../src/rag/vector_store.py) kiểm lại từng kết quả theo [`corrected_interval`](../../src/ingestion/amendments.py), hàm điều chỉnh ngày theo sửa đổi cấp điều khoản.
Nếu chỉ mục trả một đoạn ngoài khoảng, mã báo lỗi thay vì lặng lẽ dùng nó.

Trong [thí nghiệm bật và tắt bộ lọc](../ablation_d23.md), số đoạn đúng thời gian tăng từ **815 lên 930 trong 930**.
Số câu đủ mọi căn cứ chỉ tăng từ [55 lên 56 trong 93](../research_report.md).
Lọc đúng thời điểm vẫn để lọt đoạn sai đối tượng, sai chế độ hoặc thiếu ngoại lệ.

### Khi sự việc kéo dài qua ngày đổi luật

Người dùng có thể yêu cầu tính hoặc đối chiếu cho cả một khoảng.
Lấy luật ngày đầu cho toàn bộ khoảng dễ bỏ qua ngày đổi giữa chừng.

**Ví dụ minh họa.** Sự việc kéo dài từ 30/12/2025 đến 02/01/2026 và có mốc đổi 01/01/2026.
Khoảng đầu gồm 30 và 31/12/2025. Khoảng sau gồm 01 và 02/01/2026.
Hai khoảng nối tiếp, không đếm trùng ngày đổi.

[`periods`](../../src/rag/temporal.py) chọn mốc lớn hơn đầu khoảng và không muộn hơn cuối khoảng.
Mỗi phần cũ kết thúc ngay trước mốc mới.
[`VectorStore.__init__`](../../src/rag/vector_store.py) tập hợp ngày thay đổi từ các đoạn và các mốc sửa đổi.
[`QueryRouter.route`](../../src/rag/query_router.py) còn thêm các mốc trong danh mục văn bản.

Khi có nhiều phần, `resolve` ghi `multiple_effective_periods` và để trống ngày áp dụng.
Nhánh quy tắc hỏi chọn kỳ nếu khoảng được đọc từ câu.
Nếu bên gọi đã truyền `facts.event_start` cho khoảng cắt qua mốc, nhánh này trả `abstain`.
Máy chưa tự giải từng kỳ rồi cộng. Một mốc thay đổi của chủ đề khác cũng có thể làm khoảng bị tách vì tập mốc được gom chung.

## Có văn bản chưa chắc đã đủ phạm vi

**Coverage** là phạm vi dữ liệu dự án cam kết hỗ trợ theo chủ đề và thời gian.
Ngày bắt đầu hỗ trợ có thể muộn hơn ngày hiệu lực của một văn bản liên quan.

Theo [ghi chú về tiền lương](../../configs/legal_manifest.yaml), quy định chung có từ **01/01/2021** nhưng chuỗi mức lương tối thiểu vùng mà dự án chọn bắt đầu **01/07/2024**.
Câu hỏi tiền lương trước mốc hỗ trợ có thể bị dừng dù đã có Bộ luật Lao động trong kho.

| Chủ đề | Ngày bắt đầu hỗ trợ theo [danh mục](../../configs/legal_manifest.yaml) |
|---|---|
| Hợp đồng và thử việc | [01/01/2021](../../configs/legal_manifest.yaml) |
| Lương, lương tối thiểu vùng và làm thêm | [01/07/2024](../../configs/legal_manifest.yaml) |
| Thời giờ làm việc và nghỉ | [01/01/2021](../../configs/legal_manifest.yaml) |
| Chấm dứt, kỷ luật và trợ cấp thôi việc | [01/01/2021](../../configs/legal_manifest.yaml) |
| Bảo hiểm xã hội | [01/07/2025](../../configs/legal_manifest.yaml) |
| Việc làm và bảo hiểm thất nghiệp | [01/01/2015](../../configs/legal_manifest.yaml) |

[`coverage`](../../src/rag/temporal.py) kiểm từng chủ đề ở ngày áp dụng và cả ngày cuối nếu có.
[`TopicCoverage.check_date`](../../src/ingestion/manifest.py) tính cả cận cuối hỗ trợ khi danh mục quy định cận này.
[`QueryRouter.route`](../../src/rag/query_router.py) có thể tách phần được hỗ trợ, yêu cầu tách câu hoặc dừng.
[`Baseline.scope_note`](../../src/rag/baseline.py) ghi rõ phần bị loại để người dùng biết giới hạn của câu trả lời.

BHTN có lịch sử dài nhưng [ghi chú danh mục](../../configs/legal_manifest.yaml) giới hạn giai đoạn **2015–2025** ở căn cứ trực tiếp của luật cũ.
[Báo cáo cập nhật](../update_d9.md) ghi đã có chỉ mục đối chiếu nghị định lịch sử nhưng chưa bật tìm trong kho chính.
Có dữ liệu tham khảo và có căn cứ được phép dùng là hai việc khác nhau.

### Kiểm tra độ mới của nguồn

Dùng đúng luật cũ vẫn cần biết người quản lý vừa kiểm tra nguồn hay đã bỏ lâu.
[Danh mục](../../configs/legal_manifest.yaml) đặt `stale_after_days` bằng **30 ngày**.

**Ví dụ minh họa.** Với ngưỡng trên, nguồn vừa kiểm đúng 30 ngày trước còn qua điều kiện tuổi nguồn.
Sang ngày thứ 31, nguồn quá hạn kể cả khi người dùng hỏi việc của năm cũ.

[`LegalDocumentSpec.is_stale`](../../src/ingestion/manifest.py) dùng ngày hỏi, trả về đúng nếu thiếu ngày xác minh, ngày đó ở tương lai so với ngày hỏi hoặc tuổi vượt ngưỡng.
[`selection_candidates`](../../src/rag/baseline.py) còn đối chiếu ngày xác minh ghi trên đoạn với danh mục.
Ngày kiểm tra gần đây không bảo đảm đã phát hiện mọi sửa đổi.

## Quy định chuyển tiếp

Khi luật đổi, hồ sơ nộp trước mốc có thể còn chờ giải quyết tại mốc.
Ngày nộp và trạng thái hồ sơ là các dữ kiện độc lập.
Không thể suy ngược tình trạng tại ngày đổi chỉ vì hôm nay người dùng chưa nhận được kết quả.

**Ví dụ minh họa.** Hai người cùng nộp ngày 28/12/2025.
Một hồ sơ đã xong ngày 30/12/2025, hồ sơ kia vẫn chờ đến 02/01/2026.
Tại mốc **01/01/2026** mà [`decide`](../../src/rag/transitions.py) lấy từ [`END`](../../src/ingestion/amendments.py), chỉ hồ sơ sau thỏa điều kiện còn chờ trong ví dụ.

[`Case` và `decide`](../../src/rag/transitions.py) nhận loại sự việc, ngày bắt đầu và các dữ kiện tùy loại.
Với `unemployment_claim`, tức hồ sơ trợ cấp thất nghiệp, hàm xét ngày nộp trước mốc và ngày đang xét từ mốc trở đi.

| `pending_at_change` | Kết quả khi đã qua kiểm tra ngày |
|---|---|
| `None`, chưa xác nhận | Hỏi trạng thái tại mốc |
| `False`, đã xong | Ghi `transition_condition_not_met` |
| `True`, còn chờ | Chọn nhóm `pending_unemployment` và `worker_support`, lưu ngày tham chiếu |

[`rule_rows`](../../src/rag/transitions.py) so các đoạn với [sổ quy định chuyển tiếp](../transition_rules_d21.csv), kiểm đủ bộ, đúng chữ, nguồn và ngày.
[`Baseline._execute`](../../src/rag/baseline.py) chỉ trả nguyên văn trong nhánh hồ sơ có cấu trúc khi người dùng yêu cầu đọc rõ ràng.
Nếu người hỏi muốn kết luận quyền lợi cá nhân, mã có thể dừng và lưu các trích dẫn để đối chiếu.
`reference_date` là ngày tham chiếu của hướng dẫn, không tự thay ngày áp dụng của mọi đoạn.

Câu hỏi chung có chữ “chuyển tiếp” đi theo nhánh khác.
[`_transition_review`](../../src/rag/baseline.py) phân biệt quy định chuyển tiếp với công ty tiếp tục điều chuyển công việc.
Có mô hình viết thì câu hỏi chung có thể nhận giải thích kèm cảnh báo. Không có mô hình viết, đường này thường dừng nếu không yêu cầu trích cụ thể.
[Nhật ký sau phát hành](../ask_back_d45.md) ghi chưa đo tác động của thay đổi này.
Phần mô tả đầu [`baseline.py`](../../src/rag/baseline.py) vẫn nói đường chuyển tiếp không dùng lời viết. [`test_transition_rule_is_written_with_a_warning_or_declined`](../../tests/test_answer_writer.py) kiểm cả khả năng trả lời bằng lời viết kèm cảnh báo.

## Bộ định tuyến chọn hành động như thế nào?

**Router** là bộ chọn hướng xử lý. **Action** là mã hành động mà nó đề xuất.
Tách bước này giúp tránh tìm luật cho yêu cầu đọc giấy riêng hoặc phán xử ai nói thật.

**Ví dụ minh họa.** “Tôi nghỉ cần báo trước bao lâu?” và “Hợp đồng 12 tháng của tôi ghi mức thưởng bao nhiêu?” đều nhắc quan hệ lao động.
Câu đầu có thể cần biết loại hợp đồng. Câu sau cần đọc thỏa thuận cụ thể dù đã biết thời hạn 12 tháng.

[`QueryRouter.route`](../../src/rag/query_router.py) tạo một `Decision`, tức bản ghi quyết định.
Hàm chuẩn hóa câu, nhận chủ đề, loại phần bị phủ định, tìm dấu hiệu ngoài phạm vi, tra đích danh, tranh chấp và thời gian.
[`Facts`](../../src/rag/query_router.py) giữ dữ kiện đã đặt tên và kiểm kiểu.

| Hành động | Dấu hiệu điển hình | Việc còn phải làm |
|---|---|---|
| `answer` | Hỏi quy tắc chung | Tìm và kiểm nguồn |
| `calculate` | Cần kết quả số và đã đủ dữ kiện | Chạy công thức và kiểm căn cứ |
| `clarify` | Thiếu loại hợp đồng hoặc ngày chưa rõ | Nêu đúng trường cần bổ sung |
| `abstain` | Nguồn không bao phủ hoặc đáp án nằm trong giấy riêng | Nêu giới hạn |
| `out_of_scope` | Hỏi riêng về hộ chiếu | Nói rõ ngoài phạm vi |
| `escalate` | Yêu cầu phân xử chứng cứ mâu thuẫn | Đề nghị người có chuyên môn xem hồ sơ |

Trong [`Decision.retrieve`](../../src/rag/query_router.py), không thể tìm nếu thiếu ngày hoặc không còn yêu cầu tìm căn cứ.
`needs_evidence` báo còn phải kiểm nguồn. Ý định `answer` lúc đầu vẫn có thể thành `abstain` ở cuối.
Bộ quy tắc dễ theo dấu nhưng khó liệt kê mọi cách nói tự nhiên.

## Mô hình đọc câu, mã chọn hành động

[Qwen2.5-7B](../../configs/release_manifest.json) là mô hình ngôn ngữ chạy cục bộ, tức trên máy phục vụ câu hỏi.
Thay vì yêu cầu mô hình tự soạn quyết định dài, chương trình chia việc đọc thành những câu hỏi hẹp.
**Grammar** là tập quy tắc giới hạn dạng chữ mô hình được phép trả.

[`test_third_call_reads_only_questions_about_a_paper`](../../tests/test_model_router.py) giả lập **2 lần gọi** cho câu hỏi tỷ lệ lương thử việc và **3 lần** cho câu hỏi tuyến xe theo danh sách công ty.
Đó là số lần gọi trong kiểm thử định tuyến. Khôi phục dấu hoặc đọc số có thể gọi thêm.

### Đọc các trường, rồi kiểm nhu cầu

[`ModelRouter.route`](../../src/rag/model_router.py) chạy quy tắc trước.
Nếu đã có kết quả kiểm căn cứ, tra đích danh hoặc có dữ kiện chuyển tiếp, hàm giữ quyết định quy tắc.
Các trường hợp còn lại đi qua `_ask`, có thể dùng lại kết quả cho cùng câu và ngày.

| Lượt đọc | Đầu ra và cách dùng |
|---|---|
| **Slots**, các ô mô tả câu | [`router_slots.render`](../../src/rag/router_slots.py) yêu cầu phạm vi, chủ đề, thời điểm, loại yêu cầu và thông tin thiếu |
| **Checklist**, danh sách nhu cầu có sẵn | [`router_checklist.render`](../../src/rag/router_checklist.py) yêu cầu chọn mục gần nhất. `absent` dò các dữ kiện mà mục đó đòi hỏi |
| **Private papers**, giấy tờ riêng | [`router_private.render`](../../src/rag/router_private.py) yêu cầu chọn `luat` hoặc `giay_to` khi câu đủ dấu hiệu |

Mẫu đầu ra trong [kiểm thử mô hình](../../tests/test_model_router.py) là `lao_dong|contract_probation|hien_tai|quy_dinh|khong`.
Đọc từ trái qua là trong phạm vi lao động, hợp đồng và thử việc, hiện tại, hỏi quy định, mô hình không báo thiếu.
[`_slots`](../../src/rag/model_router.py) kiểm lại cấu trúc và ngày lịch dù đã có grammar.
[`router_checklist.route`](../../src/rag/router_checklist.py) bỏ lời tự khai thiếu ở ô cuối khi xét thời gian.
Mục `bao_truoc` gắn với `contract_type`. Mã dò loại hợp đồng trong câu và xét cả dữ kiện đã có từ lượt trước.

**Token** là đơn vị chữ mà mô hình đọc hoặc sinh, có thể chỉ là một phần từ.
[Giới hạn trong `model_router.py`](../../src/rag/model_router.py) lần lượt là **192**, **24** và **4 token** cho các lượt trên.
Nếu đọc các ô hoặc mục nhu cầu thất bại, `_ask` trả `None` để dùng quy tắc.
Nếu riêng lượt giấy tờ hỏng, `_private` trả `False`. Vì vậy vẫn có nguy cơ đưa giấy riêng sang nhánh trả lời.

### Đối chiếu lời mô hình với câu gốc

Nếu thấy “hợp đồng”, máy dễ kết luận luôn rằng phải có giấy riêng.
Nhưng hỏi hợp đồng bắt buộc ghi gì khác với hỏi hợp đồng của mình đã ghi gì.
[`_reconcile` và `_names_paper`](../../src/rag/model_router.py) kiểm lại dấu hiệu trong câu.
Mã còn tránh gọi kiểm giấy riêng cho trường hợp đã nhận ra phép tính có số, ngoài lĩnh vực hoặc phân xử.

[`_stated_day`](../../src/rag/model_router.py) ưu tiên ngày sự kiện rõ và cố loại ngày nền như ngày sinh hoặc ngày vào làm.
Ngày do bên gọi truyền có ưu tiên cao hơn suy đoán của mô hình.
[`grounded`](../../src/rag/router_slots.py) loại năm do mô hình đưa ra mà không thấy trong câu sau khi bỏ tên luật.

**Ví dụ minh họa.** Nếu chỉ biết tháng 04/2025 đã qua và trong tháng không có mốc đổi được xét, nhánh mô hình có thể lấy 01/04/2025.
Nếu có mốc 15/04/2025, lấy ngày đầu có thể chọn nhầm nên hàm trả về chưa xác định.
[`applicable`](../../src/rag/router_slots.py) dùng ngày hỏi nếu kỳ chứa hôm nay. `decide` lấy mốc từ danh mục văn bản.
Nhánh [`temporal.resolve`](../../src/rag/temporal.py) thận trọng hơn với tháng thiếu ngày. Hai đường không luôn cho cùng kết quả.

[Báo cáo định tuyến](../router_d35.md) ghi số hành động đúng tăng từ **79 lên 96 trên 144 câu mới**.
Nhóm giấy riêng tăng từ [7 lên 22 trong 30](../router_d35.md), còn nhóm thiếu dữ kiện vẫn [5 trong 38](../router_d35.md).
Đây là kết quả của lần thay đổi định tuyến đó. Bước hỏi lại sau khi đọc luật được đo riêng ở [chương trả lời](05-tra-loi-va-kiem-chung.md).

## Khôi phục dấu trước khi định tuyến

“nghi” có thể là “nghỉ” hoặc “nghĩ”. Mất dấu có thể làm mất cả tín hiệu chủ đề.
Hệ thống thử cách viết thường gặp trong ngữ cảnh rồi cho mô hình chọn giữa những cách viết phù hợp.

**Ví dụ minh họa.** Nếu trong 10 cụm cùng ngữ cảnh có 9 lần “xin nghỉ phép” và 1 lần “xin nghĩ phép”, bản nháp sẽ có lý do ưu tiên “nghỉ”.
Đây là minh họa trực giác. Mã thật còn kết hợp tần suất của từ riêng và các cụm ngắn hơn.

[`missing`](../../src/rag/accents.py) bỏ qua ký hiệu tiền rồi kiểm câu hoàn toàn không dấu và có ít nhất **4 cụm chữ Latin**, mỗi cụm từ **2 chữ cái**.
[`Accents.draft`](../../src/rag/accents.py) học tần suất từ kho luật và [các câu mẫu](../../configs/accent_samples.txt).
Hàm xét cụm từ liên tiếp, giữ tối đa [60 đường viết ở mỗi bước](../../src/rag/accents.py).
`grammar` giới hạn biến thể theo từng từ. `restore` dùng bản nháp nếu bỏ dấu câu mô hình trả mà không khớp câu đầu vào.
Câu dài quá [600 ký tự](../../src/rag/accents.py) được bỏ qua.

[`Baseline._marked`](../../src/rag/baseline.py) chỉ chạy khi có mô hình đọc. `_execute` ghi lại cách hiểu nếu câu đã đổi.
Câu trộn có dấu và không dấu có thể bị bỏ qua. Khớp chữ sau khi bỏ dấu cũng chưa chứng minh hiểu đúng nghĩa.

## Giữ sự kiện qua nhiều lượt

**Session** là phiên hội thoại riêng của người dùng. **State** là trạng thái có cấu trúc lưu điều đang hỏi, dữ kiện và chỗ còn thiếu.
**Follow-up** là lượt nói tiếp, chẳng hạn “không xác định thời hạn”.
Đứng riêng, cụm này không cho biết người dùng đang hỏi gì.

[`test_answer_contract_preserves_absolute_date_and_conditions`](../../tests/test_conversation.py) dựng một chuỗi hội thoại giả.

| Lượt trong [kiểm thử](../../tests/test_conversation.py) | Điều phải giữ hoặc đổi |
|---|---|
| Hỏi nghỉ ngang hôm qua, làm 2 năm 3 tháng, lương 10 triệu | Lưu 27 tháng và hỏi loại hợp đồng |
| Hôm sau bổ sung hợp đồng không xác định thời hạn | Vẫn xét ngày 20/12/2026, không tính lại “hôm qua” |
| Sửa lương thành 12,5 triệu | Lưu 12.500.000 và giữ dữ kiện khác |
| Yêu cầu tính lại | Câu dùng để tìm không được còn mức 10 triệu |

[`_advance`](../../src/rag/conversation.py) xét quan hệ với câu trước, đọc phần bổ sung rồi ghép thay đổi.
Nếu đổi chủ đề, hàm bắt đầu từ trạng thái mới.
Nếu hai con số mâu thuẫn mà chưa rõ là sửa, [`test_unconfirmed_conflict_blocks_retrieval_until_resolved`](../../tests/test_conversation.py) yêu cầu chặn tìm và hỏi lại.
[`Baseline.run_turn`](../../src/rag/baseline.py) gửi quyết định đi xử lý rồi cập nhật thông tin còn thiếu qua `finish`.

**Revision** là số phiên bản trạng thái. [`Conversations.turn` và `finish`](../../src/rag/conversation.py) ngăn kết quả đến muộn gắn vào câu mới.
Mặc định lớp này cho [512 phiên và thời gian chờ 1.800 giây](../../src/rag/conversation.py).
Dữ liệu nằm trong bộ nhớ của tiến trình. Hết phiên thì không thể dựa vào câu cũ.
Việc nhận ra người dùng đang sửa hay chuyển chuyện vẫn phụ thuộc cách họ viết.

## Tự kiểm tra

<details><summary>Người dùng hỏi hôm qua rồi bổ sung vào hôm sau. Vì sao cần giữ ngày tuyệt đối?</summary>

Nếu đọc lại “hôm qua” theo ngày của lượt mới, sự kiện sẽ bị dịch sang ngày khác và có thể đổi phiên bản luật.
</details>

<details><summary>Ngày cuối của sự kiện và `valid_to` khác nhau ở đâu?</summary>

Sự kiện tính cả ngày cuối. Phiên bản dừng ngay khi chạm `valid_to`.
</details>

<details><summary>Biết ngày nộp hồ sơ trước mốc đổi đã đủ để áp dụng quy định chuyển tiếp chưa?</summary>

Chưa. Với hồ sơ trợ cấp thất nghiệp, [`decide`](../../src/rag/transitions.py) còn cần xác nhận trạng thái tại mốc đổi.
</details>

<details><summary>Nếu mô hình báo không thiếu gì nhưng câu hỏi báo trước thiếu loại hợp đồng thì sao?</summary>

[`absent`](../../src/rag/router_checklist.py) vẫn kiểm các trường của nhu cầu đã chọn. Nếu trường cần thiết chưa có trong câu hay trạng thái, hệ thống có thể hỏi lại.
</details>

<details><summary>Vì sao cùng nhắc nội quy nhưng có câu trả lời được, có câu phải dừng?</summary>

Có thể tra luật về giới hạn của nội quy. Muốn biết nội quy cụ thể ghi gì thì phải có chính tài liệu đó.
</details>

[Trước · Dữ liệu luật](02-du-lieu-luat.md) | [Tiếp · Tìm kiếm](04-tim-kiem.md)
