# Từ lời người hỏi đến phép tính có căn cứ

Bạn sẽ tự tính tiền làm thêm, ngày nghỉ hằng năm và trợ cấp thôi việc theo đúng các nhánh Python trong dự án.
Bạn sẽ biết cách máy đọc số, chọn phiên bản công thức và từ chối khi thiếu căn cứ.
Bạn cũng sẽ hiểu vì sao sửa bước đọc câu có thể tăng số kết quả đúng dù giữ nguyên công thức.

## Tách việc hiểu câu khỏi việc làm toán

Một **LLM** (large language model) là mô hình ngôn ngữ lớn sinh chữ dựa trên ngữ cảnh.
Nó có thể nhầm số giờ, chọn sai hệ số hoặc đưa ra đáp số đúng nhưng không chỉ ra đầu vào.
Dự án tách việc đọc câu, việc tính và việc kiểm căn cứ để lần ngược được từng lỗi.

**Ví dụ minh họa.** Người hỏi ghi đơn giá 50.000 đồng mỗi giờ, làm thêm 2 giờ.
Nếu áp dụng hệ số giả định 1,5 thì phép nhân là `50.000 × 1,5 × 2 = 150.000` đồng.
Nếu đọc nhầm thành 3 giờ, cùng công thức cho 225.000 đồng.
Kiểm phép nhân không phát hiện được lỗi đọc giờ.

[`ModelRouter._calculation`](../../src/rag/model_router.py) gom dữ kiện vào `Facts`, bản ghi có kiểu cho từng giá trị.
[`Baseline._execute`](../../src/rag/baseline.py) chuyển yêu cầu `calculate` đến [`Calculator.calculate`](../../src/rag/calculator.py).
Hàm này chọn công thức đã đăng ký. Nếu gặp `CalculatorRefusal`, tức lỗi từ chối tính có lý do, nhánh này dừng với `abstain`.
Khi chưa tới hàm tính, bộ định tuyến có thể chọn `clarify` để hỏi thêm.

Máy tính chỉ kiểm dữ kiện nó nhận được. Nó không xem được bảng chấm công hay hợp đồng thật.
Nếu bộ định tuyến đưa câu tính sang đường giải thích, mô hình viết vẫn có thể tự làm toán.
Theo [`blind_d43.md`](../blind_d43.md), một câu trợ cấp ra đúng số nhờ mô hình viết nhưng vẫn trượt vì không đi qua bộ tính.

## Chọn quy tắc theo ngày và theo phiên bản

Một phép nhân đúng có thể dựa trên công thức chưa được hỗ trợ ở ngày cần xét.
**Versioned rule** là quy tắc có mã phiên bản, khoảng áp dụng và bộ căn cứ cụ thể.
Phiên bản công thức và phiên bản văn bản pháp luật được lưu riêng.

[`test_overtime_date_boundary`](../../tests/test_calculator.py) dùng cùng dữ kiện làm thêm.
Ngày **30/06/2024** nhận `rule_not_valid_for_date`. Ngày **01/07/2024** trả **300.000 đồng** trên kho giả của kiểm thử.
Mốc này mô tả giới hạn của ứng dụng. Không thể suy ra trước đó người lao động không có quyền lợi.

| Mã trong `RULE_SPECS` của [`calculator.py`](../../src/rag/calculator.py) | Phiên bản và ngày bắt đầu | Kết quả |
|---|---|---|
| `overtime` | `d24-2`, 01/07/2024 ([`calculator.py`](../../src/rag/calculator.py)) | Tiền lương làm thêm theo giờ |
| `annual_leave` | `d24-1`, 01/02/2021 ([`calculator.py`](../../src/rag/calculator.py)) | Số ngày làm việc được nghỉ |
| `severance` | `d24-1`, 01/02/2021 ([`calculator.py`](../../src/rag/calculator.py)) | Tiền trợ cấp thôi việc |

Trong [`calculator.py`](../../src/rag/calculator.py), `RuleSpec` ghi dữ kiện, đơn vị, cách làm tròn, công thức, chủ đề, giả định và mã căn cứ.
Các mục trên đều có `valid_to=None`, nghĩa là chưa đặt ngày dừng.
[`Calculator.spec`](../../src/rag/calculator.py) chỉ nhận mã đã đăng ký. `_precondition` tính cả ngày bắt đầu nhưng loại ngày kết thúc nếu có. Hàm còn kiểm tra khoảng hỗ trợ của từng chủ đề trong [`legal_manifest.yaml`](../../configs/legal_manifest.yaml).
Ví dụ, chủ đề nghỉ phép được hỗ trợ từ 01/01/2021 nhưng công thức bắt đầu từ 01/02/2021. Nếu thiếu `query_date`, bộ tính dùng ngày áp dụng để kiểm độ mới của nguồn. [`Baseline._execute`](../../src/rag/baseline.py) truyền riêng ngày hỏi.

