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
Với một sự kiện đơn lẻ, sau khi kiểm tra tính hợp lệ của ngày, hàm ưu tiên `applicable_date` do bên gọi xác nhận, rồi mới đến `event_date`.
Nếu không có ngày nào và hàm không nhận ra dấu hiệu thời gian cần làm rõ, nó dùng ngày hỏi.
Mã giả định bên gọi có thẩm quyền xác định ngày áp dụng. Khi đã có `applicable_date`, hàm không đối chiếu mọi mâu thuẫn giữa ngày sự kiện được truyền vào và ngày trong câu.

### Đọc ngày trong câu

Ký hiệu văn bản có số năm, nhưng đó thường là năm của văn bản.
Máy che số hiệu khớp mẫu trước khi tìm ngày. Nó đổi các cụm như “hôm qua” thành ngày lịch. Trong bảng, BHTN là bảo hiểm thất nghiệp và BHXH là bảo hiểm xã hội.

| Câu trong [`test_temporal_resolution.py`](../../tests/test_temporal_resolution.py) | Kết quả của nhánh quy tắc |
|---|---|
| “Lương hôm qua” khi hỏi 21/12/2026 | Ngày sự kiện 20/12/2026 |
| “BHTN theo 74/2025/QH15” | Không có ngày sự kiện, dùng ngày hỏi |
| “BHTN 31/12/2025 hoặc 01/01/2026” | Hỏi lại vì có nhiều khả năng |
| “BHXH 29/02/2025” | Hỏi lại vì ngày không tồn tại |

Năm 2025 không nhuận nên tháng 2 chỉ có 28 ngày.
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

[`Decision.retrieve`](../../src/rag/query_router.py) truyền ngày áp dụng cho kho. [`Decision.filters`](../../src/rag/query_router.py) thêm ngày cuối nếu có và chỉ thêm bộ lọc chủ đề khi đã loại bớt chủ đề.
[`bm25.search`](../../src/rag/bm25.py) tìm theo chữ và [`dense.search`](../../src/rag/dense.py) tìm theo nghĩa đều xét thời gian.
[`VectorStore.search`](../../src/rag/vector_store.py) kiểm lại từng kết quả theo [`corrected_interval`](../../src/ingestion/amendments.py), hàm điều chỉnh ngày theo sửa đổi cấp điều khoản.
Nếu chỉ mục trả một đoạn ngoài khoảng, mã báo lỗi thay vì lặng lẽ dùng nó.

Thí nghiệm E6a trên tập phát triển (Dev) trong [`ablation_d23.md`](../ablation_d23.md) dùng ngày đã gán nhãn. Mỗi câu lấy 10 đoạn, nên 93 câu có 930 vị trí. Bật bộ lọc giúp số đoạn đúng ngày tăng từ **815 lên 930**.
Theo [`research_report.md`](../research_report.md), số câu tìm đủ căn cứ trong 10 đoạn đầu chỉ tăng từ **55 lên 56 trên 93 câu**.
Lọc đúng thời điểm vẫn để lọt đoạn sai đối tượng, sai chế độ hoặc thiếu ngoại lệ.

### Khi sự việc kéo dài qua ngày đổi luật

Người dùng có thể yêu cầu tính hoặc đối chiếu cho cả một khoảng.
Lấy luật ngày đầu cho toàn bộ khoảng dễ bỏ qua ngày đổi giữa chừng.

**Ví dụ minh họa.** Sự việc kéo dài từ 30/12/2025 đến 02/01/2026 và có mốc đổi 01/01/2026.
Khoảng đầu gồm 30 và 31/12/2025. Khoảng sau gồm 01 và 02/01/2026.
Hai khoảng nối tiếp, không đếm trùng ngày đổi.

[`periods`](../../src/rag/temporal.py) chọn mốc lớn hơn đầu khoảng và không muộn hơn cuối khoảng.
Mỗi phần cũ kết thúc ngay trước mốc mới. Nếu chỉ có một phần, `resolve` dùng ngày đầu khoảng. Nếu ngày áp dụng truyền vào khác ngày đầu, hàm báo `conflicting_applicable_date`.
[`VectorStore.__init__`](../../src/rag/vector_store.py) tập hợp ngày thay đổi từ các đoạn và các mốc sửa đổi.
[`QueryRouter.route`](../../src/rag/query_router.py) còn thêm các mốc trong danh mục văn bản.

