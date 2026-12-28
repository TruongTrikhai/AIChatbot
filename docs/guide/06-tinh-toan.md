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
[Bài thi cuối](../blind_d43.md) ghi một câu trợ cấp ra đúng số bằng đường viết nhưng trượt yêu cầu về hành động.

## Chọn quy tắc theo ngày và theo phiên bản

Một phép nhân đúng có thể dựa trên công thức chưa được hỗ trợ ở ngày cần xét.
**Versioned rule** là quy tắc có mã phiên bản, khoảng áp dụng và bộ căn cứ cụ thể.
Phiên bản công thức và phiên bản văn bản pháp luật được lưu riêng.

[`test_overtime_date_boundary`](../../tests/test_calculator.py) dùng cùng dữ kiện làm thêm.
Ngày **30/06/2024** nhận `rule_not_valid_for_date`. Ngày **01/07/2024** trả **300.000 đồng** trên kho giả của kiểm thử.
Mốc này mô tả giới hạn của ứng dụng. Không thể suy ra trước đó người lao động không có quyền lợi.

| Mã trong [`RULE_SPECS`](../../src/rag/calculator.py) | Phiên bản và ngày bắt đầu | Kết quả |
|---|---|---|
| `overtime` | [`d24-2`, 01/07/2024](../../src/rag/calculator.py) | Tiền lương làm thêm theo giờ |
| `annual_leave` | [`d24-1`, 01/02/2021](../../src/rag/calculator.py) | Số ngày làm việc được nghỉ |
| `severance` | [`d24-1`, 01/02/2021](../../src/rag/calculator.py) | Tiền trợ cấp thôi việc |

[`RuleSpec`](../../src/rag/calculator.py) ghi dữ kiện, đơn vị, cách làm tròn, công thức, chủ đề, giả định và mã căn cứ.
Các mục trên đều có `valid_to=None`, nghĩa là chưa đặt ngày dừng.
[`Calculator.spec`](../../src/rag/calculator.py) chỉ nhận mã có sẵn. `_precondition` kiểm ngày theo khoảng nửa mở và phạm vi chủ đề trong [danh mục](../../configs/legal_manifest.yaml).
Nếu không truyền `query_date`, hàm dùng ngày áp dụng để kiểm độ mới. [`Baseline._execute`](../../src/rag/baseline.py) truyền riêng ngày hỏi.

Có hai chỗ cần đọc thêm ngoài bản mô tả `required_inputs`.

- Phép năm cho phép truyền số năm tròn thay số ngày thâm niên theo [`AnnualLeaveInputs`](../../src/rag/calculator.py).
- Làm thêm đêm ngày thường cần biết trước đó có làm thêm ban ngày cùng ngày không theo [`OvertimeInputs`](../../src/rag/calculator.py).

[`test_rule_dossiers_are_complete_and_allowlisted`](../../tests/test_calculator.py) kiểm danh sách quy tắc và trường mô tả.
Thêm văn bản mới vào kho không tự tạo công thức mới. Người bảo trì vẫn phải kiểm các hệ số và cập nhật mã.

## Giữ đúng phần thập phân

Kiểu `float` lưu số thực dạng nhị phân. Một số phân số thập phân quen thuộc không thể biểu diễn chính xác ở dạng này.
**Decimal** là kiểu số thập phân của Python, thích hợp khi cần đặt rõ quy tắc làm tròn tiền.
Tạo giá trị từ chuỗi giữ đúng các chữ số đầu vào.

**Ví dụ minh họa.** Với số dương 10,005, làm tròn đến phần trăm đơn vị theo cách nửa làm tròn lên cho 10,01.
Nếu cắt thành 10,00 trước khi nhân 2 thì được 20,00. Giữ số gốc đến sau phép nhân cho 20,01.