Có hai chỗ cần đọc thêm ngoài bản mô tả `required_inputs`.

- Với phép năm, `AnnualLeaveInputs` trong [`calculator.py`](../../src/rag/calculator.py) cho phép truyền số năm tròn thay cho số ngày thâm niên.
- Với ca đêm ngày thường, `OvertimeInputs` trong [`calculator.py`](../../src/rag/calculator.py) yêu cầu cho biết trước đó cùng ngày có làm thêm ban ngày hay không.

[`test_rule_dossiers_are_complete_and_allowlisted`](../../tests/test_calculator.py) kiểm danh sách quy tắc và trường mô tả.
Thêm văn bản mới vào kho không tự tạo công thức mới. Người bảo trì vẫn phải kiểm các hệ số và cập nhật mã.

## Giữ đúng phần thập phân

Kiểu `float` lưu số thực dạng nhị phân. Một số phân số thập phân quen thuộc không thể biểu diễn chính xác ở dạng này.
**Decimal** là kiểu số thập phân của Python, thích hợp khi cần đặt rõ quy tắc làm tròn tiền.
Tạo giá trị từ chuỗi giữ đúng các chữ số đầu vào.

**Ví dụ minh họa.** Làm tròn 10,005 đến hai chữ số thập phân theo `ROUND_HALF_UP` cho 10,01.
Nếu làm tròn rồi mới nhân 2 thì được 20,02. Nhân trước rồi làm tròn như ứng dụng cho 20,01.

[`_money`](../../src/rag/calculator.py) trong [`calculator.py`](../../src/rag/calculator.py) dùng `quantize` với `ROUND_HALF_UP` để làm tròn đến 0,01 đơn vị.
Khi nằm đúng giữa hai mức, cách này chọn mức xa số không hơn.
Mã dùng cùng cách cho tiền và ngày phép. Đây là quy ước của ứng dụng.
Các phép chia vô hạn vẫn chịu giới hạn độ chính xác của Decimal. Mã không chủ động làm tròn từng hệ số trung gian.

[`test_overtime_decimal_rounding_has_no_float_drift`](../../tests/test_calculator.py) dùng **33.333 đồng/giờ** và **1,333 giờ** ban ngày thường.
Phép nhân 33.333 × 1,5 × 1,333 cho 66.649,3335 đồng. Theo [`test_calculator.py`](../../tests/test_calculator.py), kết quả lưu dưới dạng chuỗi 66649.33 và hiển thị là 66.649,33.
[`_plain`](../../src/rag/calculator.py) bỏ số không dư ở cuối phần lẻ. `_grouped` thêm dấu tách hàng nghìn và đổi dấu thập phân khi trình bày.

[`bounded_positive_decimal`](../../src/rag/fact_extraction.py) đòi hỏi `Decimal` dương, hữu hạn và nhỏ hơn 10¹⁵. Mã cho phép tối đa **15 chữ số** trong phần hệ số và **4 chữ số sau dấu thập phân**, kể cả số 0 tận cùng được lưu.
[`test_facts_rejects_bad_overtime_values`](../../tests/test_calculator.py) thử cả số âm, số 0, `NaN`, loại ngày lạ và chuỗi “yes” thay cho giá trị đúng hoặc sai.
Đúng kiểu số vẫn chưa đủ. Đơn giá giờ và lương tháng đều có thể là Decimal dương.

## Làm thêm giờ

Cùng đơn giá và thời lượng, ngày thường, ngày nghỉ hằng tuần và ngày lễ có hệ số khác nhau.
Làm thêm ban đêm còn phụ thuộc mức dùng để tính phần cộng thêm.
Cần xác định đúng ca mà người dùng muốn tính.

### Đầu vào và công thức

| Trường của `OvertimeInputs` trong [`calculator.py`](../../src/rag/calculator.py) | Ý nghĩa |
|---|---|
| `hourly_wage` | Đơn giá một giờ bằng VND, tức đồng Việt Nam |
| `hours` | Số giờ làm thêm của ca đang hỏi |
| `day_type` | Ngày thường, ngày nghỉ hằng tuần hoặc ngày lễ, Tết, nghỉ có hưởng lương |
| `night` | Có phải làm thêm ban đêm không? |
| `prior_daytime_overtime` | Trước ca đêm ngày thường, cùng ngày có làm thêm ban ngày không? |

