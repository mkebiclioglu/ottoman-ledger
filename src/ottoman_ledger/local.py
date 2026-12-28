"""Extraction with a small model on the user's own computer (Ollama, no GPU, no API).

The one-request extraction of extract.py asks for 36,000 characters of instructions to be read and the whole nested schema to be
written; models that fit in 16 GB copy the Ottoman text instead of translating it and invent what they cannot read.
Here the work is divided:

* rules read what rules can read: dates (dates.py), attesting witnesses and sums of money (rules.py), the words that state
  gender, religion and legal status;
* a similar record goes into the prompt as a worked example (Memory): one of the hand-made ones in data/local_examples.jsonl or, when
  none is close enough, one of the released dataset - court records are formulaic, so there is nearly always a precedent;
* the model writes only a compact answer: two translations, a summary, who takes part, and the acts, each with the words
  of the source that state it. Sums are referred to by number, never written;
* `assemble` turns the answer into the ordinary extraction format. What cannot be found in the source is left out and noted.

Answers are cached like those of extract.py (work/extractions/<model name>/<record>.json), so a run can be stopped at any time.
"""

from __future__ import annotations

import collections
import datetime as dt
import hashlib
import json
import math
import re
import time
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

from . import dates as D
from .rules import WITNESSES, names, speakers, sums, witnesses
from .extract import chunk_text
from .schema import Category, EventStatus, RecordExtraction
from .translations import copied_share, problems, strange_figures
from .validate import digits_in, fold, no_pages, no_struck, supported, word_numbers

LOCAL_VERSION = "local-4"
DOCS = ["hüccet", "i‘lâm", "ferman_or_hüküm", "buyruldu", "tereke_inventory", "narh_price_list", "vakfiye", "arzuhal_petition",
        "tezkire", "temessük", "register_note", "list_or_account", "appointment_berat", "fetva", "incomplete", "other"]
KINDS = ["price", "total", "debt", "loan_principal", "interest_or_profit", "rent", "wage", "fee", "tax", "fine", "dower", "maintenance",
         "settlement", "share", "expense", "unit_price", "remainder", "other"]
PLACE_TYPES = ["mahalle", "village", "town", "kaza", "city", "building", "market", "landmark", "region", "other"]

SYSTEM = """You translate Ottoman court records of Istanbul (Latin transcription) and list what happens in them. Work only from the text of the record; never add a fact. HEADING is the modern editors' title: it tells you what the record is about and who does what. WORDS explains hard words of the record: use these meanings. SPEAKERS, if given, says who speaks and for whom: keep to it.
Answer with JSON:
- en: the whole record in plain English, sentence by sentence, nothing left out. Break long sentences up. Keep every name and sum.
- tr: the same in today's Turkish, in your own words; do not copy Ottoman phrases.
- doc: kind of document. summary: one English sentence, at most 25 words.
- more: names of persons in the record that are missing from PEOPLE, exactly as written; they get the next numbers.
- places: places named, exactly as written.
- events: each act in order, usually 1 to 5. type: snake_case. status: a claim or complaint is allegation; an answer is acknowledgement or denial; witnesses give testimony; the court gives judicial_finding or court_order; a ferman is imperial_or_official_order. en, tr: one short sentence each, at most 15 words. from, to: the first and the last three words of the passage that states the act, copied exactly. who: numbers from PEOPLE with their role in this act (seller, buyer, claimant, defendant, witness_to_facts, deceased, heir, agent, official, guild_member ...). sums: numbers from SUMS that belong to this act, each with its kind; every sum in one event only."""


def _obj(**props) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


def _list(items: dict, most: int, least: int = 0) -> dict:
    return {"type": "array", "minItems": least, "maxItems": most, "items": items}


_S, _I = {"type": "string"}, {"type": "integer"}
SCHEMA = _obj(
    en=_S, tr=_S, doc={"enum": DOCS}, summary=_S, more=_list(_S, 12), places=_list(_obj(name=_S, type={"enum": PLACE_TYPES}), 12),
    events=_list(_obj(type=_S, status={"enum": [s.value for s in EventStatus]}, category={"enum": [c.value for c in Category]}, en=_S, tr=_S,
                      **{"from": _S, "to": _S}, who=_list(_obj(p=_I, role=_S), 16), sums=_list(_obj(n=_I, kind={"enum": KINDS}), 20)), 8, 1))
TRANSLATIONS = _obj(en=_S, tr=_S)
FACTS = _obj(**{k: v for k, v in SCHEMA["properties"].items() if k not in ("en", "tr")})

EXAMPLES = Path(__file__).resolve().parents[2] / "data" / "local_examples.jsonl"
GLOSSARY = Path(__file__).resolve().parents[2] / "data" / "local_glossary.txt"
MAX_WORDS = 70


def plain(s: str) -> str:
    """Lower case, without diacritics and apostrophes, hyphens as spaces: the spelling of the glossary's keys."""
    s = re.sub(r"[‘’']", "", s.translate(str.maketrans("âîûāīūÂÎÛıİI", "aiuaiuaiuiii")).lower())
    return " " + re.sub(r"[^\wçğöşü]+", " ", s.translate(str.maketrans("çğöşü", "cgosu"))).strip() + " "


def load_glossary() -> list[tuple[str, str, str]]:
    rows = [[c.strip() for c in line.split("|")] for line in GLOSSARY.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]
    # 'ati z zikr' is written 'âti’z-zikr', which plain() makes 'atiz zikr'
    rows = [[re.sub(r"(?<=\w) ([lztrsnd])(?= )", r"\1", r[0]), r[1], r[2]] for r in rows]
    rows = [r for r in rows if plain(r[2]).strip() != r[0]]  # still used today: the model knows it
    return sorted(((" " + k.rstrip("=") + (" " if k.endswith("=") else ""), en, tr) for k, en, tr in rows), key=lambda r: -len(r[0]))