[`_money`](../../src/rag/calculator.py) dùng `quantize`, thao tác đưa kết quả về độ chính xác đã chọn, với [`ROUND_HALF_UP` tới 0,01 đơn vị](../../src/rag/calculator.py).
Khi nằm đúng giữa hai mức, cách này chọn mức xa số không hơn.
Mã dùng cùng cách cho tiền và ngày phép. Đây là quy ước của ứng dụng.
Các phép chia vô hạn vẫn chịu giới hạn độ chính xác của Decimal. Mã không chủ động làm tròn từng hệ số trung gian.

[`test_overtime_decimal_rounding_has_no_float_drift`](../../tests/test_calculator.py) dùng **33.333 đồng/giờ** và **1,333 giờ** ban ngày thường.
Kết quả lưu là [`66649.33`, hiển thị `66.649,33`](../../tests/test_calculator.py).
[`_plain`](../../src/rag/calculator.py) bỏ số không dư ở cuối phần lẻ. `_grouped` thêm dấu tách hàng nghìn và đổi dấu thập phân khi trình bày.

[`bounded_positive_decimal`](../../src/rag/fact_extraction.py) yêu cầu số dương hữu hạn, tối đa **15 chữ số** và **4 chữ số sau dấu thập phân**, kèm kiểm giới hạn giá trị.
[`test_facts_rejects_bad_overtime_values`](../../tests/test_calculator.py) thử số âm, số không hợp lệ và hệ số nhập sai dạng.
Đúng kiểu số vẫn chưa đủ. Đơn giá giờ và lương tháng đều có thể là Decimal dương.

## Làm thêm giờ

Cùng đơn giá và thời lượng, ngày thường, ngày nghỉ hằng tuần và ngày lễ có hệ số khác nhau.
Làm thêm ban đêm còn phụ thuộc mức dùng để tính phần cộng thêm.
Cần xác định đúng ca mà người dùng muốn tính.

### Đầu vào và công thức

| Trường của [`OvertimeInputs`](../../src/rag/calculator.py) | Ý nghĩa |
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
| [Ngày thường, chưa làm thêm ban ngày](../../src/rag/calculator.py) | 1,5 | 1,0 |
| [Ngày thường, đã làm thêm ban ngày](../../src/rag/calculator.py) | 1,5 | 1,5 |
| [Ngày nghỉ hằng tuần](../../src/rag/calculator.py) | 2,0 | 2,0 |
| [Ngày lễ, Tết hoặc nghỉ có hưởng lương](../../src/rag/calculator.py) | 3,0 | 3,0 |

- Ban ngày tính `w × d × h` theo [`DAY_FACTOR`](../../src/rag/calculator.py).
- Ban đêm tính [`w × (d + 0,3 + 0,2 × p) × h`](../../src/rag/calculator.py).
- Phần [20%](../../src/rag/calculator.py) nhân riêng với `p`. Cộng thẳng các tỷ lệ sẽ sai khi `p` khác một.

### Tính tay ca ngày và ca đêm

[`test_overtime_rates`](../../tests/test_calculator.py) cho đơn giá **80.000 đồng/giờ**, thời lượng **2,5 giờ**.
Dùng [các hệ số ban ngày](../../src/rag/calculator.py) với đúng dữ kiện kiểm thử.

| Loại ngày | Phép tính đối chiếu [kết quả kiểm thử](../../tests/test_calculator.py) |
|---|---|
| Ngày thường | `80.000 × 1,5 × 2,5 = 300.000` đồng |
| Nghỉ hằng tuần | `80.000 × 2 × 2,5 = 400.000` đồng |
| Ngày lễ | `80.000 × 3 × 2,5 = 600.000` đồng |

Bây giờ dùng [`test_overtime_ordinary_night_depends_on_prior_daytime`](../../tests/test_calculator.py) với **50.000 đồng/giờ**, **2 giờ ban đêm ngày thường**.

**Ví dụ minh họa.** Thay dữ kiện của kiểm thử vào [công thức đêm](../../src/rag/calculator.py).