Gọi `w` là đơn giá giờ, `h` là số giờ và `d` là hệ số ban ngày của loại ngày.
Với ca đêm, gọi `p` là mức ban ngày dùng riêng cho phần cộng thêm.
Các biểu thức sau lấy từ [`Calculator._overtime`](../../src/rag/calculator.py).

| Ca | Hệ số `d` | Mức `p` nếu tính đêm |
|---|---|---|
| Ngày thường, chưa làm thêm ban ngày ([`calculator.py`](../../src/rag/calculator.py)) | 1,5 | 1,0 |
| Ngày thường, đã làm thêm ban ngày ([`calculator.py`](../../src/rag/calculator.py)) | 1,5 | 1,5 |
| Ngày nghỉ hằng tuần ([`calculator.py`](../../src/rag/calculator.py)) | 2,0 | 2,0 |
| Ngày lễ, Tết hoặc nghỉ có hưởng lương ([`calculator.py`](../../src/rag/calculator.py)) | 3,0 | 3,0 |

- Ban ngày tính `w × d × h` với `d` tra trong `DAY_FACTOR` của [`calculator.py`](../../src/rag/calculator.py).
- Ban đêm tính `w × (d + 0,3 + 0,2 × p) × h` ([`calculator.py`](../../src/rag/calculator.py)).
- Trong [`Calculator._overtime`](../../src/rag/calculator.py), phần cộng thêm bằng 20% nhân với `p`. Cộng thẳng 20% sẽ sai khi `p` khác 1.

### Tính tay ca ngày và ca đêm

[`test_overtime_rates`](../../tests/test_calculator.py) cho đơn giá **80.000 đồng/giờ**, thời lượng **2,5 giờ**.
Dùng hệ số trong [`calculator.py`](../../src/rag/calculator.py) cho ba ca ban ngày.

| Loại ngày | Phép tính đối chiếu kết quả kiểm thử ([`test_calculator.py`](../../tests/test_calculator.py)) |
|---|---|
| Ngày thường | `80.000 × 1,5 × 2,5 = 300.000` đồng |
| Nghỉ hằng tuần | `80.000 × 2 × 2,5 = 400.000` đồng |
| Ngày lễ | `80.000 × 3 × 2,5 = 600.000` đồng |

Bây giờ dùng [`test_overtime_ordinary_night_depends_on_prior_daytime`](../../tests/test_calculator.py) với **50.000 đồng/giờ**, **2 giờ ban đêm ngày thường**.

**Ví dụ minh họa.** Thay dữ kiện kiểm thử vào [`Calculator._overtime`](../../src/rag/calculator.py) cho ca đêm.

- Chưa làm thêm ban ngày, hệ số `1,5 + 0,3 + 0,2 × 1 = 2`. Tiền là `50.000 × 2 × 2 = 200.000` đồng.
- Đã làm thêm ban ngày, hệ số `1,5 + 0,3 + 0,2 × 1,5 = 2,1`. Tiền là `50.000 × 2,1 × 2 = 210.000` đồng.
- Khoản chênh 10.000 đồng đến từ cách chọn `p`. Số giờ ca đêm giữ nguyên.

Hai đáp số 200.000 và 210.000 đồng đều khớp với [`test_calculator.py`](../../tests/test_calculator.py).
Với cùng lương và thời lượng, [`test_overtime_weekly_rest_and_holiday_night_need_no_prior_fact`](../../tests/test_calculator.py) đòi **270.000 đồng** cho đêm nghỉ tuần và **390.000 đồng** cho đêm ngày lễ.
Hai loại ngày này không cần hỏi về ca trước. Hệ số lần lượt là 2 + 0,3 + 0,2 × 2 = 2,7 và 3 + 0,3 + 0,2 × 3 = 3,9.

[`Calculator._overtime`](../../src/rag/calculator.py) chọn căn cứ ban ngày, đúng điểm theo loại ngày và thêm nhóm căn cứ đêm nếu cần.
Thiếu thông tin làm thêm trước đó của đêm ngày thường, mã trả `missing_calculation_inputs`.
Giá trị `None` nghĩa là chưa biết. Thay bằng `False` sẽ tự chọn mức thấp hơn.