Khi có nhiều phần, `resolve` ghi `multiple_effective_periods` và để trống ngày áp dụng.
Nhánh quy tắc hỏi chọn kỳ nếu khoảng được đọc từ câu.
Nếu bên gọi truyền một khoảng cắt qua mốc bằng `facts.event_start` và `facts.event_end`, nhánh quy tắc trả `abstain`.
Máy chưa tự giải từng kỳ rồi cộng. Một mốc thay đổi của chủ đề khác cũng có thể làm khoảng bị tách vì tập mốc được gom chung.

## Có văn bản chưa chắc đã đủ phạm vi

**Coverage** là phạm vi dữ liệu dự án cam kết hỗ trợ theo chủ đề và thời gian.
Ngày bắt đầu hỗ trợ có thể muộn hơn ngày hiệu lực của một văn bản liên quan.

Theo ghi chú về tiền lương trong [`legal_manifest.yaml`](../../configs/legal_manifest.yaml), quy định chung có từ **01/01/2021** nhưng chuỗi mức lương tối thiểu vùng dự án chọn bắt đầu **01/07/2024**.
Câu hỏi tiền lương trước mốc hỗ trợ có thể bị dừng dù đã có Bộ luật Lao động trong kho.

| Chủ đề | Ngày bắt đầu hỗ trợ theo [`legal_manifest.yaml`](../../configs/legal_manifest.yaml) |
|---|---|
| Hợp đồng và thử việc | 01/01/2021 |
| Lương, lương tối thiểu vùng và làm thêm | 01/07/2024 |
| Thời giờ làm việc và nghỉ | 01/01/2021 |
| Chấm dứt, kỷ luật và trợ cấp thôi việc | 01/01/2021 |
| Bảo hiểm xã hội | 01/07/2025 |
| Việc làm và bảo hiểm thất nghiệp | 01/01/2015 |

[`coverage`](../../src/rag/temporal.py) kiểm từng chủ đề ở ngày áp dụng và cả ngày cuối nếu có.
[`TopicCoverage.check_date`](../../src/ingestion/manifest.py) tính cả cận cuối hỗ trợ khi danh mục quy định cận này.
[`QueryRouter.route`](../../src/rag/query_router.py) có thể tách phần được hỗ trợ, yêu cầu tách câu hoặc dừng.
[`Baseline.scope_note`](../../src/rag/baseline.py) ghi rõ phần bị loại để người dùng biết giới hạn của câu trả lời.

Với BHTN giai đoạn **2015–2025**, [`legal_manifest.yaml`](../../configs/legal_manifest.yaml) giới hạn tra cứu ở nội dung có đủ căn cứ trực tiếp từ Luật Việc làm 2013.
Theo [`update_d9.md`](../update_d9.md), nhóm đã lập chỉ mục đối chiếu các nghị định cũ nhưng chưa bật tìm trong kho chính.
Có dữ liệu tham khảo và có căn cứ được phép dùng là hai việc khác nhau.

### Kiểm tra độ mới của nguồn

Dùng đúng luật cũ vẫn cần biết người quản lý vừa kiểm tra nguồn hay đã bỏ lâu.
[`legal_manifest.yaml`](../../configs/legal_manifest.yaml) đặt `stale_after_days` bằng **30 ngày**.

**Ví dụ minh họa.** Với ngưỡng trên, nguồn vừa kiểm đúng 30 ngày trước còn qua điều kiện tuổi nguồn.
Sang ngày thứ 31, nguồn quá hạn kể cả khi người dùng hỏi việc của năm cũ.