- Chưa làm thêm ban ngày, hệ số `1,5 + 0,3 + 0,2 × 1 = 2`. Tiền là `50.000 × 2 × 2 = 200.000` đồng.
- Đã làm thêm ban ngày, hệ số `1,5 + 0,3 + 0,2 × 1,5 = 2,1`. Tiền là `50.000 × 2,1 × 2 = 210.000` đồng.
- Khoản chênh 10.000 đồng đến từ cách chọn `p`. Số giờ ca đêm giữ nguyên.

Cả hai đáp số [200.000 và 210.000 đồng](../../tests/test_calculator.py) đều là kết quả mong đợi của kiểm thử.
Với cùng lương và thời lượng, [`test_overtime_weekly_rest_and_holiday_night_need_no_prior_fact`](../../tests/test_calculator.py) đòi **270.000 đồng** cho đêm nghỉ tuần và **390.000 đồng** cho đêm ngày lễ.
Hai loại ngày này không cần hỏi trạng thái làm thêm trước đó.

[`Calculator._overtime`](../../src/rag/calculator.py) chọn căn cứ ban ngày, đúng điểm theo loại ngày và thêm nhóm căn cứ đêm nếu cần.
Thiếu thông tin làm thêm trước đó của đêm ngày thường, mã trả `missing_calculation_inputs`.
Giá trị `None` nghĩa là chưa biết. Thay bằng `False` sẽ tự chọn mức thấp hơn.

Theo [giả định của quy tắc](../../src/rag/calculator.py), kết quả chưa gồm lương ngày nghỉ lễ, Tết, ngày nghỉ có hưởng lương hay thỏa thuận trả cao hơn.
Mã chưa có công thức theo sản phẩm.
[`OvertimeInputs`](../../src/rag/calculator.py) cho số giờ dương đến **24**, trong khi [bộ đọc câu](../../src/rag/calc_inputs.py) dùng `LONGEST = 12` và kiểm đơn giá trong **5.000 đến 2.000.000 đồng/giờ**.
Đây là giới hạn kỹ thuật ở hai tầng. Không dùng chúng để kết luận ca làm hợp pháp.

## Nghỉ hằng năm

Để tính phép, cần tách thời gian được tính trong năm đang xét khỏi thâm niên đã tích lũy ở cùng nơi làm việc.
Nhầm hai đại lượng này có thể vừa tính sai tỷ lệ năm vừa cộng sai ngày tăng thêm.

[`BASE_LEAVE_DAYS`](../../src/rag/calculator.py) ánh xạ nhóm `category` sang số ngày cơ bản.

| Nhóm | Số ngày cơ bản |
|---|---|
| `normal`, điều kiện bình thường | [12](../../src/rag/calculator.py) |
| `hazardous`, nặng nhọc, độc hại, nguy hiểm | [14](../../src/rag/calculator.py) |
| `especially_hazardous`, đặc biệt nặng nhọc, độc hại, nguy hiểm | [16](../../src/rag/calculator.py) |
| `minor_or_disabled`, chưa thành niên hoặc khuyết tật | [14](../../src/rag/calculator.py) |

[`AnnualLeaveInputs.extra_days`](../../src/rag/calculator.py) lấy `completed_years // 5`, tức chia số năm tròn cho **5** rồi bỏ phần dư.
Có thể truyền trực tiếp `seniority_days`. Nếu truyền cả hai, chúng phải nhất quán.
[`Calculator._annual_leave`](../../src/rag/calculator.py) cộng ngày cơ bản và ngày thâm niên trước.
Nếu đủ [12 tháng](../../src/rag/calculator.py), dùng nguyên tổng. Nếu chưa đủ, nhân với số tháng được tính rồi chia [12](../../src/rag/calculator.py).

### Tính tay từng trường hợp

**Ví dụ minh họa.** Dùng các đầu vào trong [`test_annual_leave_values_and_boundaries`](../../tests/test_calculator.py) và [cách tính thâm niên](../../src/rag/calculator.py).