Theo giả định trong [`calculator.py`](../../src/rag/calculator.py), kết quả chưa gồm lương ngày nghỉ lễ, Tết, ngày nghỉ có hưởng lương hay các khoản thỏa thuận cao hơn.
Mã chưa có công thức theo sản phẩm.
`OvertimeInputs` trong [`calculator.py`](../../src/rag/calculator.py) nhận số giờ lớn hơn 0 và không quá **24**. Bộ đọc [`calc_inputs.py`](../../src/rag/calc_inputs.py) giới hạn ở **12 giờ** và nhận đơn giá từ **5.000 đến 2.000.000 đồng/giờ**, tính cả hai đầu.
Đây là giới hạn kỹ thuật ở hai tầng. Không dùng chúng để kết luận ca làm hợp pháp.

## Nghỉ hằng năm

Để tính phép, cần tách thời gian được tính trong năm đang xét khỏi thâm niên đã tích lũy ở cùng nơi làm việc.
Nhầm hai đại lượng này có thể vừa tính sai tỷ lệ năm vừa cộng sai ngày tăng thêm.

Bảng `BASE_LEAVE_DAYS` trong [`calculator.py`](../../src/rag/calculator.py) cho biết số ngày cơ bản theo nhóm `category`.

| Nhóm | Số ngày cơ bản |
|---|---|
| `normal`, điều kiện bình thường | 12 ([`calculator.py`](../../src/rag/calculator.py)) |
| `hazardous`, nặng nhọc, độc hại, nguy hiểm | 14 ([`calculator.py`](../../src/rag/calculator.py)) |
| `especially_hazardous`, đặc biệt nặng nhọc, độc hại, nguy hiểm | 16 ([`calculator.py`](../../src/rag/calculator.py)) |
| `minor_or_disabled`, chưa thành niên hoặc khuyết tật | 14 ([`calculator.py`](../../src/rag/calculator.py)) |

[`AnnualLeaveInputs.extra_days`](../../src/rag/calculator.py) lấy `completed_years // 5`, tức chia số năm tròn cho **5** rồi bỏ phần dư.
Có thể truyền trực tiếp `seniority_days`. Nếu truyền cả hai, chúng phải nhất quán.
[`Calculator._annual_leave`](../../src/rag/calculator.py) cộng ngày cơ bản và ngày thâm niên trước.
Nếu đủ 12 tháng thì dùng nguyên tổng. Nếu chưa đủ 12 tháng, [`_annual_leave`](../../src/rag/calculator.py) nhân tổng với số tháng được tính rồi chia cho 12 theo công thức trong [`calculator.py`](../../src/rag/calculator.py).

### Tính tay từng trường hợp

**Ví dụ minh họa.** Dùng đầu vào của [`test_annual_leave_values_and_boundaries`](../../tests/test_calculator.py) và cách tính trong [`AnnualLeaveInputs.extra_days`](../../src/rag/calculator.py), ta được các kết quả sau.

- Làm việc nặng nhọc, đủ 12 tháng trong năm, đã tròn 11 năm. Ngày thâm niên là `11 // 5 = 2`. Kết quả `14 + 2 = 16` ngày.
- Cùng nhóm nghề, mới có 6 tháng được tính và 0 năm tròn. Kết quả `(14 + 0) × 6 / 12 = 7` ngày.
- Cùng nhóm, 0 năm tròn và 1 tháng được tính. Trước khi làm tròn, kết quả là 14/12 ngày. Ứng dụng trả 1,17 ngày.

Các kết quả **16**, **7** và **1,17 ngày** khớp với [`test_calculator.py`](../../tests/test_calculator.py).
Khi tính theo tỷ lệ, [`_annual_leave`](../../src/rag/calculator.py) thêm `LEAVE_PART_BASIS` vào căn cứ dùng cho cả năm.
Số ngày lẻ là giá trị chương trình trả. Nó chưa mô tả cách đơn vị sắp lịch nghỉ.

Trong [`calculator.py`](../../src/rag/calculator.py), `AnnualLeaveInputs` nhận **1 đến 12 tháng** và yêu cầu thâm niên tính bằng **0 đến 80 năm tròn** hoặc **0 đến 60 ngày tăng thêm**.
[`test_annual_leave_requires_seniority_input_and_rejects_conflicts`](../../tests/test_calculator.py) chặn trường hợp khai **6 năm** nhưng **0 ngày thâm niên**.
Hàm tính không tự suy ra tháng được tính từ mọi loại nghỉ không lương.
Ghi chú của [`_annual_leave`](../../src/rag/calculator.py) cho biết kết quả chưa gồm ngày tăng thêm theo quy định riêng của ngành nghề.