[`LegalDocumentSpec.is_stale`](../../src/ingestion/manifest.py) so ngày xác minh với ngày mốc mà bên gọi truyền vào. Hàm trả `True` nếu thiếu ngày xác minh, ngày này sau mốc hoặc số ngày đã qua vượt ngưỡng.
[`selection_candidates`](../../src/rag/baseline.py) dùng ngày hỏi làm mốc và còn đối chiếu ngày xác minh ghi trên đoạn với danh mục.
Ngày kiểm tra gần đây không bảo đảm đã phát hiện mọi sửa đổi.

## Quy định chuyển tiếp

Khi luật đổi, hồ sơ nộp trước mốc có thể còn chờ giải quyết tại mốc.
Ngày nộp và trạng thái hồ sơ là các dữ kiện độc lập.
Không thể suy ngược tình trạng tại ngày đổi chỉ vì hôm nay người dùng chưa nhận được kết quả.

**Ví dụ minh họa.** Hai người cùng nộp ngày 28/12/2025.
Một hồ sơ đã xong ngày 30/12/2025, hồ sơ kia vẫn chờ đến 02/01/2026.
Mốc mà [`decide`](../../src/rag/transitions.py) dùng cho hai hồ sơ là **01/01/2026**, tức hằng `END` trong [`amendments.py`](../../src/ingestion/amendments.py). Chỉ hồ sơ thứ hai còn chờ vào ngày đó.

`Case` trong [`transitions.py`](../../src/rag/transitions.py) lưu loại sự việc và các dữ kiện liên quan. `decide` nhận hồ sơ này cùng ngày cần xét.
Với `unemployment_claim`, tức hồ sơ trợ cấp thất nghiệp, `occurred_on` là ngày nộp. Hàm yêu cầu `occurred_on < END <= as_of`, trong đó `as_of` là ngày đang xét.

| `pending_at_change` | Kết quả khi đã qua kiểm tra ngày |
|---|---|
| `None`, chưa xác nhận | Hỏi trạng thái tại mốc |
| `False`, đã xong | Ghi `transition_condition_not_met` |
| `True`, còn chờ | Chọn hai nhóm `pending_unemployment` và `worker_support`, đặt ngày tham chiếu là 01/01/2026 |

[`rule_rows`](../../src/rag/transitions.py) đối chiếu các đoạn với [`transition_rules_d21.csv`](../transition_rules_d21.csv) và danh mục nguồn. Nếu thiếu đoạn, sai chữ, sai nguồn hoặc sai mốc thời gian, hàm trả về danh sách rỗng.
Trong nhánh có `facts.transition`, [`Baseline._execute`](../../src/rag/baseline.py) chỉ trích sau khi các kiểm tra đều đạt và câu mở đầu đúng mẫu, chẳng hạn “Cho xem quy định chuyển tiếp”.
Nếu người hỏi muốn kết luận quyền lợi cá nhân, mã có thể dừng và lưu các trích dẫn để đối chiếu.
`reference_date` là ngày tham chiếu của hướng dẫn, không tự thay ngày áp dụng của mọi đoạn.

Khi không có `facts.transition`, câu hỏi chung về chuyển tiếp đi theo nhánh khác.
[`_transition_review`](../../src/rag/baseline.py) dò cụm “chuyển tiếp” và dùng ngữ cảnh để tránh nhầm với việc công ty tiếp tục điều chuyển người lao động.
Nếu máy nhận ra câu hỏi về chuyển tiếp và viết được lời giải thích, máy kèm cảnh báo. Nếu không có mô hình viết và cũng không có yêu cầu trích đích danh đúng mẫu, máy dừng.
Theo [`ask_back_d45.md`](../ask_back_d45.md), nhóm chưa đo tác động của thay đổi này.
Mô tả đầu [`baseline.py`](../../src/rag/baseline.py) vẫn nói nhánh chuyển tiếp không dùng lời viết. [`test_transition_rule_is_written_with_a_warning_or_declined`](../../tests/test_answer_writer.py) dùng mô hình giả để kiểm cả trường hợp trả lời kèm cảnh báo và trường hợp phải dừng.

## Bộ định tuyến chọn hành động như thế nào?

**Router** là bộ chọn hướng xử lý. **Action** là mã hành động mà nó đề xuất.
Tách bước này giúp tránh tìm luật cho yêu cầu đọc giấy riêng hoặc phán xử ai nói thật.