- Làm việc nặng nhọc, đủ 12 tháng trong năm, đã tròn 11 năm. Ngày thâm niên là `11 // 5 = 2`. Kết quả `14 + 2 = 16` ngày.
- Cùng nhóm nghề, mới có 6 tháng được tính và 0 năm tròn. Kết quả `(14 + 0) × 6 / 12 = 7` ngày.
- Nếu chỉ có 1 tháng, kết quả trước làm tròn là `14/12` ngày. Quy ước của ứng dụng cho `1,17` ngày.

[Kiểm thử](../../tests/test_calculator.py) xác nhận lần lượt **16**, **7** và **1,17 ngày**.
Khi tính theo tỷ lệ, [`_annual_leave`](../../src/rag/calculator.py) thêm `LEAVE_PART_BASIS` vào căn cứ dùng cho cả năm.
Số ngày lẻ là giá trị chương trình trả. Nó chưa mô tả cách đơn vị sắp lịch nghỉ.

[`AnnualLeaveInputs`](../../src/rag/calculator.py) nhận **1 đến 12 tháng**, **0 đến 80 năm tròn** hoặc **0 đến 60 ngày thâm niên**.
[`test_annual_leave_requires_seniority_input_and_rejects_conflicts`](../../tests/test_calculator.py) chặn trường hợp khai **6 năm** nhưng **0 ngày thâm niên**.
Hàm tính không tự suy ra tháng được tính từ mọi loại nghỉ không lương.
[Phần ghi chú](../../src/rag/calculator.py) còn loại trừ ngày tăng thêm theo quy định riêng của ngành nghề.

## Trợ cấp thôi việc

Tổng thời gian làm việc có thể chứa thời gian đã tham gia bảo hiểm thất nghiệp, viết tắt là BHTN, hoặc thời gian đã được chi trả.
Dùng tổng số tháng thay thời gian còn được tính có thể làm số tiền tăng sai.
Cũng cần tách câu hỏi đủ điều kiện hưởng khỏi câu hỏi số tiền khi đã đủ điều kiện.

[`SeveranceInputs`](../../src/rag/calculator.py) nhận `eligible=True`, tức bên gọi xác nhận đủ điều kiện, `net_months` là số tháng được tính và `average_salary_6_months` là lương bình quân [6 tháng](../../src/rag/calculator.py).
Bộ tính chấp nhận [0 đến 600 tháng](../../src/rag/calculator.py). Nó không tự xác minh hồ sơ từ thâm niên hay lương.

[`Calculator._severance`](../../src/rag/calculator.py) dùng `divmod`, hàm trả thương nguyên và số dư.

```python
        years, extra = divmod(inp.net_months, 12)
        extra_years = Decimal(0) if extra == 0 else (Decimal("0.5") if extra <= 6 else Decimal(1))
        counted_years = Decimal(years) + extra_years
        raw = counted_years * (inp.average_salary_6_months / 2)
        result = _money(raw)
```

Không có tháng lẻ thì không cộng. [Từ 1 đến 6 tháng lẻ cộng nửa năm, trên 6 tháng lẻ cộng một năm](../../src/rag/calculator.py).
Sau đó lấy số năm quy đổi nhân [50% lương bình quân](../../src/rag/calculator.py).
Quy đổi tháng là một phần công thức. Nó diễn ra trước thao tác làm tròn số tiền.

### Tính tay thời gian và số tiền

[`test_words_become_numbers`](../../tests/test_calc_model.py) dùng câu thỏa thuận nghỉ, làm **8 năm 8 tháng**, đóng BHTN **6 năm**, lương bình quân **8 triệu đồng**.
Kiểm thử bộ đọc yêu cầu số tháng còn lại là [32](../../tests/test_calc_model.py).

**Ví dụ minh họa.** Tách riêng phép đổi tháng của câu trên.