## Trợ cấp thôi việc

Tổng thời gian làm việc có thể chứa thời gian đã tham gia bảo hiểm thất nghiệp, viết tắt là BHTN, hoặc thời gian đã được chi trả.
Dùng tổng số tháng thay thời gian còn được tính có thể làm số tiền tăng sai.
Cũng cần tách câu hỏi đủ điều kiện hưởng khỏi câu hỏi số tiền khi đã đủ điều kiện.

Trong [`calculator.py`](../../src/rag/calculator.py), `SeveranceInputs` đòi hỏi `eligible=True`, tức bên gọi đã xác nhận đủ điều kiện. `net_months` là số tháng được tính. `average_salary_6_months` là lương bình quân tháng trong kỳ 6 tháng theo [`calculator.py`](../../src/rag/calculator.py).
[`calculator.py`](../../src/rag/calculator.py) cho phép từ 0 đến 600 tháng. Bộ tính không tự xác minh quyền hưởng từ thâm niên hay lương.

[`Calculator._severance`](../../src/rag/calculator.py) dùng `divmod`, hàm trả thương nguyên và số dư.

```python
        years, extra = divmod(inp.net_months, 12)
        extra_years = Decimal(0) if extra == 0 else (Decimal("0.5") if extra <= 6 else Decimal(1))
        counted_years = Decimal(years) + extra_years
        raw = counted_years * (inp.average_salary_6_months / 2)
        result = _money(raw)
```

Theo [`Calculator._severance`](../../src/rag/calculator.py), không có tháng lẻ thì không cộng. Từ 1 đến 6 tháng lẻ cộng nửa năm. Từ 7 đến 11 tháng lẻ cộng một năm.
Sau đó nhân số năm quy đổi với 50% lương bình quân theo [`calculator.py`](../../src/rag/calculator.py).
Quy đổi tháng là một phần công thức. Nó diễn ra trước thao tác làm tròn số tiền.

### Tính tay thời gian và số tiền

[`test_words_become_numbers`](../../tests/test_calc_model.py) dùng câu thỏa thuận nghỉ, làm **8 năm 8 tháng**, đóng BHTN **6 năm**, lương bình quân **8 triệu đồng**.
Trong [`test_calc_model.py`](../../tests/test_calc_model.py), kiểm thử yêu cầu bộ đọc trả về 32 tháng còn lại, lương 8 triệu đồng và `eligible=True`.

**Ví dụ minh họa.** Tách riêng phép đổi tháng của câu trên.

- Tổng thời gian `8 × 12 + 8 = 104` tháng.
- Đã đóng BHTN `6 × 12 = 72` tháng. Còn `104 − 72 = 32` tháng.
- Với 32 tháng, `divmod(32, 12)` cho 2 năm và 8 tháng lẻ. Quy đổi thành 3 năm.
- Nếu dùng đúng mức lương 8 triệu của câu, phép nhân là `3 × 0,5 × 8.000.000 = 12.000.000` đồng.

Đáp số ở dòng cuối là phép tính minh họa theo [`_severance`](../../src/rag/calculator.py). Kiểm thử bộ đọc chỉ kiểm đầu vào.
Để kiểm riêng hàm tính, [`test_severance_thresholds`](../../tests/test_calculator.py) dùng lương bình quân **7.000.000 đồng** và xác nhận đủ điều kiện.

| Thời gian đã trừ | Cách tính theo công thức ([`calculator.py`](../../src/rag/calculator.py)) | Đáp số trong [`test_calculator.py`](../../tests/test_calculator.py) |
|---|---|---|
| 0 tháng | Không có năm tính trợ cấp | 0 đồng |
| 6 tháng | Nửa năm nhân nửa tháng lương | 1.750.000 đồng |
| 7 tháng | Một năm nhân nửa tháng lương | 3.500.000 đồng |
| 32 tháng | Ba năm nhân nửa tháng lương | 10.500.000 đồng |

[`test_severance_rounds_only_at_the_end`](../../tests/test_calculator.py) còn dùng **6 tháng** và lương **7.000.001 đồng**, kết quả **1.750.000,25 đồng**.
Nửa tháng lương là 3.500.000,50 đồng. Nhân với nửa năm cho 1.750.000,25 đồng. Chỉ khi làm tròn sớm đến **đồng nguyên** mới mất phần lẻ ở bước chia đôi này.
[`_severance`](../../src/rag/calculator.py) ghi rõ phạm vi là trợ cấp thôi việc. Trợ cấp mất việc làm cần quy tắc khác.