def words_for(text: str, glossary: list[tuple[str, str, str]]) -> str:
    """The glossary entries that the record contains, each with the wording of the record. Longer keys win."""
    for n in names(text):  # 'İbrahim' is not 'ibrâ', nor 'Bey' a sale
        text = text.replace(n, "#")
    p, out, seen = plain(text), [], set()
    for key, en, tr in glossary:
        i = p.find(key)
        if i < 0 or en in seen:
            continue
        seen.add(en)
        j = p.find(" ", i + len(key.rstrip()))
        out.append((i, f"{p[i:j].strip()} = {en} / {tr}"))
        p = p.replace(p[i:j], " " + "#" * (j - i - 1))
    keep = sorted(out)[:MAX_WORDS]
    return "; ".join(w for _, w in keep) or "none"


def body(text: str) -> str:
    """The record without its list of attesting witnesses and its closing date, which are read by rule."""
    t = WITNESSES.split(text)[0].strip() if witnesses(text) else text.strip()
    d = D.registration_date(text)
    i = t.rfind(d.expression) if d else -1
    if i > 200 and len(t) - i - len(d.expression) < 12:
        t = re.sub(r"\s*(?:[Tt]ahrîren|[Hh]urrire|[Cc]erâ zâlike ve hurrire)?\s*(?:fî|Fî)?\s*$", "", t[:i])
    return re.sub(r"\s{2,}", " ", no_pages(t)).strip()


MONTHS = ["Muharrem", "Safer", "Rebîülevvel", "Rebîülâhir", "Cemâziyelevvel", "Cemâziyelâhir", "Receb", "Şa‘bân", "Ramazân", "Şevvâl", "Zilka‘de", "Zilhicce"]


def date_line(text: str, vy: tuple[int, int] | None) -> tuple[str, str]:
    """The closing date in words that are the same in both languages: '3 Muharrem 1180'."""
    d = D.registration_date(text, vy)
    if not d or not d.year:
        return "", ""
    third = {"evail": ("first ten days of ", " ayının ilk on günü"), "evasit": ("middle ten days of ", " ayının ikinci on günü"),
             "evahir": ("last ten days of ", " ayının son on günü")}.get(d.qualifier or "")
    m = MONTHS[d.month - 1] if d.month else ""
    if third and m:
        return f"{third[0]}{m} {d.year}", f"{d.year} yılı {m}{third[1]}"
    s = " ".join(str(v) for v in (d.day, m, d.year) if v)
    return s, s


# --------------------------------------------------------------------------- worked examples
def _tokens(s: str) -> set:
    s = re.sub(r"[‘’']", "", s.translate(str.maketrans("âîûāīūÂÎÛıİI", "aiuaiuaiuiii")).lower())
    w = [x[:6] for x in re.findall(r"\w+", s)]
    return set(w) | {a + " " + b for a, b in zip(w, w[1:])}


class Memory:
    """Released records with clean translations, searched by weighted overlap of word stems and word pairs."""

    PREFER = 1.8  # a hand-made example wins unless a released record is this many times more similar

    def __init__(self, parquet: Path, volumes: list[str], max_chars: int = 1200, records: list[dict] = ()):
        import duckdb

        names = ",".join(f"'{v}'" for v in volumes)
        rows = duckdb.sql(f"""select source_record_id, any_value(source_transcription), any_value(translation_en), any_value(translation_tr),
                any_value(document_type), any_value(record_summary_en),
                list({{'k': event_index, 't': event_type, 's': event_status, 'c': primary_category, 'en': event_description_en,
                      'tr': event_description_tr, 'q': supporting_passage, 'p': participants, 'a': amounts, 'l': places}} order by event_index), any_value(subject_heading)
            from read_parquet('{Path(parquet).as_posix()}')
            where volume_id in ({names}) and event_index > 0 and length(source_transcription) between 250 and {max_chars}
            group by 1 having not bool_or(validation_status = 'auto_checks_failed') order by 1""").fetchall()
        self.rows = [r for r in rows if r[2] and r[3] and not problems(r[1], r[2], "en") and not problems(r[1], r[3], "tr") and len(r[6]) <= 5
                     and all(len(e["en"] or "") <= 230 for e in r[6])]  # the model writes acts as long as the example's
        texts = {r["record_id"]: r for r in records}
        made = [json.loads(x) for x in EXAMPLES.read_text(encoding="utf-8").splitlines()] if records else []
        self.made = {m["record_id"] for m in made}  # the source text is not in the file: it comes from the corpus
        self.rows += [(m["record_id"], texts[m["record_id"]]["text"], "", "", "", "", m["answer"], texts[m["record_id"]]["heading"])
                      for m in made if m["record_id"] in texts]
        self.tokens = [_tokens(r[1]) for r in self.rows]
        df = collections.Counter(x for t in self.tokens for x in t)
        self.idf = {k: math.log(len(self.rows) / v) for k, v in df.items()}
        self.weight = [sum(self.idf[x] for x in t) for t in self.tokens]

    def nearest(self, text: str, skip: str = "") -> tuple[float, tuple]:
        q = _tokens(text)
        wq = sum(self.idf.get(x, 0) for x in q)
        best = max((2 * sum(self.idf[x] for x in q & t) / (wq + w + 1) * (self.PREFER if self.rows[i][0] in self.made else 1), i)
                   for i, (t, w) in enumerate(zip(self.tokens, self.weight)) if self.rows[i][0] != skip)
        return round(best[0], 3), self.rows[best[1]]


