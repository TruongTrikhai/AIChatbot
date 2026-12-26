"""Third router call: is the answer in the law, or only in the user's own papers?

A closed choice between two words. The first two calls also see such papers, but they have to
pick among many labels and miss half of the questions written by someone else.
"""

GRAMMAR = 'root ::= "luat" | "giay_to"'
SYSTEM = """Người dùng hỏi một trợ lý chỉ có các văn bản luật lao động và bảo hiểm Việt Nam. Trợ lý không có bất kỳ giấy tờ nào của công ty hoặc của người hỏi. Không trả lời câu hỏi. Chỉ chọn một từ:
giay_to: điều cần biết là nội dung cụ thể mà chỉ công ty hoặc người hỏi mới có, ví dụ con số, ngày, tên hoặc mức ghi trong hợp đồng, nội quy, thỏa ước, quy chế, thông báo, lịch, danh sách, bảng, email hay lời hứa riêng. Người khác ở công ty khác sẽ có đáp án khác.
luat: luật có quy tắc chung để trả lời, kể cả khi câu nhắc tới hợp đồng, nội quy, thỏa ước hay thông báo của công ty. Gồm câu hỏi công ty có được làm vậy không, giấy tờ đó phải có gì, có hiệu lực không, thời hạn hoặc mức theo luật, và câu chỉ thiếu vài dữ kiện cá nhân."""
# Invented for this prompt. None comes from Dev or a question file.
SHOTS = (
    ("Căng tin công ty tôi mở cửa lúc mấy giờ?", "giay_to"),
    ("Công ty có được bắt nhân viên ăn ở căng tin không?", "luat"),
    ("Hợp đồng của tôi ghi lương cơ bản bao nhiêu? Tôi quên mất rồi.", "giay_to"),
    ("Hợp đồng của tôi ghi lương thấp hơn lương tối thiểu thì có hiệu lực không?", "luat"),
    ("Sếp hứa trong cuộc họp là tháng nào sẽ tăng lương cho tổ tôi?", "giay_to"),
    ("Sếp hứa tăng lương mà không làm thì tôi khiếu nại ở đâu?", "luat"),
    ("Theo bảng xếp loại của phòng tôi thì loại B được cộng mấy phần trăm?", "giay_to"),
    ("Nội quy công ty tôi bắt nộp phạt khi làm mất thẻ, như vậy có đúng không?", "luat"),
    ("Tôi muốn nghỉ việc thì phải báo trước mấy ngày?", "luat"),
    ("Danh sách đi khám sức khỏe đợt này có tên tôi không?", "giay_to"),
    ("Công ty phải khám sức khỏe cho tôi mấy lần một năm?", "luat"),
    ("Thỏa ước tập thể phải gửi cho cơ quan nào?", "luat"),
)


def render(record):
    messages = [dict(role="system", content=SYSTEM)]
    for question, place in SHOTS:
        messages += [dict(role="user", content=question), dict(role="assistant", content=place)]
    return messages + [dict(role="user", content=record["question"])]