**Ví dụ minh họa.** “Tôi nghỉ cần báo trước bao lâu?” và “Hợp đồng 12 tháng của tôi ghi mức thưởng bao nhiêu?” đều nhắc quan hệ lao động.
Câu đầu có thể cần biết loại hợp đồng. Câu sau cần đọc thỏa thuận cụ thể dù đã biết thời hạn 12 tháng.

[`QueryRouter.route`](../../src/rag/query_router.py) tạo một `Decision`, tức bản ghi quyết định.
Hàm tạo truy vấn bổ sung và chuẩn hóa câu. Khi nhận diện chủ đề, nó che một số cụm phủ định. Sau đó hàm xét yêu cầu tra đích danh, phạm vi, tranh chấp và thời gian. Một số nhánh dừng trước khi xét ngày.
`Facts` trong [`query_router.py`](../../src/rag/query_router.py) lưu dữ kiện theo tên và kiểm tra kiểu, chẳng hạn ngày sự kiện phải là ngày lịch.

| Hành động | Dấu hiệu điển hình | Việc còn phải làm |
|---|---|---|
| `answer` | Hỏi quy tắc chung | Tìm và kiểm nguồn |
| `calculate` | Bộ định tuyến nhận ra phép tính và thấy đủ đầu vào | Bộ tính còn phải kiểm tra dữ kiện và căn cứ |
| `clarify` | Thiếu loại hợp đồng hoặc ngày chưa rõ | Nêu đúng trường cần bổ sung |
| `abstain` | Nguồn không bao phủ hoặc đáp án nằm trong giấy riêng | Nêu giới hạn |
| `out_of_scope` | Hỏi riêng về hộ chiếu | Nói rõ ngoài phạm vi |
| `escalate` | Yêu cầu phân xử chứng cứ mâu thuẫn | Đề nghị người có chuyên môn xem hồ sơ |

Trong [`Decision.retrieve`](../../src/rag/query_router.py), không thể tìm nếu thiếu ngày hoặc không còn yêu cầu tìm căn cứ.
`needs_evidence` báo còn phải kiểm nguồn. Ý định `answer` lúc đầu vẫn có thể thành `abstain` ở cuối.
Bộ quy tắc dễ theo dấu nhưng khó liệt kê mọi cách nói tự nhiên.

## Mô hình đọc câu, mã chọn hành động

Theo [`release_manifest.json`](../../configs/release_manifest.json), mô hình ngôn ngữ chạy cục bộ trên máy phục vụ câu hỏi là Qwen2.5-7B-Instruct.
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

Mô hình giả trong [`test_model_router.py`](../../tests/test_model_router.py) trả về `lao_dong|contract_probation|hien_tai|quy_dinh|khong`.
Đọc từ trái qua là trong phạm vi lao động, hợp đồng và thử việc, hiện tại, hỏi quy định, mô hình không báo thiếu.
[`_slots`](../../src/rag/model_router.py) kiểm lại cấu trúc và ngày lịch dù đã có grammar.
Khi xét thời gian, [`router_checklist.route`](../../src/rag/router_checklist.py) đặt ô cuối thành `khong`, bất kể mô hình đã báo thiếu gì.
Mục `bao_truoc` cần `contract_type`. `absent` dò loại hợp đồng trong câu. Nếu còn thiếu, `ModelRouter.route` kiểm tra xem dữ kiện đã có trong trạng thái từ lượt trước chưa.

**Token** là đơn vị chữ mà mô hình đọc hoặc sinh, có thể chỉ là một phần từ.
Trong [`model_router.py`](../../src/rag/model_router.py), giới hạn sinh cho ba lượt đọc trên lần lượt là **192**, **24** và **4 token**.
Nếu đọc các ô hoặc mục nhu cầu thất bại, `_ask` trả `None` để dùng quy tắc.
Nếu riêng lượt giấy tờ hỏng, `_private` trả `False`. Vì vậy vẫn có nguy cơ đưa giấy riêng sang nhánh trả lời.