def example_answer(row: tuple) -> dict:
    """The released extraction of a record in the compact form the model is asked for; a hand-made example has it already."""
    if isinstance(row[6], dict):
        return row[6]
    _, text, en, tr, doc, summary, events, _ = row
    listed, known = sums(text), names(text)
    people, more, places, out = list(known), [], {}, []

    def number(name: str) -> int:
        for i, n in enumerate(people):
            if fold(n) == fold(name) or len(fold(name)) > 6 and (fold(name) in fold(n) or fold(n) in fold(name)):
                return i
        people.append(name)
        more.append(name)
        return len(people) - 1

    for e in events:
        who = {number(p["name_original"]): p["role"] for p in e["p"] or []}
        for pl in e["l"] or []:
            places.setdefault(pl["name_original"], pl["place_type"] if pl["place_type"] in PLACE_TYPES else "other")
        ks = {next((i for i, s in enumerate(listed) if s["value"] == a["value"]), None): a["amount_kind"] for a in e["a"] or []}
        q = re.split(r"\s*(?:\||\.\.\.|…)\s*", e["q"] or "")[0].split()
        out.append({"type": e["t"], "status": e["s"], "category": e["c"], "en": e["en"], "tr": e["tr"], "from": " ".join(q[:3]), "to": " ".join(q[-3:]),
                    "who": [{"p": i, "role": r} for i, r in who.items()],
                    "sums": [{"n": k, "kind": v if v in KINDS else "other"} for k, v in ks.items() if k is not None]})
    end = (r"\n?\s*(?:Instrumental witnesses|Witnesses|[ŞS][uü]h[ûu]d[üu]|Duruşmada hazır|Hazır bulunan|Şahitler)"
           r"|(?<=[.:;])\s*[^.]{0,40}(?:year|year of|yılı\w*|sene\w*)[^.]{0,30}\.?\s*$")
    cut = lambda t: re.split(end, t)[0].strip()  # noqa: E731
    return {"en": cut(en), "tr": cut(tr), "doc": doc, "summary": summary, "more": more,
            "places": [{"name": n, "type": t} for n, t in places.items()], "events": out}


def request_text(text: str, heading: str, glossary: list) -> str:
    listed, b = sums(text), body(text)
    s = "\n".join(f"{i}: {x['value_text']} = {x['value']:g}" for i, x in enumerate(listed)) or "none"
    p = "\n".join(f"{i}: {n}" for i, n in enumerate(names(text))) or "none"
    w = speakers(text)
    w = f"SPEAKERS: {w}\n" if w else ""
    return f"HEADING: {heading}\nRECORD: {b}\nWORDS: {words_for(b, glossary)}\nPEOPLE:\n{p}\n{w}SUMS:\n{s}"


# --------------------------------------------------------------------------- model
def chat(model: str, messages: list[dict], schema: dict | None, num_predict: int, num_ctx: int, options: dict | None = None,
         host: str = "http://localhost:11434", timeout: int = 3600) -> dict:
    """One answer from Ollama. Streamed, so that a long answer is not taken for a dead connection."""
    req = {"model": model, "messages": messages, "stream": True, "think": False, "keep_alive": "30m",
           "options": {"temperature": 0.1, "num_ctx": num_ctx, "num_predict": num_predict, **(options or {})}}
    if schema:
        req["format"] = schema
    parts, last = [], {}
    with urllib.request.urlopen(urllib.request.Request(host + "/api/chat", json.dumps(req).encode(), {"Content-Type": "application/json"}),
                                timeout=timeout) as r:
        for line in r:
            last = json.loads(line)
            if last.get("error"):
                raise RuntimeError(last["error"])
            parts.append(last.get("message", {}).get("content", ""))
    return {"text": "".join(parts), "stop": last.get("done_reason"), "in": last.get("prompt_eval_count", 0), "out": last.get("eval_count", 0),
            "in_s": last.get("prompt_eval_duration", 0) / 1e9, "out_s": last.get("eval_duration", 0) / 1e9}