- Tổng thời gian `8 × 12 + 8 = 104` tháng.
- Đã đóng BHTN `6 × 12 = 72` tháng. Còn `104 − 72 = 32` tháng.
- Với 32 tháng, `divmod(32, 12)` cho 2 năm và 8 tháng lẻ. Quy đổi thành 3 năm.
- Nếu dùng đúng mức lương 8 triệu của câu, phép nhân là `3 × 0,5 × 8.000.000 = 12.000.000` đồng.

Đáp số ở dòng cuối là phép tính minh họa theo [`_severance`](../../src/rag/calculator.py). Kiểm thử bộ đọc chỉ kiểm đầu vào.
Để kiểm riêng hàm tính, [`test_severance_thresholds`](../../tests/test_calculator.py) dùng lương bình quân **7.000.000 đồng** và xác nhận đủ điều kiện.

| Thời gian đã trừ | Cách tính theo [công thức](../../src/rag/calculator.py) | Đáp số trong [kiểm thử](../../tests/test_calculator.py) |
|---|---|---|
| 0 tháng | Không có năm tính trợ cấp | 0 đồng |
| 6 tháng | Nửa năm nhân nửa tháng lương | 1.750.000 đồng |
| 7 tháng | Một năm nhân nửa tháng lương | 3.500.000 đồng |
| 32 tháng | Ba năm nhân nửa tháng lương | 10.500.000 đồng |

[`test_severance_rounds_only_at_the_end`](../../tests/test_calculator.py) còn dùng **6 tháng** và lương **7.000.001 đồng**, kết quả **1.750.000,25 đồng**.
Làm tròn nửa tháng lương trước sẽ làm mất phần lẻ.
[`_severance`](../../src/rag/calculator.py) ghi rõ phạm vi là trợ cấp thôi việc. Trợ cấp mất việc làm cần quy tắc khác.

## Đọc dữ kiện từ câu tự nhiên

Con số có thể là thời lượng, giờ trên đồng hồ, lương hay ngày tháng.
Để tránh lấy nhầm, mã thử các cụm từ cố định trước. Khi chưa đủ, nó có thể nhờ mô hình chép phần chứa dữ kiện.
Python vẫn chuyển chữ thành số và quyết định có dùng hay không.

### Đọc theo mẫu

[Kiểm thử `calc_inputs`](../../tests/test_calc_inputs.py) có cách viết **62k5** và yêu cầu đọc thành **62.500 đồng**.
Cũng trong [kiểm thử ấy](../../tests/test_calc_inputs.py), “từ 22h đến 23h30 đêm Quốc khánh 2/9” phải cho **1,5 giờ**.
Chữ số trong ngày lễ không được cộng vào thời lượng.

[`_prepare`](../../src/rag/calc_inputs.py) chuẩn hóa viết tắt, số bằng chữ, tiền viết gọn và khoảng giờ.
[`read`](../../src/rag/calc_inputs.py) tạo `Reading`, bản ghi gồm dữ kiện, trường thiếu, lý do nghi ngờ và số chưa giải thích được.
Các hàm đọc chuyên biệt xử lý ngữ cảnh.

- [`_overtime`](../../src/rag/calc_inputs.py) ghép tiền với đơn vị giờ và tách mệnh đề nói về ca trước.
- [`_annual_leave`](../../src/rag/calc_inputs.py) phân biệt tháng trong năm và năm thâm niên.
- [`_severance`](../../src/rag/calc_inputs.py) tách kỳ bình quân lương ra khỏi thời gian làm việc, nhận thời gian đã được chốt hoặc trừ thời gian đóng BHTN khi đủ thông tin.

