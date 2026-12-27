"""Put the marks back on a question typed without them ("nghi thai san" → "nghỉ thai sản").

Search and routing expect marked text. Word triples counted in the law and in sample questions
give a first version, which knows the legal terms. The local model then corrects it from the
meaning of the sentence. Its grammar repeats the user's text and only lets it choose among
existing spellings of each word, so it cannot change a word, a number or a name.
"""

from collections import Counter, defaultdict
import math
from pathlib import Path
import re
import unicodedata

SAMPLES = Path("configs/accent_samples.txt")
SAMPLE_WEIGHT = 5  # Users write like the samples, but the law is about 40 times longer.
TOKENS, LONGEST = 400, 600
WORD = re.compile(r"[^\W\d_]+")
MONEY = re.compile(r"(?<=\d)\s?đ\b")
SYSTEM = (
    "Câu hỏi về lao động, tiền lương và bảo hiểm được gõ không dấu. Máy đã thêm dấu nhưng có vài chữ sai dấu. "
    "Đọc nghĩa cả câu rồi chép lại câu, sửa những chữ sai dấu. Giữ nguyên từng chữ và số."
)
SHOTS = (
    ("chu quan no luong toi hai thang roi, toi nen lam gi", "chủ quan nợ lương tới hai tháng rồi, tôi nên làm gì",
     "chủ quán nợ lương tôi hai tháng rồi, tôi nên làm gì"),
    ("Em muon hoi khi nao cong ty phai tra so bao hiem?", "Em muốn hỏi khi nào công ty phải trả số bảo hiểm?",
     "Em muốn hỏi khi nào công ty phải trả sổ bảo hiểm?"),
    ("Toi di lam ngay le thi co duoc nghi bu khong a?", "Tôi đi làm ngày lễ thì có được nghỉ bù không ạ?",
     "Tôi đi làm ngày lễ thì có được nghỉ bù không ạ?"),
)


def plain(text):
    """The text without marks."""
    text = unicodedata.normalize("NFD", text).replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in text if not unicodedata.combining(c))


def missing(text):
    """Whether the text looks Vietnamese but has no marks at all, apart from "đ" after an amount."""
    text = MONEY.sub("", unicodedata.normalize("NFC", text))
    return plain(text) == text and len(re.findall(r"[a-zA-Z]{2,}", text)) >= 4


def _words(text):
    return [w.lower() for w in WORD.findall(unicodedata.normalize("NFC", text))]


def _like(word, typed):
    """`word` with the capitals of the typed word."""
    return "".join(c.upper() if t.isupper() else c for t, c in zip(typed, word, strict=True))


def _quoted(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _ask(typed, draft):
    return f"Không dấu: {typed}\nMáy thêm dấu: {draft}"


class Accents:
    def __init__(self, law, samples=None):
        """`law` gives the texts of the corpus."""
        self.one, self.two, self.three = Counter(), Counter(), Counter()
        samples = SAMPLES.read_text("utf8").splitlines() if samples is None else samples
        for texts, weight in ((law, 1), (samples, SAMPLE_WEIGHT)):
            for text in texts:
                row = ["<", "<", *_words(text)]
                for x, y, z in zip(row, row[1:], row[2:]):
                    self.one[z] += weight
                    self.two[y, z] += weight
                    self.three[x, y, z] += weight
        self.after_one, self.after_two = Counter(), Counter()
        for (y, _), n in self.two.items():
            self.after_one[y] += n
        for (x, y, _), n in self.three.items():
            self.after_two[x, y] += n
        self.total = sum(self.one.values()) + len(self.one) / 10
        forms = defaultdict(list)
        for word in self.one:
            forms[plain(word)].append(word)
        # A spelling seen in under one of 200 uses is mostly a misprint in the source.
        self.forms = {
            k: [w for w in v if self.one[w] * 200 >= sum(self.one[x] for x in v)] for k, v in forms.items()
        }

    def _cost(self, x, y, z):
        alone = (self.one[z] + 0.1) / max(self.total, 1)
        pair = (self.two[y, z] + 3 * alone) / (self.after_one[y] + 3)
        return -math.log((self.three[x, y, z] + 3 * pair) / (self.after_two[x, y] + 3))

    def _choices(self, word):
        return self.forms.get(word.lower(), [word.lower()])

    def draft(self, text):
        """The likeliest spelling of the whole text by word triples."""
        found, beam = list(WORD.finditer(text)), {("<", "<"): (0, ())}
        for word in found:
            grown = {}
            for (x, y), (cost, path) in beam.items():
                for z in self._choices(word.group()):
                    total = cost + self._cost(x, y, z)
                    if (y, z) not in grown or total < grown[y, z][0]:
                        grown[y, z] = total, (*path, z)
            beam = dict(sorted(grown.items(), key=lambda item: item[1])[:60])
        letters = list(text)
        for word, best in zip(found, min(beam.values())[1], strict=True):
            letters[word.start():word.end()] = _like(best, word.group())
        return "".join(letters)

    def grammar(self, text):
        parts, last = [], 0
        for word in WORD.finditer(text):
            parts += [_quoted(text[last:word.start()])] * (word.start() > last)
            parts.append("(" + " | ".join(_quoted(_like(w, word.group())) for w in self._choices(word.group())) + ")")
            last = word.end()
        return "root ::= " + " ".join(parts + [_quoted(text[last:])] * (len(text) > last))

    def restore(self, text, read):
        """`read` is the local model. Other text, and a reply that changes a word, is left alone."""
        text = " ".join(unicodedata.normalize("NFC", text).split())
        if not missing(text) or len(text) > LONGEST:
            return text
        draft = self.draft(text)
        messages = [dict(role="system", content=SYSTEM)]
        for typed, first, right in SHOTS:
            messages += [dict(role="user", content=_ask(typed, first)), dict(role="assistant", content=right)]
        messages.append(dict(role="user", content=_ask(text, draft)))
        marked = unicodedata.normalize("NFC", read(messages, self.grammar(text), TOKENS)).strip()
        return marked if plain(marked) == plain(text) else draft