def unload(model: str, host: str = "http://localhost:11434") -> None:
    """Takes the model out of memory, and with it Ollama's store of old prompts (100-200 MB each, up to 8 GB)."""
    try:
        req = urllib.request.Request(host + "/api/generate", json.dumps({"model": model, "keep_alive": 0}).encode(), {"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=120).read()
    except OSError:  # the next request will tell if Ollama is really gone
        pass


# --------------------------------------------------------------------------- answer -> extraction
FEMALE = re.compile(r"\bbt\.|\bbint\b|\b(?:h[âa]t[ûu]n|kadın|hanım)\b", re.I)
MALE = re.compile(r"\bb\.|\bbin\b|\bv\.|\bveled\b|\b(?:ağa|efendi|çelebi|beşe|bey|reis|çavuş|paşa|usta)\b", re.I)
# words beside a name that state religion or legal status, and the documented value for them
MARKERS = [("zimmi", r"zimm\w*"), ("jewish", r"yah[ûu]d\w*"), ("armenian", r"ermen\w*"), ("christian", r"nasr[âa]n\w*"),
           ("deceased", r"merh[ûu]m\w*|m[üu]teveff\w*|h[âa]lik\w*"), ("minor", r"sag[īi]r\w*"), ("convert", r"m[üu]hted\w*"),
           ("freed_slave", r"mu[‘’']?tak\w*|[âa]z[âa]dlı\w*"), ("slave", r"c[âa]riye\w*")]
TITLES = re.compile(r"\b(?:es-Seyyid|eş-Şeyh|el-H[âa]c|Ağa|Efendi|Çelebi|Beşe|Bey|Paşa|Usta|Hâtun|Hanım|Molla|Hâfız|Derviş|Reis|Çavuş|Kadın|Halîfe)\b")


def quote_in(text: str, quote: str) -> str:
    """The quote if the source has it, else its longest stretch that is in the source (30 characters or more), else ''."""
    if quote and supported(quote, fold(text)):
        return quote
    m = SequenceMatcher(None, text, quote, autojunk=False).find_longest_match(0, len(text), 0, len(quote))
    a, b = m.a, m.a + m.size
    while a < b and a > 0 and text[a - 1].isalnum() and text[a].isalnum():
        a += 1
    while b > a and b < len(text) and text[b].isalnum() and text[b - 1].isalnum():
        b -= 1
    return text[a:b].strip(" .,;:") if b - a >= 30 else ""


def around(text: str, name: str) -> str:
    """The name with a few words on either side, exactly as in the source; '' if the name is not there."""
    i = text.find(name)
    if i < 0:
        return ""
    before, after = re.findall(r"\S+\s*", text[:i])[-4:], re.findall(r"\s*\S+", text[i + len(name):])[:3]
    return ("".join(before) + name + "".join(after)).strip()


def markers(text: str, name: str) -> tuple[list[str], str | None]:
    """Status words directly beside a name: 'müteveffâ X', 'X nâm zimmî'."""
    i = text.find(name)
    if i < 0:
        return [], None
    left = re.search(r"(?:[\w‘’'-]+\s+){0,2}$", text[:i]).group(0)
    right = re.match(r"(?:\s+(?:nâm|nâmân|adlı))?\s+[\w‘’'-]+", text[i + len(name):])
    near = left + name + (right.group(0) if right else "")
    found = [v for v, rx in MARKERS if re.search(rf"(?<!\w)(?:{rx})", near, re.I)]
    return found, near.strip() if found else None


def plain_name(name: str) -> str:
    name = re.sub(r"^diğer\s+", "", name)  # 'the other Mehmed': stays in name_original only
    n = re.sub(r"\bb\.", "bin", re.sub(r"\bbt\.", "bint", re.sub(r"\bv\.", "veled", name)))
    return re.sub(r"[‘’]", "", n.translate(str.maketrans("âîûāīūÂÎÛ", "aiuaiuAİU")))


GOODS = re.compile(r"Zümrüd|Elmas|Gül|Gülistan|Bostan|Sîm \w+|Hâfız Mecm\S+|Nişan|Yakut|Mercan")  # in a list of goods: stones and books, not people


def passage(text: str, first: str, last: str, longest: int = 700, whole: bool = False) -> str:
    """The stretch of the source from the words `first` to the words `last` (spelling differences of a letter or two allowed).

    With `whole`, nothing if only one of the two is found."""
    src = [(m.start(), m.end(), w) for m in re.finditer(r"\S+", no_pages(text)) if (w := fold(m.group(0)))]  # not the bars of a table, not page marks

    def places_of(words: str) -> list[tuple[float, int, int]]:
        w = [x for x in (fold(t) for t in no_pages(words).split()) if x][:6]
        hits = []
        for i in range(len(src) - len(w) + 1) if w else ():
            r = SequenceMatcher(None, "".join(s[2] for s in src[i:i + len(w)]), "".join(w), autojunk=False).ratio()
            if r >= 0.85:
                hits.append((r, i, i + len(w) - 1))
        return hits

    starts, ends = places_of(first), places_of(last)
    best = min(((-(a[0] + z[0]), src[z[2]][1] - src[a[1]][0], src[a[1]][0], src[z[2]][1]) for a in starts for z in ends
                if z[2] >= a[2] and src[z[2]][1] - src[a[1]][0] <= longest), default=None)
    if best:
        return text[best[2]:best[3]].strip(" .,;:")
    if whole:
        return ""
    if starts:  # the end was not found: up to the end of the clause, at most 25 words
        i = max(starts)[1]
        return text[src[i][0]:src[min(i + 24, len(src) - 1)][1]].strip(" .,;:")
    if ends:
        k = max(ends)[2]
        return text[src[max(0, k - 24)][0]:src[k][1]].strip(" .,;:")
    return ""


# Ottoman words of reference that slip into the modern Turkish: replaced by rule
OTTOMAN_REST = [(r"\bmezb[ûu]r(?:e|[âa]n|[ûu]n)?\b|\bmerk[ūûu]m(?:e|[âa]n|[ûu]n)?\b|\bmezk[ûu]r(?:e)?\b|\bmesf[ûu]r(?:e)?\b|\bmers[ûu]m(?:e)?\b", "adı geçen"),
                (r"\bnâm (?:kimesne|kişi)", "adlı kişi"), (r"\bkimesne", "kişi"), (r"\bbundan akdem\b", "bundan önce"), (r"\bnâm\b", "adlı")]


def modern(tr: str) -> str:
    for rx, w in OTTOMAN_REST:
        tr = re.sub(rx, w, tr)
    tr = re.sub(r"\badı geçen adı geçen\b", "adı geçen", tr)
    return re.sub(r"(^|[.!?]\s+)adı geçen", r"\1Adı geçen", tr)


# second names that the name rules cut off: 'Mevlânâ Mehmed Râgıb', 'Mustafa Âsım'
SECOND = re.compile(r"(?:Mehmed|Ahmed|Mustafa|İbrahim|Osman|Hüseyin|Hasan|Abdullah|Ali|Süleyman|İsmail|Halil|Ömer|Yusuf)\s+(?:Ârif|Arif|Edhem|Nuri|Sad[ıi]k|Sâd[ıi]k|İzzet|Tahir|Tâhir"
                    r"|Şakir|Şâkir|R[ıi]z[âa]|Necib|Reşid|Es‘?ad|R[aâ]şid|Şükrü|Nazif|Hüsnü|Hamdi|Salim|Sâlim|Haşim|Hilmi|Kâmil|Hulusi|Tevfik|Tahsin|Hurşid|Rifat|Rıfat|Fikri|Akif|Âkif|Kâşif|Hakkı"
                    r"|Faik|Fâik|Bahâî|Muht[aâ]r|Kadri|Hid[aâ]yetullah|Rüşdü|Halim|R[aâ]if|Besim|Şeyhî|Azmi|[ÂA]s[ıi]m|Vehbi|Sârım|Şevki|Zühdü|Fehim|Fehmi|Edib|Hasib|R[aâ]g[ıi]b|Seyd[âa]|Seyyidâ"
                    r"|Rûşenî|Sıdkı|Zeki|Nesib|Neşet|Âtıf|Lütfi|Hafîd|Refik|Refîk|Kânî|Kemâlî|Mâhir)(?![\w‘])")


def whole_name(text: str, name: str) -> str:
    """'Mehmed' -> 'Mehmed Râgıb', if the record never has the name without the second one."""
    ends = [SECOND.match(text, m.end() - len(name.split()[-1])) for m in re.finditer(rf"(?<![\w‘]){re.escape(name)}(?![\w‘])", text)]
    longer = {re.sub(r"\s+", " ", m.group(0)) for m in ends if m}
    return " ".join([*name.split()[:-1], longer.pop()]) if len(longer) == 1 and all(ends) else name


TITLE_WORDS = "Ağa|Efendi|Çelebi|Beşe|Bey|Paşa|Beg|Hâtun|Dede|Usta|Reis"
_WORD = r"(?:(?:el|es|eş)-)?[A-ZÇĞİÖŞÜÂÎÛ][^\W\u02c8]*(?:‘[^\W\u02c8]*)*"
SUPPLIED = re.compile(rf"(?<![\w’‘-])((?:{_WORD}\s+){{1,4}})\[-?(b|bt|v)\.?\]\s+((?:(?:el-H[âa]c|es-Seyyid|eş-Şeyh|Seyyid|Hacı|Molla|Derviş|Mûytâb)\s+)*{_WORD}(?:\s+(?:{TITLE_WORDS}|Mehmed|Ahmed|Mustafa|{_WORD}(?=\s+(?:{TITLE_WORDS})\b)))*)")


def with_father(text: str, name: str) -> str:
    """'Salih Beşe' or 'Mehmed' -> 'Salih Beşe b. Mehmed', where the text has 'Salih Beşe [b.] Mehmed': the names stop at the editors' bracket."""
    found = {(re.sub(r"\s+", " ", m[1]).strip(), m[2], re.sub(r"\s+", " ", m[3])) for m in SUPPLIED.finditer(text)}
    son = {f for f in found if f[0] == name}
    father = {f for f in found if f[2] == name}
    if len(son) == 1 and not re.search(rf"(?<![\w‘]){re.escape(name)}\s+(?:b|bt|v)\.", text):
        return "{} {}. {}".format(*son.pop())
    alone = re.findall(rf"(?<![\w‘]){re.escape(name)}(?![\w‘])", text)
    if len(father) == 1 and len(alone) == len(re.findall(rf"\[-?(?:b|bt|v)\.?\]\s+{re.escape(name)}(?![\w‘])", text)):
        return "{} {}. {}".format(*father.pop())
    return name


GOLD_THING = re.compile(r"\s+(?:düğme|yüzü[kğ]|h[âa]tem|s[âa]‘at|bilezi[kğ]|b[âa]z[ûu]bend|küpe|sacaya|buh[ûu]rd[âa]n|oluk)")
# the city of Medina, the Prophet, and the jurists whose doctrine a judgment on a waqf cites: no parties of the record
NO_PARTY = re.compile(r"Münevvere|Muhammed(?:ini?)?\s+(?:el-)?Mustafa"
                      r"|(?:(?:Rabbânî|Sâlis|İmâm)\s+)*(?:Muhammed|Mehmed)\s+b\.\s+(?:[Ee]l-)?Hasan\s+[Ee][lşs]-[ŞS]eyb[âa]n[îi]\w*"
                      r"|(?:İmâm\s+)?Eb[ûuî]\s*(?:Han[îi]fe|Y[ûu]suf)\b.*|İmâm\s+Züfer|Züfer")
NOT_A_NAME = re.compile(r"^(?:Ma‘rûz|İmâmı|Mezbûr|Hâlâ|Müslimînden|\w+l[ae]rd[ae]n|Tevliyeyi)\s+(?=\S)")  # opening of a report, "its imam", "the said", "now"


def assemble(ans: dict, rec: dict, vol: dict) -> dict:
    text = rec["text"]
    vy = (vol["hijri_start"], vol["hijri_end"]) if vol.get("hijri_start") else None
    flags, sf = [], fold(text + " " + rec.get("heading", "")) + " " + fold(no_pages(text)) + " " + fold(no_struck(text))

    persons, pid = [], {}
    given_names, acting = [*names(text), *ans["more"]], {w["p"] for e in ans["events"] for w in e["who"]}
    # a second man of the same name, given on purpose: both act, and the record has the name twice
    twins = {i for i, n in enumerate(given_names) if i >= len(given_names) - len(ans["more"]) and i in acting and text.count(n) > 1
             and any(n == m and j in acting for j, m in enumerate(given_names[:i]))}
    for i, name in enumerate(given_names):
        name = re.sub(r"ˈ\w{1,6}$", "", NOT_A_NAME.sub("", re.sub(r"\s+", " ", name).strip(" .,;")))  # glt114: 'Abdullahˈın'
        name = re.sub(r"^\wˈ?\w+ˈn?d[ae]n?\s+(?=\S)", "", name)  # 'Müslimînˈden Ali b. Musa'
        if re.search(r"\s(?:b|bt)\. E[a-zş]{1,2}$", name) and (m := re.search(re.escape(name) + r"-\w+(?:\s+[A-ZÇĞİÖŞÜÂÎÛ][\w‘]+)?", text)):
            name = m.group(0)  # 'Rafia Hanım bt. Es-Seyyid Osman'
        if re.search(r"\s(?:b|bt|v)\.?$", name) and (m := re.search(re.escape(name) + r"\.?\s+[A-ZÇĞİÖŞÜÂÎÛ][\w‘]+", text)):
            name = re.sub(r"ˈ\w{1,6}$", "", m.group(0))  # 'Mehmed b. Eyüb': the father is not the district
        if not fold(name) or not supported(name, sf):
            flags.append(f"curation (structural): left out a person not in the source: '{name[:60]}'")
            continue
        if re.search(re.escape(name) + r"\s+(?:ve\s+(?:Hind\w*|Avrupa)\s+)*tücc[âa]r", text):  # 'v. Yorgi Acem ve Hindistan ve Avrupa tüccârından'
            name = re.sub(r"(?<=\S)\s+(?:Acem|Avrupa|Hind\w*)$", "", name)
        name = with_father(text, whole_name(text, name)) if name.split() else name
        name = re.sub(r"\s\[-?(b|bt|v)\.?\]\s", r" \1. ", name)
        unused = all(w["p"] != i for e in ans["events"] for w in e["who"])
        if unused and re.fullmatch(r"(?:Faz[îi]letl[üu]|Sa‘âdetl[üu]|İzzetl[üu])(?:\s+(?:Efendi|Ağa|Paşa))?", name):
            continue  # a form of address
        if unused and (NO_PARTY.fullmatch(name) or name == "Nazar" and "Nazar olun" in text):  # 'it was considered'
            continue
        if unused and "|" in text and GOODS.fullmatch(name) and not re.search(rf"nâm\s+{name}", text):
            continue
        if unused and any(name.endswith(" " + x) for x in ans["more"]) and re.search(rf"(?:mahalle|kurb|sâkin)[^.,]{{0,40}}\s{re.escape(name)}", text):
            continue  # 'sâkin der mahalle-i Âşık Paşa Bayram Efendi': the quarter of the man before, and the next man, who was given on his own
        if unused and any(re.search(rf"\. E\w+-\w+ {re.escape(name)}$", q["name_original"]) for q in persons):
            continue  # the father just named: 'bt. Es-Seyyid Osman'
        same = next((q for q in persons if fold(q["name_original"]) == fold(name)), None)
        if same and i not in twins:
            pid[i] = same["person_id"]
            continue
        k = pid[i] = f"h{len(persons) + 1}"
        status, words = markers(text, name)
        sex = "female" if FEMALE.search(name) else "male" if MALE.search(name) else None
        m = re.search(r"\b(?:b|bt|v)\.\s*(.+)$", name)
        titles = list(dict.fromkeys(TITLES.findall(name)))
        given = [w for w in re.split(r"\s+", re.split(r"\s(?:b|bt|v)\.", name)[0]) if w not in titles and w != "diğer"]
        persons.append({"person_id": k, "name_original": name, "name_normalized": plain_name(name), "given_name": " ".join(given) or None,
                        "patronym": m.group(1) if m else None, "titles": titles, "gender_explicit": sex, "gender_evidence": name if sex else None,
                        "religion_or_status_explicit": status, "status_evidence": words, "evidence": around(text, name) or name})
    places = []
    for pl in ans["places"]:
        name = pl["name"].strip(" .,;")
        if fold(name) and supported(name, sf) and all(fold(q["name_original"]) != fold(name) for q in places):
            places.append({"place_id": f"p{len(places) + 1}", "name_original": name, "place_type": pl["type"], "evidence": around(text, name) or name})

    found = D.find_dates(text, vy)
    reg = D.registration_date(text, vy)
    dates = [{"date_id": f"d{i}", "expression": d.expression, "calendar": "hijri", "hijri_year": d.year, "hijri_month": d.month, "hijri_day": d.day,
              "date_type": "registration" if reg and d.expression == reg.expression else "event"} for i, d in enumerate(found, 1)]
    if reg and not any(d["date_type"] == "registration" for d in dates):
        dates.append({"date_id": f"d{len(dates) + 1}", "expression": reg.expression, "calendar": "hijri", "hijri_year": reg.year,
                      "hijri_month": reg.month, "hijri_day": reg.day, "date_type": "registration"})

    listed, used, events, at = sums(text), {}, [], []
    for e in ans["events"]:
        q = passage(text, e["from"], e["to"]) or quote_in(text, e["from"] + " " + e["to"])
        if not q:
            flags.append(f"curation (structural): the passage of event {len(events) + 1} was not found: '{e['from']} ... {e['to']}'"[:200])
        eid, who = f"e{len(events) + 1}", {}
        for w in e["who"]:
            if pid.get(w["p"]):
                who.setdefault(pid[w["p"]], re.sub(r"\W+", "_", w["role"].lower()).strip("_") or "participant")
        for s in e["sums"]:
            if 0 <= s["n"] < len(listed):
                used.setdefault(s["n"], (eid, s["kind"]))
        kind = re.sub(r"\W+", "_", e["type"].lower()).strip("_") or "other"
        pos = text.find(q[:40]) if q else -1
        at.append(pos)
        events.append({"event_id": eid, "category": e["category"], "subcategory": kind, "event_type": kind, "status": e["status"],
                       "evidence_type": "witness_testimony_beyyine" if e["status"] == "testimony" else "none_stated",
                       "description_en": e["en"], "description_tr": modern(e["tr"]),
                       "participants": [{"person_id": h, "role": r} for h, r in who.items()],
                       "place_ids": [pl["place_id"] for pl in places if q and fold(pl["name_original"]) in fold(q)],
                       "date_ids": [d["date_id"] for d in dates if d["date_type"] == "event" and q and fold(d["expression"]) in fold(q)],
                       "amounts": [], "evidence": q, "model_confidence": 0.5})
    for n, s in enumerate(listed):
        if re.search(r"\bkeser", s["value_text"]):
            continue  # an adze, not a purse (kese)
        if re.search(r"\balt[ıu]n$", s["value_text"]) and GOLD_THING.match(text, s["start"] + len(s["value_text"])):
            continue  # 'altı altın düğme': six gold buttons
        # a sum the model gave to no act goes to the act whose words stand nearest before it
        if n not in used:
            k = max((i for i, a in enumerate(at) if 0 <= a <= s["start"]), key=lambda i: at[i], default=0)
            used[n] = (events[k]["event_id"], "other")
        eid, kind = used[n]
        ev = next(e for e in events if e["event_id"] == eid)
        ev["amounts"].append({k: s[k] for k in ("value", "value_text", "currency_original", "currency_normalized")} | {"amount_kind": kind, "evidence": s["value_text"]})
    if places and not any(e["place_ids"] for e in events):
        events[0]["place_ids"] = [places[0]["place_id"]]

    wit = witnesses(text)
    tr, en = modern(ans["tr"].strip()), ans["en"].strip()
    den, dtr = date_line(text, vy)
    cut = reg and "ˈ" not in reg.expression and reg.expression not in body(text)  # the model did not see the date: it cannot have written it
    if den and (cut or str(reg.year) not in en):
        en += f"\nDate: {den}."
    if dtr and (cut or str(reg.year) not in tr):
        tr += f"\nTarih: {dtr}."
    if wit:  # the names are the same in every language: added by rule
        tr += "\nDuruşmada hazır bulunan şahitler: " + ", ".join(wit) + "."
        en += "\nInstrumental witnesses: " + ", ".join(wit) + "."
    lang = "arabic_translated_by_editors" if (rec.get("language_note") or "").lower().startswith("arap") else "ottoman_turkish"
    return RecordExtraction.model_validate({
        "document_type": ans["doc"], "source_language": lang, "translation_tr": tr, "translation_en": en, "summary_en": ans["summary"],
        "persons": persons, "instrumental_witnesses": wit, "places": places, "dates": dates, "events": events,
        "record_ambiguity_flags": flags}).model_dump(mode="json")


DATE_END = re.compile(r"\s*(?:(?:Written |Dated? |Tarih:? |Yazıldı )?(?:[Oo]n |[Ii]n )?the [^.]{3,60}\b(?:in the )?year\b[^.]{2,60}|[^.]{3,70}\b(?:yılında|yılı|senesi|senesinde))\.?\s*$")


def without_date(rec: dict, ans: dict) -> None:
    """A closing date in the translations of a record whose date was held back is copied from the worked example: taken out."""
    reg = D.registration_date(rec["text"])
    if reg and reg.expression not in body(rec["text"]):
        for k in ("en", "tr"):
            cut = re.split(r"(?<=[.!?”\"])\s+(?=[^.!?]+[.!?]?\s*$)", ans[k].strip())
            if len(cut) == 2 and len(cut[1]) < 110 and DATE_END.fullmatch(" " + cut[1]):
                ans[k] = cut[0]


# words for religion that a translation may only have if the record has one of these
FAITH = [("zimmî", r"\bzimm[iî]", r"zimm(?!et)|mers[ûu]m|mesf[ûu]r|nasr[âa]n|\bv\.|yah[ûu]d|kefere"), ("Jew", r"\bJew(?!el)|\bYahudi", r"yah[ûu]d|m[ûu]sev"),
         ("Armenian", r"\bArmenian|\bErmeni", r"ermen"), ("sister-in-law", r"sister-in-law|\bbaldız|\bgörümce", r"bald[ıi]z|g[öo]r[üu]mce|zevce\S* k[ıi]z kar[ıi]nda")]


def halves(t: str) -> str:
    """'1,406½', '1.406,5', '1406.5' -> '1406 ½': the whole number can then be compared, the half is seen on its own."""
    t = re.sub(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+|\d+)(?:\s*½|[.,]\d{1,2}(?![\d.,]*\d))", lambda m: re.sub(r"[.,]", "", m[1]) + " ½", t)
    return t


def faults(rec: dict, tr: str, en: str) -> dict[str, list[str]]:
    """What can be found wrong with the translations without a reader, in words the model can act on."""
    text = body(rec["text"])
    listed = sums(text)
    known = {s["value"] for s in listed} | {d.year for d in D.find_dates(rec["text"]) if d.year}
    known |= {int(v) for v in known}
    own = {n: [fold(w)[:5] for w in re.split(r"[\s-]+", TITLES.sub("", re.split(r"\s(?:b|bt|v)\.", n)[0])) if len(fold(w)) > 2 and w[0].isupper()]
           for n in names(text) if not NO_PARTY.fullmatch(n) and not (n == "Nazar" and "Nazar olun" in text)}  # any word of the person's own name will do: 'Berberler Şeyhi Yakub' may become 'the sheikh Yakub'
    if re.search(r"\bsenesi|\w (?:Muharrem|Safer|Reb[îi]|Cum[âa]d|Cem[âa]z|Receb|Şa‘b[âa]n|Ramaz[âa]n|Şevv[âa]l|Zilka|Zilhicce)\w*[ıiuü]?[’'n ]", text):
        # 'yetmiş yedi senesi', 'yetmiş dokuz Şa‘bânı' = 1177, 1179
        known |= {v + c for v in word_numbers(text, "tr") if 1 <= v < 100 for c in (1000, 1100, 1200)}
    out = {}
    for lang, t in (("en", en), ("tr", tr)):
        f, ft, t = [], fold(t), halves(t)
        lost = [n for n, ws in own.items() if ws and not any(w in ft for w in ws)]
        if lost:
            f.append("it leaves out " + ", ".join(lost[:6]))
        have = digits_in(t) | word_numbers(t, lang)
        if re.search(r"half|½|buçuk", t):  # 'twenty-nine and a half', '29½'
            have |= {v + 0.5 for v in have | {float(x) for x in re.findall(r"(\d+)½", t)}}
        # 6.25 may be written 'six guruş and ten para' or 'six and a quarter guruş'
        gone = [s for s in listed if s["value"] >= 2 and s["value"] not in have and s["currency_normalized"] != "none"
                and not (s["value"] % 0.5 and {int(s["value"]), int(s["value"]) + 0.5} & have)]
        if gone:
            f.append("it lacks or changes the sum " + ", ".join(f"{s['value']:g} ({s['value_text']})" for s in gone[:5]))
        odd = strange_figures(rec["text"], re.sub(r"\[[^\]]*\]", " ", t), known)  # a note in brackets may say what the items add up to
        if odd:
            f.append("it has figures that are not in the record: " + ", ".join(f"{v:g}" for v in odd[:4]))
        for p in problems(text, t, lang):
            f.append({"short": "it is much shorter than the record", "copy": "it copies the Ottoman wording", "header": "it repeats the heading",
                      "English": "it has English words in it"}[p])
        for word, there, source in FAITH:
            if re.search(there, t, re.I) and not re.search(source, rec["text"] + rec.get("heading", ""), re.I):
                f.append(f"the record does not say '{word}'")
        if lang == "tr" and len(en) > 600 and len(t) < SHORT_TR * len(en):
            f.append("it leaves out part of the record")
        sent = [x for x in re.split(r"(?<=[.;])\s+", t) if len(x) > 40]
        if len(sent) - len(set(sent)) > 0:
            f.append("it repeats a sentence")
        if f:
            out[lang] = f
    return out


# --------------------------------------------------------------------------- runner
SHORT_TR = 0.72  # Turkish is about nine tenths as long as English
TURKISH = re.compile(r"\b(?:ve|için|bir|ile|olup|olarak|etti|edildi|istedi|bildirildi|ekmekçi)\b")
LONG = 3000  # characters; above this the translations are made in pieces
PIECE = 1500


class LocalExtractor:
    def __init__(self, name: str, model: str, memory: Memory, out_dir: Path, num_ctx: int = 8192):
        self.name, self.model, self.memory, self.num_ctx = name, model, memory, num_ctx
        self.dir = out_dir / name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.glossary = load_glossary()
        self.version = LOCAL_VERSION + "+" + hashlib.sha256((SYSTEM + json.dumps(SCHEMA) + GLOSSARY.read_text(encoding='utf-8')).encode()).hexdigest()[:8]

    def done(self, rec: dict) -> bool:
        f = self.dir / f"{rec['record_id']}.json"
        if not f.exists():
            return False
        d = json.loads(f.read_text(encoding="utf-8"))
        return d["status"] == "ok" and d["text_sha256_16"] == rec["text_sha256_16"]

    def ask(self, messages, schema, cap, usage):
        r = chat(self.model, messages, schema, cap, self.num_ctx)
        usage["input_tokens"] += r["in"]
        usage["output_tokens"] += r["out"]
        usage["calls"] += 1
        if r["stop"] != "stop":
            raise ValueError(f"answer cut off after {r['out']} tokens")
        return json.loads(r["text"])

    def run(self, rec: dict, vol: dict) -> dict:
        t0, usage, errors, x, notes = time.time(), {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "calls": 0}, [], None, {}
        text, n = body(rec["text"]), len(body(rec["text"]))
        score, ex = self.memory.nearest(text, rec["record_id"])
        head = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": request_text(ex[1], ex[7], self.glossary)},
                {"role": "assistant", "content": json.dumps(example_answer(ex), ensure_ascii=False)}]
        ask = {"role": "user", "content": request_text(rec["text"], rec["heading"], self.glossary)}
        try:
            if n <= LONG:
                ans = self.ask([*head, ask], SCHEMA, 900 + int(1.4 * n), usage)
                without_date(rec, ans)
                notes = faults(rec, ans["tr"], ans["en"])
                if notes:
                    try:  # a long record is sent again without the example: all of it would not fit in the model's window
                        ans = self.again([*head, ask] if n < 1800 else [head[0], ask], ans, notes, rec, n, usage)
                    except ValueError as e:  # the second answer is unusable: the first one stays, its faults are noted
                        notes["retry"] = [str(e)[:200]]
            else:
                ans = self.ask([head[0], {**ask, "content": ask["content"] + "\nLeave out en and tr this time."}], FACTS, 2500, usage)
                got = [self.piece(c, usage) for c in chunk_text(text, PIECE)]
                ans |= {k: "\n".join(g[k] for g in got) for k in ("en", "tr")}
            without_date(rec, ans)
            notes = faults(rec, ans["tr"], ans["en"]) | {k: v for k, v in notes.items() if k == "retry"}
            if TURKISH.search(ans["summary"]):
                ans["summary"] = self.ask([{"role": "user", "content": "Translate into one plain English sentence of at most 25 words. Keep the names.\n"
                                            + ans["summary"]}], _obj(summary=_S), 150, usage)["summary"]
            x = assemble(ans, rec, vol)
        except Exception as e:  # noqa: BLE001 - logged with the record; the run goes on
            errors.append(f"{type(e).__name__}: {e}"[:400])
        usage["seconds"] = round(time.time() - t0, 1)
        res = {"record_id": rec["record_id"], "text_sha256_16": rec["text_sha256_16"], "prompt_version": self.version, "model_name": self.name,
               "model": f"ollama/{self.model}", "effort": None, "split_mode": n > LONG, "call_mode": "local", "constrained": True,
               "status": "ok" if x else "failed", "errors": errors, "schema_repairs": [], "usage": usage, "example": [ex[0], score],
               "faults": notes, "extraction": x, "finished_at": dt.datetime.now(dt.timezone.utc).isoformat()}
        tmp = self.dir / f"{rec['record_id']}.json.tmp"
        tmp.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.dir / f"{rec['record_id']}.json")
        return res

    def again(self, asked: list[dict], ans: dict, notes: dict, rec: dict, n: int, usage: dict) -> dict:
        """The faulty translation once more, with the fault named; kept only if the checks find less wrong with it."""
        want = _obj(**{k: _S for k in notes})
        why = "; ".join(f"{k}: {', '.join(v)}" for k, v in notes.items())
        new = self.ask([*asked, {"role": "assistant", "content": json.dumps(ans, ensure_ascii=False)},
                        {"role": "user", "content": f"Not right yet - {why}. Write {' and '.join(notes)} again, complete and corrected."}],
                       want, 500 + int(0.9 * n * len(notes)), usage)
        for k in notes:
            left = faults(rec, new[k] if k == "tr" else ans["tr"], new[k] if k == "en" else ans["en"]).get(k, [])
            if len(left) < len(notes[k]):
                ans[k] = new[k]
        return ans

    def piece(self, c: str, usage: dict) -> dict:
        return self.ask([{"role": "system", "content": SYSTEM}, {"role": "user", "content": "Give only en and tr for this passage of a longer record.\n"
                         f"RECORD: {c}\nWORDS: {words_for(c, self.glossary)}"}], TRANSLATIONS, 500 + int(1.4 * len(c)), usage)