### Đối chiếu lời mô hình với câu gốc

Nếu thấy “hợp đồng”, máy dễ kết luận luôn rằng phải có giấy riêng.
Nhưng hỏi hợp đồng bắt buộc ghi gì khác với hỏi hợp đồng của mình đã ghi gì.
[`_reconcile`](../../src/rag/model_router.py) và [`_names_paper`](../../src/rag/model_router.py) kiểm lại dấu hiệu trong câu.
Máy bỏ lượt đọc giấy tờ nếu đã nhận ra yêu cầu xem giấy riêng, câu ngoài lĩnh vực hoặc yêu cầu phân xử. Máy cũng bỏ lượt này nếu mục đã chọn là phép tính và câu sau xử lý có chữ số.

[`_stated_day`](../../src/rag/model_router.py) ưu tiên ngày sự kiện rõ và cố loại ngày nền như ngày sinh hoặc ngày vào làm.
Ngày do bên gọi truyền có ưu tiên cao hơn suy đoán của mô hình.
Sau khi bỏ một số cụm tên luật và nghị định, nếu không còn thấy năm mô hình nêu, [`grounded`](../../src/rag/router_slots.py) đặt thời điểm về `hien_tai`.

**Ví dụ minh họa.** Giả sử ngày hỏi là 21/12/2026. Gọi riêng `applicable` với tháng 04/2025 và không có mốc đổi bên trong tháng, ta được 01/04/2025.
Nếu thêm mốc giả định 15/04/2025, hàm trả `None`. Mốc đúng đầu tháng hoặc đúng đầu tháng sau không nằm bên trong tháng.
Nếu kỳ chứa ngày hỏi, [`applicable`](../../src/rag/router_slots.py) trả ngay ngày hỏi trước khi kiểm tra mốc đổi. `decide` lấy các mốc từ danh mục văn bản.
Đây chỉ là một bước của nhánh mô hình. Với nhánh quy tắc, nếu chỉ gặp “04/2025” và không có ngày truyền vào, [`temporal.resolve`](../../src/rag/temporal.py) báo ngày chưa rõ.

Theo [`router_d35.md`](../router_d35.md), sau khi loại 6 trong 150 câu vì giống câu đã dùng, số hành động đúng trên **144 câu mới** tăng từ **79 lên 96**.
Trong [`router_d35.json`](../router_d35.json), số câu về giấy tờ riêng được xử lý đúng tăng từ **7 lên 22 trên 30**. Nhóm thiếu dữ kiện vẫn chỉ đạt **5/38**.
Đây là điểm chọn hành động của bộ định tuyến Ngày 35. Bước hỏi lại sau khi đọc luật được đo riêng, xem [`05-tra-loi-va-kiem-chung.md`](05-tra-loi-va-kiem-chung.md).

## Khôi phục dấu trước khi định tuyến

“nghi” có thể là “nghỉ” hoặc “nghĩ”. Mất dấu có thể làm mất cả tín hiệu chủ đề.
Hệ thống thử cách viết thường gặp trong ngữ cảnh rồi cho mô hình chọn giữa những cách viết phù hợp.

**Ví dụ minh họa.** Giả sử sau “tôi xin”, máy đếm được 9 lần “nghỉ” và 1 lần “nghĩ”. Nếu hai cách viết có cùng điểm khi chỉ xét từ đơn và cặp từ, cụm ba từ sẽ nghiêng về “tôi xin nghỉ”.
Đó là so sánh ở một bước. Bản nháp còn phụ thuộc các từ phía sau.