## Đọc dữ kiện từ câu tự nhiên

Con số có thể là thời lượng, giờ trên đồng hồ, lương hay ngày tháng.
Để tránh lấy nhầm, mã thử các cụm từ cố định trước. Khi chưa đủ, nó có thể nhờ mô hình chép phần chứa dữ kiện.
Python vẫn chuyển chữ thành số và quyết định có dùng hay không.

### Đọc theo mẫu

Trong [`test_calc_inputs.py`](../../tests/test_calc_inputs.py), bộ đọc phải hiểu **62k5** là **62.500 đồng**.
Một ca kiểm thử khác trong [`test_calc_inputs.py`](../../tests/test_calc_inputs.py) ghi “từ 22h đến 23h30 đêm Quốc khánh 2/9”. Khoảng đó dài 90 phút, tức **1,5 giờ**.
Chữ số trong ngày lễ không được cộng vào thời lượng.

[`_prepare`](../../src/rag/calc_inputs.py) chuẩn hóa viết tắt, số bằng chữ, tiền viết gọn và khoảng giờ.
[`read`](../../src/rag/calc_inputs.py) tạo `Reading`, bản ghi gồm dữ kiện, trường thiếu, lý do nghi ngờ và số chưa giải thích được.
Các hàm đọc chuyên biệt xử lý ngữ cảnh.

- [`_overtime`](../../src/rag/calc_inputs.py) ghép tiền với đơn vị giờ và tách mệnh đề nói về ca trước.
- [`_annual_leave`](../../src/rag/calc_inputs.py) phân biệt tháng trong năm và năm thâm niên.
- [`_severance`](../../src/rag/calc_inputs.py) tách kỳ bình quân lương ra khỏi thời gian làm việc, nhận thời gian đã được chốt hoặc trừ thời gian đóng BHTN khi đủ thông tin.

Bộ đọc theo mẫu có thể đặt `eligible=True` khi gặp “thỏa thuận chấm dứt”. Nếu thời gian được tính dưới 12 tháng, còn phải có cụm “đủ điều kiện” hoặc tổng thời gian làm việc ít nhất 12 tháng.
Bộ đọc dùng mô hình có dấu hiệu riêng, chẳng hạn “thỏa thuận nghỉ” trong ví dụ 32 tháng. Cả hai chỉ dựa vào lời kể.
Nếu lấy thời gian làm trừ thời gian đóng mà kết quả không dương, [`_severance`](../../src/rag/calc_inputs.py) của bộ đọc báo nghi ngờ. Trong khi đó, [`Calculator._severance`](../../src/rag/calculator.py) nhận **0 tháng** nếu bên gọi đã xác nhận đủ điều kiện.
Trường hợp đã nhận trợ cấp trước đây không được tự động trừ tiếp theo [`calculation_d45.md`](../calculation_d45.md).

### Nhờ mô hình chép chữ khi mẫu chưa đủ

Trong [`test_a_figure_the_user_did_not_write_is_dropped`](../../tests/test_calc_model.py), người dùng ghi **50.000 đồng** và **3 giờ**.
Nếu mô hình trả **60.000 đồng** hoặc **4 giờ**, mã bỏ giá trị không có trong câu.
Phép kiểm này phát hiện số lạ trong ví dụ. Một số có sẵn trong câu vẫn có thể bị gán nhầm trường.

[`calc_routing.second`](../../src/rag/calc_routing.py) chỉ thử khi có hàm đọc, kết quả đầu chưa dùng được, câu đã chuẩn hóa có chữ số và lý do nghi ngờ không thuộc `STOPS`.
[`ModelRouter._numbers`](../../src/rag/model_router.py) dùng lại phản hồi đã lưu nếu có. Trong thử nghiệm ở [`calculation_d45.md`](../calculation_d45.md), bộ đọc là Qwen2.5-7B. Mỗi lần gọi mới dùng `render` để dựng yêu cầu và [`grammar`](../../src/rag/calc_model.py) để giới hạn đầu ra.
**Grammar** là ràng buộc cấu trúc đầu ra. Trường tiền và thời lượng yêu cầu chép chữ, trường phân loại yêu cầu chọn nhãn hoặc `khong_noi`.