def keep_awake(on: bool) -> None:
    """Windows: no sleep while this process works. Ends with the process; no power setting is changed."""
    import sys

    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))


def run_queue(ex: LocalExtractor, records: list[dict], volumes: dict[str, dict], hours: float | None = None) -> dict:
    """One record after another (a second request would only slow the first). The hand-made examples are left out. Records with the same worked example follow each other,
    shortest first: Ollama then reads the instructions and the example only once.
    Stops by itself after `hours` or after five failures in a row; records already done are skipped."""
    group = {r["record_id"]: ex.memory.nearest(body(r["text"]), r["record_id"])[1][0] for r in records}
    todo = sorted((r for r in records if r["record_id"] not in ex.memory.made and not ex.done(r)), key=lambda r: (group[r["record_id"]], r["n_chars"]))
    total, t0, bad = sum(r["n_chars"] for r in todo), time.time(), 0
    seen = ok = 0
    keep_awake(True)
    try:
        for i, rec in enumerate(todo, 1):
            if hours and time.time() - t0 > hours * 3600:
                break
            res = ex.run(rec, volumes[rec["volume_id"]])
            seen += rec["n_chars"]
            ok += res["status"] == "ok"
            bad = 0 if res["status"] == "ok" else bad + 1
            left = (time.time() - t0) / seen * (total - seen) / 3600
            print(f"{i}/{len(todo)} {rec['record_id']} {res['status']} {res['usage']['seconds']:.0f}s left~{left:.1f}h "
                  f"{'; '.join(res['errors'] + [f'{k}: {v}' for k, v in res['faults'].items()])}", flush=True)
            if i % 10 == 0:
                unload(ex.model)
            if bad == 5:
                print("STOP: five failures in a row", flush=True)
                break
    finally:
        keep_awake(False)
    return {"ok": ok, "of": len(todo)}