[`missing`](../../src/rag/accents.py) bỏ chữ “đ” thường ở cuối từ khi đứng ngay sau chữ số hoặc cách chữ số một ký tự trắng. Phần còn lại phải không dấu và có ít nhất **4 nhóm**, mỗi nhóm gồm ít nhất **2 chữ cái A–Z hoặc a–z** liền nhau.
Khi khởi tạo, `Accents` đếm từ đơn, cặp từ và cụm ba từ. Mỗi lần xuất hiện trong kho luật có trọng số 1, trong [`accent_samples.txt`](../../configs/accent_samples.txt) có trọng số 5.
[`Accents.draft`](../../src/rag/accents.py) giữ cách viết có chi phí thấp nhất cho mỗi cặp từ cuối, rồi giữ tối đa 60 phương án ở mỗi bước.
`grammar` giới hạn cách viết từng từ. Nếu bỏ dấu tiếng Việt ở cả câu mô hình trả về và câu đầu vào mà hai chuỗi khác nhau, `restore` dùng bản nháp.
[`Accents.restore`](../../src/rag/accents.py) chuẩn hóa Unicode và gộp khoảng trắng trước. Nếu câu vẫn dài hơn 600 ký tự, hàm trả lại câu đã chuẩn hóa và không gọi mô hình.

`run` và `run_turn` đều gọi [`Baseline._marked`](../../src/rag/baseline.py). Hàm chỉ thử khôi phục dấu nếu có mô hình đọc và `missing` trả `True`. Nếu câu thay đổi, `_execute` ghi lại cách hiểu.
Câu trộn có dấu và không dấu có thể bị bỏ qua. Khớp chữ sau khi bỏ dấu cũng chưa chứng minh hiểu đúng nghĩa.

## Giữ sự kiện qua nhiều lượt

**Session** là phiên hội thoại riêng của người dùng. **State** là trạng thái có cấu trúc lưu điều đang hỏi, dữ kiện và chỗ còn thiếu.
**Follow-up** là lượt nói tiếp, chẳng hạn “không xác định thời hạn”.
Đứng riêng, cụm này không cho biết người dùng đang hỏi gì.

[`test_answer_contract_preserves_absolute_date_and_conditions`](../../tests/test_conversation.py) dựng hội thoại giả. Ngày mặc định là 21/12/2026. Chỉ lượt thứ hai truyền ngày khác.

| Lượt trong [`test_conversation.py`](../../tests/test_conversation.py) | Điều phải giữ hoặc đổi |
|---|---|
| Hỏi nghỉ ngang hôm qua, làm 2 năm 3 tháng, lương 10 triệu | Lưu 2 × 12 + 3 = 27 tháng và hỏi loại hợp đồng |
| Hôm sau bổ sung hợp đồng không xác định thời hạn | Vẫn xét ngày 20/12/2026, không tính lại “hôm qua” |
| Sửa lương thành 12,5 triệu | Lưu 12.500.000 đồng. Trạng thái đã lưu ở lượt đầu vẫn ghi 10.000.000 đồng |
| Yêu cầu tính lại | Giữ dữ kiện của lượt sửa. Truy vấn bổ sung có mức mới và cả hai truy vấn đều không còn mức cũ |

[`_advance`](../../src/rag/conversation.py) chạy quy tắc và đọc dữ kiện trong lượt mới. Sau đó hàm xét quan hệ với câu trước để quyết định có ghép dữ kiện hay không.
Nếu nhận diện đây là câu hỏi độc lập, hàm bắt đầu từ trạng thái mới.
Nếu hai con số mâu thuẫn mà chưa rõ là sửa, [`test_unconfirmed_conflict_blocks_retrieval_until_resolved`](../../tests/test_conversation.py) yêu cầu chặn tìm và hỏi lại.
[`Baseline.run_turn`](../../src/rag/baseline.py) gửi quyết định đi xử lý rồi cập nhật thông tin còn thiếu qua `finish`.

**Revision** là số phiên bản trạng thái. [`Conversations.turn`](../../src/rag/conversation.py) và [`finish`](../../src/rag/conversation.py) ngăn kết quả đến muộn gắn vào câu mới.
Theo [`conversation.py`](../../src/rag/conversation.py), mỗi đối tượng mặc định giữ tối đa 512 phiên. Phiên hết hạn sau 1.800 giây kể từ lúc mở hoặc từ lần `turn` gần nhất ghi trạng thái thành công.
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

Trước Dữ liệu luật [`02-du-lieu-luat.md`](02-du-lieu-luat.md) | Tiếp Tìm kiếm [`04-tim-kiem.md`](04-tim-kiem.md)