[`_values`](../../src/rag/calc_model.py) giữ cụm đã chuẩn hóa nếu tìm thấy trong câu, hoặc nếu tập các cặp loại và giá trị trong cụm chỉ có một phần tử và câu cũng có cặp đó.
Vì thế “chép nguyên văn” là yêu cầu với mô hình. Kiểm tra của mã cũng cho phép cách viết tương đương về số.
[`facts`](../../src/rag/calc_model.py) kiểm số thừa trước, rồi gọi `_values` và bộ đọc chuyên biệt để đổi đơn vị, kiểm các dấu hiệu cho từng lựa chọn.
[`test_choices_need_words_in_the_question`](../../tests/test_calc_model.py) cho thấy “lương giờ ban ngày” chưa chứng minh ca làm thêm diễn ra ban ngày.

[`inputs`](../../src/rag/calc_routing.py) có thể bỏ qua lượt đọc bổ sung nếu bộ định tuyến theo quy tắc đã chọn cùng phép tính và bộ đọc theo mẫu không báo nghi ngờ.
Khi được gọi, `second` chỉ nhận kết quả nếu ghép với dữ kiện đọc được ban đầu mà không xung đột và không còn thiếu trường.
[`rescued`](../../src/rag/calc_routing.py) còn thử nhận lại nhu cầu tính khi lượt định tuyến ban đầu đi lạc.
Trong [`ModelRouter._calculation`](../../src/rag/model_router.py), nếu đã có trường đầu vào truyền riêng, hàm không nhờ mô hình đọc thêm ở bước này. Giá trị đã xác nhận được ưu tiên. Hàm dùng `absent` để tìm trường thiếu. Khi đã đủ trường, hàm chỉ kiểm `unused` nếu không có dữ kiện truyền riêng đã xác nhận.

### Khi nào nên hỏi lại?

| Dấu hiệu trong kiểm thử | Vì sao chặn |
|---|---|
| “khoảng 3 giờ” ([`test_calc_model.py`](../../tests/test_calc_model.py)) | Số ước lượng chưa phải thời lượng chắc chắn |
| Thêm ca hoặc phụ cấp 20.000 đồng ([`test_calc_model.py`](../../tests/test_calc_model.py)) | Còn dữ kiện có thể làm đổi đáp số |
| Lương tháng, lương ngày hoặc giá sản phẩm ([`test_calc_model.py`](../../tests/test_calc_model.py)) | Thiếu đúng đơn giá giờ |
| Chưa rõ ca ban ngày trước đêm ngày thường ([`test_calculator.py`](../../tests/test_calculator.py)) | Thiếu dữ kiện chọn hệ số |
| Câu nói về hai người hoặc thời gian làm ở hai công ty ([`test_calc_inputs.py`](../../tests/test_calc_inputs.py)) | Có thể trộn dữ kiện của các trường hợp khác nhau |

[`second`](../../src/rag/calc_routing.py) giữ nguyên lần đọc đầu nếu lý do nghi ngờ thuộc `STOPS`.
Khi nghi ngờ, [`ModelRouter._calculation`](../../src/rag/model_router.py) còn xóa nhóm giá trị không đáng tin để lượt sau không tái sử dụng.
Từ chối quá nhiều làm hệ thống hỏi lại cả câu đã đủ số. Đây chính là lỗi mà thí nghiệm sau phát hành tìm cách giảm.

## Kiểm nguồn trước khi trả tiền hoặc số ngày

Tính đúng số chưa đủ nếu quy định đi kèm bị đổi hoặc không còn trong kho.
[`Calculator._check_basis`](../../src/rag/calculator.py) lấy từng phiên bản cần dùng, kiểm hiệu lực, số hiệu, đường dẫn, ngày xác minh và mã băm nguyên văn.
Mã băm là chuỗi tính từ nội dung để phát hiện chữ đã thay đổi.
Nếu có cổng kiểm điều kiện, [`Calculator.calculate`](../../src/rag/calculator.py) gọi [`L4Gate.review_versions`](../../src/rag/l4.py) trước khi trả kết quả.

**Ví dụ minh họa.** Phép năm đủ 12 tháng cần 3 phiên bản căn cứ. Nếu kho chỉ có 2, hàm vẫn tính số ngày trước khi kiểm căn cứ, rồi dừng mà không trả kết quả.
Thiếu phiên bản dẫn đến `legal_basis_unavailable`. Nguồn quá cũ dẫn đến `legal_basis_stale`.
Trong [`calculator.py`](../../src/rag/calculator.py), `CalculationResult` lưu đầu vào, công thức, kết quả, đơn vị, phiên bản quy tắc và trích dẫn.
[`basis_chunks`](../../tests/test_calculator.py) dựng chữ giả để thử cơ chế. Kiểm thử số học không chứng nhận luật đã được chuyên gia duyệt.