Bộ đọc có thể đặt `eligible=True` theo cụm từ như thỏa thuận nghỉ khi qua các điều kiện kiểm tra.
Việc chấp nhận lời kể ở đây không tương đương xác minh pháp lý.
Nếu hiệu thời gian làm và thời gian đóng không dương, [`_severance` của bộ đọc](../../src/rag/calc_inputs.py) báo nghi ngờ dù [hàm tính](../../src/rag/calculator.py) chấp nhận đầu vào đã xác nhận bằng **0 tháng**.
Trường hợp đã nhận trợ cấp trước đây không được tự động trừ tiếp theo [báo cáo sửa bước đọc](../calculation_d45.md).

### Nhờ mô hình chép chữ khi mẫu chưa đủ

Trong [`test_a_figure_the_user_did_not_write_is_dropped`](../../tests/test_calc_model.py), người dùng ghi **50.000 đồng** và **3 giờ**.
Nếu mô hình trả **60.000 đồng** hoặc **4 giờ**, mã bỏ giá trị không có trong câu.
Như vậy mô hình không thể tự thay số chỉ bằng việc trả đúng tên trường.

[`calc_routing.second`](../../src/rag/calc_routing.py) chỉ thử đọc thêm khi còn thiếu, có số và không thuộc nhóm phải dừng.
[`ModelRouter._numbers`](../../src/rag/model_router.py) gọi [Qwen2.5-7B](../calculation_d45.md) với mẫu [`render` và `grammar`](../../src/rag/calc_model.py).
**Grammar** là ràng buộc cấu trúc đầu ra. Trường tiền và thời lượng yêu cầu chép chữ, trường phân loại yêu cầu chọn nhãn hoặc `khong_noi`.

[`_values`](../../src/rag/calc_model.py) nhận cụm đã chuẩn hóa nếu tìm thấy trong câu, hoặc nếu cụm chứa đúng một giá trị cùng loại có mặt trong câu.
Vì thế “chép nguyên văn” là yêu cầu với mô hình. Kiểm tra của mã cũng cho phép cách viết tương đương về số.
[`facts`](../../src/rag/calc_model.py) kiểm các dấu hiệu cho lựa chọn, đổi đơn vị và tìm số thừa.
[`test_choices_need_words_in_the_question`](../../tests/test_calc_model.py) cho thấy “lương giờ ban ngày” chưa chứng minh ca làm thêm diễn ra ban ngày.

[`inputs` và `second`](../../src/rag/calc_routing.py) đối chiếu cách đọc mới với dữ kiện đã biết.
Nếu hai cách đọc xung đột, mã không lấy bản mới thay phần chắc chắn.
[`rescued`](../../src/rag/calc_routing.py) còn thử nhận lại nhu cầu tính khi lượt định tuyến ban đầu đi lạc.
[`ModelRouter._calculation`](../../src/rag/model_router.py) ưu tiên trường đã xác nhận, kiểm `absent` và `unused` rồi mới chuyển sang tính.

### Khi nào nên hỏi lại?

| Dấu hiệu trong kiểm thử | Vì sao chặn |
|---|---|
| [“khoảng 3 giờ”](../../tests/test_calc_model.py) | Số ước lượng chưa phải thời lượng chắc chắn |
| [Thêm ca hoặc phụ cấp 20.000 đồng](../../tests/test_calc_model.py) | Còn dữ kiện có thể làm đổi đáp số |
| [Lương tháng, lương ngày hoặc giá sản phẩm](../../tests/test_calc_model.py) | Thiếu đúng đơn giá giờ |
| [Chưa rõ ca ban ngày trước đêm ngày thường](../../tests/test_calculator.py) | Thiếu dữ kiện chọn hệ số |
| [Nhiều người, đổi việc hoặc hoàn cảnh nằm ngoài mẫu](../../tests/test_calc_inputs.py) | Có thể trộn dữ kiện của các trường hợp khác nhau |

