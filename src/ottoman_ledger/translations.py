"""Checks on the translations that need no reader: does a translation repeat the source, carry over the header of the request,
or name a figure that is not in the record?"""
import re

from .validate import digits_in, turkish_word_amounts

HEADER = re.compile(r"never use it to|for context only|yalnızca bağlam|Editor(?:ial)? heading \(modern|Edit[öo]r(?:ün|lerin)? başlığı ?[:(]|"
                    r"Editor(?:[’']?s|ial)? heading ?[:(]|"
                    r"\A.{0,80}?(?:(?:register|sicil|defter) no\.? ?\d+|\d+ numaralı (?:sicil|defter))", re.I | re.S)
FOREIGN = re.compile("[\u0370-\u03ff\u0400-\u04ff\u0590-\u06ff\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
PLAIN = str.maketrans("âîûāīūÂÎÛı", "aiuaiuaiui")
# not "said": Said is a common name
ENGLISH = re.compile(r"\b(?:the|two|three|four|five|six|seven|eight|nine|eleven|twelve|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|"
                     r"hundred|thousand|which|with|was|were|from|that|this|named|aforesaid|court)\b", re.I)
SHORT = 0.6  # a complete translation is about as long as the source (median 1.03 in Turkish, 1.26 in English)
COPIED = 0.45  # share of the source's five-word runs that a translation may repeat (names and terms are kept, so never 0)


def _runs5(text: str) -> set:
    w = re.findall(r"\w+", re.sub(r"[‘’ʻʼ']", "", text.translate(PLAIN).lower()))
    return {tuple(w[i:i + 5]) for i in range(len(w) - 4)}


def prose(text: str) -> str:
    """The running text: without the witnesses' names and without item lists, which are alike in both languages."""
    text = re.split(r"[ŞS][uü]h[ûu]d[üu]", text)[0]
    return "\n".join(s for s in re.split(r"[|\n]", text) if len(s.split()) >= 12)


def copied_share(source: str, translation: str) -> float:
    """Share of the source's five-word runs found word for word in the translation; 0 for texts too short to tell."""
    s = _runs5(prose(source))
    return len(s & _runs5(translation or "")) / len(s) if len(s) >= 15 else 0.0


def problems(source: str, translation: str, lang: str) -> list[str]:
    out = []
    if len(translation or "") < (SHORT if len(source) > 300 else .3) * len(source):
        out.append("short")
    if HEADER.search(translation or "") and not HEADER.search(source):
        out.append("header")
    if copied_share(source, translation) > COPIED:
        out.append("copy")
    if lang == "tr" and ENGLISH.search(translation or ""):
        out.append("English")
    return out


def strange_figures(source: str, translation: str, known: set[float]) -> list[float]:
    """Figures from 1,000 up in a translation that are neither in the source (in digits or words) nor in `known`."""
    source = re.sub(r"[\[\]](?=\d)|(?<=\d)\]", "", source)  # 'sene [1]292', '[12]84'
    ok = set(known) | set(digits_in(source)) | set(turkish_word_amounts(source))
    short = {v + 1000 for v in digits_in(source) if 100 <= v < 400}  # 'sene 299' = 1299
    return sorted(v for v in set(digits_in(translation)) if v >= 1000 and v not in ok | short)
