from datetime import date
import re
from unittest.mock import Mock

import pytest

from src.rag.accents import Accents, missing, plain
from src.rag.baseline import Baseline

BARE = 'Cong ty "ABC" tra luong thu viec 85% co dung khong?'
MARKED = 'Công ty "ABC" trả lương thử việc 85% có đúng không?'
LAW = ["Công ty trả lương thử việc.", "Thứ hai, công ty trả lương.", "Tiền lương thử việc có đúng không"]


@pytest.fixture(scope="module")
def words():
    return Accents(LAW, [])


def test_word_triples_give_a_first_version(words):
    assert words.draft(BARE) == MARKED
    assert plain(MARKED) == BARE


def test_the_model_corrects_it(words):
    read = Mock(return_value=MARKED.replace("thử", "thứ"))
    assert words.restore(BARE, read) == MARKED.replace("thử", "thứ")
    assert MARKED in read.call_args.args[0][-1]["content"]


@pytest.mark.parametrize("reply", ["", MARKED.replace("85", "80"), MARKED + " Có.", MARKED.replace("trả", "nợ")])
def test_a_changed_word_or_number_is_refused(words, reply):
    assert words.restore(BARE, lambda *_: reply) == MARKED


@pytest.mark.parametrize("text", [MARKED, "Toi muon hỏi ve luong", "Hi", "85% ?", BARE * 20])
def test_other_text_is_not_sent(words, text):
    read = Mock()
    assert words.restore(text, read) == text
    read.assert_not_called()


def test_the_currency_sign_does_not_count_as_a_mark():
    assert missing("luong gio cua em la 51.500đ") and not missing("luong đ cua em la gi")


def test_grammar_only_offers_known_spellings(words):
    root = words.grammar(BARE).removeprefix("root ::= ")
    pattern = "".join(
        re.escape(part[1:-1].replace('\\"', '"')) if part[0] == '"' else part
        for part in re.findall(r'"(?:\\.|[^"\\])*"|[()|]', root)
    )
    assert re.fullmatch(pattern, MARKED) and re.fullmatch(pattern, MARKED.replace("thử", "thứ"))
    assert not re.fullmatch(pattern, MARKED.replace("85", "80")) and not re.fullmatch(pattern, BARE)


def test_shipped_samples_cover_everyday_words():
    assert Accents([]).draft("toi muon nghi viec thi phai bao truoc bao lau") == (
        "tôi muốn nghỉ việc thì phải báo trước bao lâu"
    )


def test_pipeline_routes_the_marked_question():
    pipeline = Baseline(Mock(change_dates=(), chunks={}), Mock(), Mock(), read=lambda *_: "Tôi muốn hỏi về hộ chiếu")
    pipeline.router = Mock(manifest=pipeline.router.manifest)
    pipeline.router.route.side_effect = RuntimeError("routed")
    with pytest.raises(RuntimeError, match="routed"):
        pipeline.run("Toi muon hoi ve ho chieu", date(2026, 7, 21))
    assert pipeline.router.route.call_args.args[0] == "Tôi muốn hỏi về hộ chiếu"