[`STOPS` và `second`](../../src/rag/calc_routing.py) không cho lần đọc bổ sung vượt qua các tình huống đã đánh dấu phải dừng.
Khi nghi ngờ, [`ModelRouter._calculation`](../../src/rag/model_router.py) còn xóa nhóm giá trị không đáng tin để lượt sau không tái sử dụng.
Từ chối quá nhiều làm hệ thống hỏi lại cả câu đã đủ số. Đây chính là lỗi mà thí nghiệm sau phát hành tìm cách giảm.

## Kiểm nguồn trước khi trả tiền hoặc số ngày

Tính đúng số chưa đủ nếu quy định đi kèm bị đổi hoặc không còn trong kho.
[`Calculator._check_basis`](../../src/rag/calculator.py) lấy từng phiên bản cần dùng, kiểm hiệu lực, số hiệu, đường dẫn, ngày xác minh và mã băm nguyên văn.
Mã băm là chuỗi tính từ nội dung để phát hiện chữ đã thay đổi.
Nếu có cổng kiểm điều kiện, [`Calculator.calculate`](../../src/rag/calculator.py) gọi [`L4Gate.review_versions`](../../src/rag/l4.py) trước khi trả kết quả.

**Ví dụ minh họa.** Một phép tính cần 3 phiên bản nhưng kho chỉ có 2. Phép nhân vẫn có thể chạy, song hàm không trả số cho người dùng.
Thiếu phiên bản dẫn đến `legal_basis_unavailable`. Nguồn quá cũ dẫn đến `legal_basis_stale`.
[`CalculationResult`](../../src/rag/calculator.py) lưu số liệu đầu vào, công thức, kết quả, đơn vị, phiên bản quy tắc và trích dẫn.
[`basis_chunks`](../../tests/test_calculator.py) dựng chữ giả để thử cơ chế. Kiểm thử số học không chứng nhận luật đã được chuyên gia duyệt.

## Kết quả trước và sau khi sửa bộ đọc

[Bài thi Blind](../blind_d43.md) ghi **0/3 câu tính thành công trọn vẹn** theo cả hai người chấm.
[Thử nghiệm hỏi lại sau phát hành](../ask_back_d45.md) còn ghi **0/12** câu tính đi tới bộ tính.
Đó là hai bộ khác nhau. Đợt sửa kế tiếp giữ nguyên công thức và thay cách đọc đầu vào.

| Bộ mới theo [báo cáo tính toán](../calculation_d45.md) | Tính đúng trước → sau | Tính sai trước → sau | Đạt tiêu chí? |
|---|---|---|---|
| [Bộ 1, 77 câu](../calculation_d45.md) | 6/45 → 12/45 | 1 → 1 | Có |
| [Bộ 2, 87 câu](../calculation_d45.md) | 10/45 → 31/45 | 1 → 4 | Không |
| [Bộ 3, 89 câu](../calculation_d45.md) | 6/45 → 36/45 | 1 → 1 | Có |

“Tính sai” gồm cả đưa số khi cần hỏi lại hoặc chỉ giải thích quy tắc.
[Bảng chi tiết bộ 3](../calculation_d45.json) đặt **1 lần tính sai** ở nhóm cần hỏi lại, không thuộc nhóm **45 câu đủ dữ kiện**.
Trong [9 câu đủ dữ kiện còn bỏ lỡ](../calculation_d45.md), **8 câu** bị hỏi lại và **1 câu** nhận lời giải thích.
Chỉ bộ cuối đánh giá bản sửa ở thời điểm chốt lượt đo đó. Các bộ trước đã giúp chọn cách sửa.

[Sau khi xem kết quả](../calculation_d45.md), nhóm sửa lỗi hiểu “chưa tròn một năm” thành đủ **12 tháng** và sửa đường hội thoại.
Chạy lại trên chính bộ đã xem cho [36 câu tính đúng qua hội thoại so với 5 trước đó](../calculation_d45.md).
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

[Trước · Trả lời và kiểm chứng](05-tra-loi-va-kiem-chung.md) | [Tiếp · Đánh giá](07-danh-gia.md)