## Kết quả trước và sau khi sửa bộ đọc

Theo [`blind_d43.md`](../blind_d43.md), bản thi cuối không đưa câu nào trong **3 câu tính** của Blind Test đến bộ tính. Cả hai bên chấm đều ghi **0/3 câu thành công trọn vẹn**.
Ở thử nghiệm hỏi lại sau phát hành trong [`ask_back_d45.md`](../ask_back_d45.md), cũng chỉ có **0/12** câu tính đi tới bộ tính.
Đó là hai bộ khác nhau. Đợt sửa kế tiếp giữ nguyên công thức và thay cách đọc đầu vào.

| Bộ mới theo [`calculation_d45.md`](../calculation_d45.md) | Tính đúng trước → sau | Tính sai trước → sau | Đạt tiêu chí? |
|---|---|---|---|
| Bộ 1, 77 câu ([`calculation_d45.md`](../calculation_d45.md)) | 6/45 → 12/45 | 1 → 1 | Có |
| Bộ 2, 87 câu ([`calculation_d45.md`](../calculation_d45.md)) | 10/45 → 31/45 | 1 → 4 | Không |
| Bộ 3, 89 câu ([`calculation_d45.md`](../calculation_d45.md)) | 6/45 → 36/45 | 1 → 1 | Có |

Cột “tính đúng” xét 45 câu cần tính mỗi bộ. Cột “tính sai” xét cả bộ, gồm sai số tiền hay số ngày và cả việc đưa số khi cần hỏi lại hoặc chỉ giải thích quy tắc.
Ở bộ 3, [`calculation_d45.json`](../calculation_d45.json) ghi **1 lần tính sai** trong 32 câu cần hỏi lại. Không lần nào thuộc **45 câu đủ dữ kiện**.
Trong 9 câu đủ dữ kiện còn bỏ lỡ, **8 câu** bị hỏi lại và **1 câu** nhận lời giải thích theo [`calculation_d45.md`](../calculation_d45.md).
Chỉ bộ cuối đánh giá bản sửa ở thời điểm chốt lượt đo đó. Các bộ trước đã giúp chọn cách sửa.

Sau lần đo thứ ba, nhóm sửa lỗi đọc “chưa tròn một năm” thành **12 tháng** và sửa cách xử lý hội thoại theo [`calculation_d45.md`](../calculation_d45.md).
Khi chạy lại bộ 3 qua hội thoại, số câu tính đúng tăng từ 5 lên 36 theo [`calculation_d45.md`](../calculation_d45.md).
Đây là kiểm tra lại trên đề cũ. Không thay điểm Blind hoặc coi đó là phép đo độc lập.
AI, tức trí tuệ nhân tạo, soạn câu và nhãn. Chưa có chuyên gia pháp luật kiểm tra.

## Tự kiểm tra

<details><summary>Vì sao không mặc định chưa làm thêm ban ngày khi tính đêm ngày thường?</summary>

Dữ kiện này thay mức nhân trong phần cộng thêm. Chưa biết và đã xác nhận không làm là hai trạng thái khác nhau.
</details>

<details><summary>Khi tính phép chưa đủ năm, cộng thâm niên trước hay sau khi nhân tỷ lệ?</summary>

[`_annual_leave`](../../src/rag/calculator.py) cộng ngày cơ bản với ngày thâm niên trước, sau đó nhân tỷ lệ tháng được tính.
</details>

<details><summary>Tại sao tháng trong cụm lương bình quân không được đưa vào thời gian hưởng trợ cấp?</summary>

Đó là kỳ lấy mức lương. Thời gian hưởng là số tháng còn được tính sau các khoản loại trừ.
</details>

<details><summary>Mô hình chép đúng số tiền đã đủ để dùng làm lương giờ chưa?</summary>

Chưa. Cần kiểm đơn vị và hoàn cảnh. Giá theo sản phẩm hoặc lương tháng không phải đơn giá giờ.
</details>

<details><summary>Vì sao nhiều câu tính đúng hơn dù công thức giữ nguyên?</summary>

Bộ đọc nhận ra thêm cách viết tiền và thời gian. Nhiều câu đủ dữ kiện đến được hàm tính hơn, dù hệ thống vẫn có thể chọn sai đầu vào.
</details>

Trước · [`05-tra-loi-va-kiem-chung.md`](05-tra-loi-va-kiem-chung.md) | Tiếp · [`07-danh-gia.md`](07-danh-gia.md)
