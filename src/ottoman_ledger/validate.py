"""Deterministic validation of one LLM extraction against its source record.

Produces a list of issues {level: error|warning, code, path, detail}. No LLM involved.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

from . import dates as D

CURRENCY_MAP = [
    (r"akç|akça|osmânî|osmani", "akce"),
    (r"guruş|gurûş|kuruş|gurus|kurus|riyâl|riyal|esedî|esedi|zolota", "kurus"),
    (r"\bpara\b|pâre", "para"),
    (r"filori|flori|altın|altun|sultânî|sultani|şerîfî|şerifi|eşrefî|zer-i|zincirli|mahbûb|fındık|zeheb|sikke-i hasene", "gold_coin"),
    (r"kese|kîse", "kese"),
    (r"\byük\b", "yuk"),
    (r"dînâr|dinar", "dinar"),
]


def fold(s: str) -> str:
    s = (s or "").replace("İ", "i").replace("I", "ı").lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).replace("ı", "i")
    s = s.replace("­", "")
    return re.sub(r"[^0-9a-zçğöşü]+", "", s)


def supported(quote: str, source_folded: str, threshold: float = 0.85) -> bool:
    """See _supported; retried without the model's own parenthetical glosses, e.g.
    'b. merhûm Hüseyin (father, merhûm)', unless the parenthesis itself is in the source."""
    if _supported(quote, source_folded, threshold):
        return True
    stripped = re.sub(r"\s*\([^()]*\)", "", quote or "")
    return stripped != quote and bool(fold(stripped)) and _supported(stripped, source_folded, threshold)


def _supported(quote: str, source_folded: str, threshold: float = 0.85) -> bool:
    """True if the quote (possibly with … / ... elisions, or several quotes joined by ';' / '|')
    occurs in the source."""
    if not quote:
        return False
    pieces = [p for p in re.split(r"\.\.\.|…|\[\.\.\.\]|;|\||\s/\s", quote) if fold(p)]
    if not pieces:
        return False
    for p in pieces:
        fp = fold(p)
        if fp in source_folded:
            continue
        if len(fp) < 12:
            return False
        # fuzzy: best matching window
        sm = SequenceMatcher(None, source_folded, fp, autojunk=False)
        m = sm.find_longest_match(0, len(source_folded), 0, len(fp))
        if m.size / len(fp) < threshold:
            # sliding comparison around the longest match
            start = max(0, m.a - m.b)
            window = source_folded[start : start + len(fp) + 10]
            if SequenceMatcher(None, window, fp, autojunk=False).ratio() < threshold:
                return False
    return True


TR_UNITS = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9}
TR_TENS = {"on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50, "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90}
# distributive numerals (ikişer "two each") and ordinals (yirminci) -> cardinal stem
DISTRIBUTIVE = {"birer": "bir", "ikişer": "iki", "üçer": "üç", "dörder": "dört", "beşer": "beş", "altışar": "altı",
                "yedişer": "yedi", "sekizer": "sekiz", "dokuzar": "dokuz", "onar": "on", "yirmişer": "yirmi",
                "otuzar": "otuz", "kırkar": "kırk", "ellişer": "elli", "altmışar": "altmış", "yetmişer": "yetmiş",
                "seksener": "seksen", "doksanar": "doksan", "yüzer": "yüz", "biner": "bin"}
NUM_MORPH = sorted(list(TR_UNITS) + list(TR_TENS) + ["yüz", "bin", "yük"], key=len, reverse=True)
# typos in the printed editions ('elliş beş', 'otanz', 'kırı bir')
NUM_TYPOS = {"elliş": "elli", "otanz": "otuz", "otaz": "otuz", "kırı": "kırk", "kırq": "kırk", "kırç": "kırk",
             "kırık": "kırk", "eli": "elli", "ellü": "elli", "otmaz": "otuz", "otu": "otuz", "dörd": "dört",
             "yed": "yedi", "atmış": "altmış", "dörde": "dört"}
# case / possessive endings on a number word: 'dört yüzünü', 'iki binini', 'yüz kırkını', 'beş yüzden'
NUM_ENDINGS = ("ünü", "ünün", "ü", "ün", "unu", "u", "ini", "ını", "inin", "ının", "i", "ı", "in", "ın", "sini", "sın",
               "sin", "si", "sı", "den", "dan", "ten", "tan", "e", "a", "ye", "ya", "de", "da", "ne", "na",
               "üne", "una", "ine", "ına", "sine", "sına", "lık", "lik", "luk", "lük", "sını", "sunu", "sünü", "dir", "dır",
               "dür", "dur", "dı", "di")  # yüzüne, altısına: dative after the possessive


def _strip_num_ending(tok: str) -> str:
    if tok in NUM_MORPH or tok.startswith("altın"):  # altın (gold coin), not altı + ending
        return tok
    for m in NUM_MORPH:
        if m != "on" and tok.startswith(m) and tok[len(m):] in NUM_ENDINGS:
            return m
    return tok


def _split_fused(tok: str) -> list[str]:
    """'ikiyüz' -> ['iki', 'yüz']; returns [tok] when it is not a pure concatenation of numerals."""
    out, i = [], 0
    while i < len(tok):
        for m in NUM_MORPH:
            if tok.startswith(m, i):
                out.append(m); i += len(m); break
        else:
            return [tok]
    return out


def _num_tokens(text: str) -> list[str]:
    # editorial brackets inside words ("yü[z]") are dropped before tokenising
    # Turkish dotted/dotless capitals first: "İki".lower() would give "i̇ki" and lose the number
    text = re.sub(r"<<[^<>]*>>", " ", text)  # text struck out in the register ('<<elli>> beşer')
    # 'otuz sekiz kere yüz bin' = 38 x 100,000, the same as 'otuz sekiz yük'
    text = re.sub(r"\bker+e\s+yüz\s+bin\b", " yük ", text, flags=re.I)
    # rates: 'yüzde dört' (4 in 100), 'binde elli', 'onda bir', 'ona on bir' (10 for 11): the base is not part
    # of the number
    text = re.sub(r"\b(yüzde|binde|onda)\b", " | ", text, flags=re.I)
    text = re.sub(r"\bon[au]\b", " on | ", text, flags=re.I)
    t = re.sub(r"\[\d{1,3}[ab]\]", " ", text.replace("İ", "i").replace("I", "ı").lower())  # folio markers '[29a]'
    t = re.sub(r"[\[\]]", "", t).replace("â", "a").replace("î", "i").replace("û", "u")
    toks = re.findall(r"[a-zçğıöşüâîû]+", t)
    # 'her biri / her birine' = each (one), a pronoun, not the number one
    toks = [w for i, w in enumerate(toks) if not (i and toks[i - 1] == "her" and w.startswith("bir"))]
    toks = [DISTRIBUTIVE.get(t.replace("altmis", "altmış"), t.replace("altmis", "altmış")) for t in toks]
    toks = [_strip_num_ending(NUM_TYPOS.get(t, t)) for t in toks]
    return [x for t in toks for x in _split_fused(t)]


def _runs(toks: list[str]) -> list[tuple[int | None, int]]:
    """Value of each maximal run of number words, with the index of the token that follows it.
    A run followed by 'buçuk' (half) has value None (fractional; not checked)."""
    big = {"bin": 1000, "milyon": 1_000_000, "yük": 100_000}
    # word order inside a group (below bin): [unit] yüz, ten, unit. A word out of that order starts a new run:
    # 'kırk elli' (forty or fifty), 'üç dört guruş', 'bir bir akçe' are two numbers, not their sum.
    after = {"unit": {None, "ten", "hund"}, "ten": {None, "hund"}, "hund": {None, "unit"}}
    out, total, cur, seen, last, i = [], 0, 0, False, None, 0
    while i < len(toks):
        t = toks[i]
        cls = "unit" if t in TR_UNITS else "ten" if t in TR_TENS else "hund" if t in ("yüz", "yuz") else None
        if cls and seen and last not in after[cls]:
            out.append((total + cur, i))
            total, cur, seen, last = 0, 0, False, None
        if t in TR_UNITS:
            cur += TR_UNITS[t]; seen = True; last = "unit"
        elif t in TR_TENS:
            cur += TR_TENS[t]; seen = True; last = "ten"
        elif t in ("yüz", "yuz"):
            cur = (cur or 1) * 100; seen = True; last = "hund"
        elif t in big:
            total += (cur or 1) * big[t]; cur = 0; seen = True; last = None
        elif t == "ve" and seen:
            pass
        elif seen:
            out.append((None if t in ("buçuk", "bucuk") else total + cur, i))
            total, cur, seen, last = 0, 0, False, None
        i += 1
    if seen:
        out.append((total + cur, i))
    return out


def turkish_words_to_int(text: str) -> int | None:
    runs = _runs(_num_tokens(text))
    return runs[0][0] if runs else None


def turkish_word_amounts(text: str) -> set[float]:
    """Every value the number words in an amount text can stand for: each run on its own, and
    'X guruş Y para' / 'X kuruş Y pâre' as X + Y/40 (40 para to the guruş)."""
    toks = _num_tokens(text)
    runs = _runs(toks)
    out = {float(v) for v, _ in runs if v is not None}
    for word, frac in (("sülüsan", 2 / 3), ("sulusan", 2 / 3), ("sülüs", 1 / 3), ("sulus", 1 / 3), ("rub", 0.25),
                       ("nısf", 0.5), ("nisf", 0.5)):
        if any(t.startswith(word) for t in toks):
            out |= {float(v) + frac for v, _ in runs if v is not None}
            break
    # 'bir rub‘ guruş' = 1/4, 'üç rub‘' = 3/4, 'bir sülüs' = 1/3 (a fraction on its own)
    for v, end in runs:
        if v is not None and end < len(toks):
            for word, den in (("rub", 4), ("sülüs", 3), ("sulus", 3), ("nısf", 2), ("nisf", 2)):
                if toks[end].startswith(word) and not toks[end].startswith("sülüsan"):
                    out.add(v / den)
    # 'yirmi iki buçuk' = 22 1/2 ('buçuk' ends a run with no value in _runs)
    btoks = ["|" if t in ("buçuk", "bucuk") else t for t in toks]
    for v, end in _runs(btoks):
        if v is not None and end < len(btoks) and btoks[end] == "|" and end < len(toks) and toks[end] in ("buçuk", "bucuk"):
            out.add(v + 0.5)
    # 'on sekiz guruş üç rub‘' = 18 3/4
    for (v1, _), (v2, end2) in zip(runs, runs[1:]):
        if v1 is not None and v2 in (1, 2, 3) and end2 < len(toks) and toks[end2].startswith("rub"):
            out.add(float(v1) + v2 / 4)
    for (v1, end1), (v2, end2) in zip(runs, runs[1:]):
        if v1 is None or v2 is None:
            continue
        if end1 >= len(toks) or end2 >= len(toks):
            continue
        if re.match(r"(guruş|gurus|kuruş|kurus)", toks[end1]) and re.match(r"(para|pâre|pare)", toks[end2]):
            out.add(v1 + v2 / 40)
        if re.match(r"(forint|filori)", toks[end1]) and re.match(r"(kırisiye|kreuzer|kırayçer)", toks[end2]):
            out.add(round(v1 + v2 / 60, 6))  # 60 kreuzer to the (conventional) forint
    return out


# (record, event, amount index, value) -> note: amounts read by hand against the transcription and found right,
# though the number words do not parse to the value (a scribe's omitted 'yüz', a sum of two figures, a
# range, a share in a table). The validator reports them as 'amount_value_hand_checked' (info), not as errors.
HAND_CHECKED_AMOUNTS: dict[tuple[str, str, int, float], str] = {
    ('eyp037-00500', 'e4', 40, 190020.0): "'yüz doksan kebîr yirmi', 'kebîr' being a slip for 'bin': the 40 items add up to 190,020",
    ('eyp037-00490', 'e1', 2, 57680.0): "'altı yedi bin altı yüz seksen' is garbled; 412 sheep at 140 = 57,680",
    ('eyp037-00454', 'e6', 0, 910.0): "'dokuz on' with 'yüz' left out; 2,270 less 1,360 = 910",
    ('eyp037-00233', 'e5', 4, 5400.0): "'beş bin akçe dört yüz akçe' = 5,400 (18 piles at 300)",
    ('eyp037-00114', 'e2', 3, 25.0): "'yirmi beşerlik' = the coin of 25",
    ('eyp037-00056', 'e1', 1, 800.0): "'yedi sekiz yüz pereme' = 700 or 800; 7,200 akçe at 9 each make it 800",
    ('rsm272-00500', 'e10', 0, 54270.0): "'elli dört bin iki yüz' with 'yetmiş' left out; the same sum is 54,270 three times in the record",
    ('rsm272-00326', 'e7', 0, 2000.0): "'iki bi guruş' for 'iki bin': the two sums of 1,000 added",
    ('rsm272-00314', 'e2', 2, 150.0): "'on beş [yüz elli]': the editors correct 15 to 150 (ten years of service at 15)",
    ('ist003-00380', 'e1', 0, 65050.0): "'altmış ben bin elli': 'ben' is a slip for 'beş' (60 + 5 thousand and 50)",
    ('ist003-00370', 'e5', 0, 2800.0): "'iki bin sekiz' with the scribe's 'yüz' left out; the settlement is for 'iki bin sekiz yüz'",
    ('ist003-00194', 'e3', 0, 9800.0): "'dokuz bin sekiz bin yüz' is garbled; 18,500 less 7,000 less 1,700 = 9,800",
    ('ist003-00194', 'e1', 3, 9800.0): "'dokuz bin sekiz bin yüz' is garbled; 18,500 less 7,000 less 1,700 = 9,800",
    ('eyp019-00259', 'e2', 2, 14500.0): "'yüz kırk beşer akçe hesâbı üzre ... yüz re’s koyun' = 100 sheep at 145",
    ('bab054-00051', 'e3', 0, 950.0): "'dokuz elli' with the scribe's 'yüz' left out; the claim is for 950",
    ('glt259-00353', 'e1', 2, 41820.0): "'bir[kırk] bin sekiz yüz yirmi': the editors supply 'kırk'; 41,820 = 820 x 51",
    ('glt259-00217', 'e6', 0, 2000.0): "'dört bin akçenin nısfı' = half of 4,000",
    ('glt259-00217', 'e5', 0, 1800.0): "'üç bin altı yüz akçenin nısfı' = half of 3,600",
    ('ist334-00124', 'e4', 9, 20000.0): "'her yirmi binde on guruş' = for every 20,000; not a rate per thousand",
    ('ist334-00257', 'e4', 0, 1400000.0): "'bir milyon dört yüz bu kadar bin' = 1,400,000 and some: 'bin' belongs to 'dört yüz'",
    ('ksm019-00676', 'e4', 3, 205471.0): "'iki yük ile beş bin dört yüz yetmiş bir' = 205,471",
    ('ksm019-00676', 'e2', 3, 205471.0): "'iki yük ile beş bin dört yüz yetmiş bir' = 205,471",
    ('ksm019-00676', 'e4', 0, 216771.0): "'iki yük ile on altı bin yedi yüz yetmiş bir' = 216,771; 'dört' is the rate of the para",
    ('ksm019-00676', 'e2', 0, 216771.0): "'iki yük ile on altı bin <<iki yüz>> yedi yüz yetmiş bir' = 216,771; 'dörder' is the rate of the para",
    ('ksm019-00061', 'e6', 2, 36730.0): "the sum runs on in the next line of the column: 'otuz altı bin yedi | yüz otuz guruşu'",
    ('ksm019-00061', 'e6', 1, 36730.0): "the sum runs on in the next line of the column: 'otuz altı bin yedi | yüz otuz guruşu'",
    ('ksm019-00597', 'e8', 0, 2340.0): "'meblağ-ı mezbûr' refers back to the 2,340 sağ akçe of the auction; 'iki' counts the shares",
    ('ksm019-00532', 'e7', 0, 0.0): "'bir akçe kalmadı' = nothing left",
    ('ksm019-00314', 'e7', 1, 75.0): '25 guruş of dower and 50 guruş of loan, claimed and proved together as 75',
    ('glt090-00119', 'e3', 0, 980.0): "'dokuz seksen' with the scribe's 'yüz' left out: a year's rent on a shop sold for 6,000",
    ('ist154-00220', 'e2', 0, 7000.0): "'yedi sekiz bin' = 7,000 to 8,000, a range; the lower end",
    ('ist154-00220', 'e3', 0, 700.0): "'yedi sekiz yüz' = 700 to 800, a range; the lower end",
    ('ist154-00220', 'e5', 0, 4000.0): "'lâ-ekal dört-beş bin' = at least 4,000 to 5,000; the lower end",
    ('ahi001-00364', 'e2', 0, 2400.0): "'iki bin dört' with the scribe's 'yüz' left out (as in 'bin üç yirmi dokuz')",
    ('ahi001-00423', 'e6', 1, 12000.0): "'on [i]ki bin': the edition drops a letter; its half is the 6,000 claimed",
    ('bab151-00035', 'e8', 0, 2500.0): "'iki bin beş' with the scribe's 'yüz' left out",
    ('bab151-00190', 'e1', 0, 1329.0): "'bin üç yirmi dokuz' with the scribe's 'yüz' left out",
    ('bab151-00352', 'e1', 2, 43.0): "30 guruş plus the 13 guruş added ('dahi zam'), stated as one sum",
    ('bab397-00059', 'e1', 2, 927.5): "'dokuz yirmi yedi buçuk' (yüz left out) = 777 1/2 + 150, the two sums it totals",
    ('bab397-00195', 'e2', 0, 301.0): "the editors correct the figure to 'üç yüz bir', and the record repeats 'üç yüz bir guruş'",
    ('blt001-00124', 'e4', 0, 637.0): "'altı yüzyedi otuz yedi': a slip in the edition for 'altı yüz otuz yedi'",
    ('blt001-00535', 'e1', 0, 15300.0): "'on beş bin üç üz': 'üz' is a misprint of 'yüz'",
    ('bsk063-00237', 'e1', 2, 0.5): 'two for one akçe = half an akçe each',
    ('bsk063-00237', 'e6', 1, 0.5): 'two for one akçe = half an akçe each',
    ('bsk063-00237', 'e8', 2, 0.5): 'two for one akçe = half an akçe each',
    ('dpm001-00606', 'e2', 1, 19.0417): '18 guruş + 38 para + 11 akçe = 19.0417 guruş',
    ('evk673-00024', 'e3', 2, 11.3): '1,130 guruş at 100 guruş to the Ottoman lira = 11.3 lira',
    ('evk673-00071', 'e6', 0, 200.0): '20,000 guruş at 100 guruş to the Ottoman lira = 200 lira',
    ('eyp003-00042', 'e1', 0, 700.0): "'yedi yüz? [bin]': the editors doubt the reading; 700 as read, the bracketed 'bin' noted",
    ('eyp049-00141', 'e6', 0, 0.5): 'half (buçuk) a masura of water',
    ('eyp061-00072', 'e4', 0, 0.5): 'half (buçuk) a masura of water',
    ('eyp061-00197', 'e1', 0, 11500.0): "'on bir bin [39b(1)] beş yüz' = 11,500; a folio marker splits the number",
    ('eyp074-00395', 'e9', 0, 14500.0): '10,000 principal plus 4,500 interest, stated as one sum',
    ('eyp082-00198', 'e1', 1, 450.0): '150 plus 300 esedî guruş interest on the two loans, stated as one sum',
    ('eyp163-00039', 'e3', 1, 1170.0): "'bin yüz seksen [yetmiş]': the editors correct seksen to yetmiş, 1,170",
    ('eyp163-00039', 'e4', 0, 1170.0): "'bin yüz seksen [yetmiş]': the editors correct seksen to yetmiş, 1,170",
    ('eyp182-00119', 'e1', 0, 0.1): "'onda bir' = one tenth",
    ('glt005-00188', 'e3', 0, 3294.0): "'doksan dö rt' = doksan dört, split in the edition",
    ('glt020-00555', 'e1', 61, 1070.0): "table value '1 070' = 1,070 akçe",
    ('glt037-00096', 'e2', 1, 0.125): "'sekizde bir' = one eighth",
    ('glt046-00141', 'e6', 2, 505184.0): '500,000 + 5,184, written as two parts',
    ('glt046-00141', 'e6', 4, 642816.0): 'altı yük (600,000) + 42,816, written as two parts',
    ('glt046-00142', 'e1', 0, 505184.0): '500,000 + 5,184, written as two parts',
    ('glt046-00145', 'e2', 0, 302388.0): '300,000 + 2,388, written as two parts',
    ('glt065-00160', 'e7', 0, 220000.0): "'iki yük yirmi' with 'bin' left out; the same sum is 'iki kere yüz bin ve yirmi bin' in e5",
    ('has003-00164', 'e1', 0, 56.0): "'elli alt(…)' completed as elli altı; the edition has a gap in the last word",
    ('has010-00010', 'e2', 1, 120.0): "'yüz yirmisi bir guruş' = 120 akçe to the guruş, a rate",
    ('ist020-00354', 'e4', 0, 21025.0): "'yirmi bir bin ile yirmi beş' = 21,025",
    ('ist020-00354', 'e9', 0, 21025.0): "'yirmi bir bin ile yirmi beş' = 21,025",
    ('ist033-00119', 'e8', 0, 594.0): "'beş doksan dört' with the scribe's 'yüz' left out",
    ('ist044-00118', 'e5', 2, 400.0): 'half (nısf) of 800',
    ('ist044-00176', 'e2', 0, 750.0): "'dört yüz [yedi yüz] elli': the editors correct to 750",
    ('ist056-00068', 'e5', 1, 392.0): 'two payments of 196',
    ('ist138-00278', 'e11', 1, 0.375): '6 mıh of a horse share (16 mıh) = 0.375',
    ('ist138-00278', 'e7', 2, 0.375): '6 mıh of a horse share (16 mıh) = 0.375',
    ('ist147-00019', 'e15', 1, 1747.0): "'bin yedi kırk yedi' with the scribe's 'yüz' left out",
    ('ist147-00034', 'e1', 7, 2500.0): "'iki beş yüz' with the scribe's 'bin' left out",
    ('ist154-00033', 'e6', 0, 300.0): "'üç beş yüz' = 300 to 500, a range; this is its lower end",
    ('ist154-00035', 'e2', 0, 150000.0): "'yüz elli iki yüz binden ziyâde' = 150,000 to 200,000; the lower end",
    ('ist154-00108', 'e5', 0, 0.25): "'birer çeyrek' = a quarter each",
    ('ist191-00458', 'e6', 2, 100000.0): "'doksan beş bin [yüz bin]': the editors correct to 100,000",
    ('ist191-00476', 'e5', 0, 485600.0): "with the editors' [bin], 485,600",
    ('ist211-00126', 'e5', 0, 5850.0): "'beş bin sekiz elli' with the scribe's 'yüz' left out",
    ('mah003-00025', 'e1', 2, 2000.0): '20 French gold coins at 100 guruş, to be changed into twenty-guruş notes: 2,000 guruş',
    ('mah003-00033', 'e3', 1, 5964.0): "'beş dokuz yüz altmış dört' with the scribe's 'bin' left out",
    ('mpm001-00050', 'e5', 0, 17446.0): 'the record gives this share as 17,446 (= 50,000 - 26,710 - 5,844) and later as 17,444',
    ('mpm001-00151', 'e2', 0, 3500.0): "'beş yüzguruş' written as one word in the edition",
    ('mpm001-00571', 'e14', 0, 800.0): "'yüzguruş' written as one word in the edition",
    ('rsm021-00043', 'e4', 1, 6000.0): "'altı yedi bin' = 6,000 to 7,000, a range; the lower end",
    ('rsm040-00209', 'e5', 0, 27000.0): "'yedi ile yirmi bin' = seven and twenty thousand, 27,000",
    ('rsm040-00209', 'e5', 1, 137000.0): "'yedi ile yüz otuz bin' = seven and a hundred and thirty thousand, 137,000",
    ('rsm080-00037', 'e2', 3, 1300.0): "'bin riyâlî üç yüz riyâlî' = 1,000 + 300",
    ('rsm080-00170', 'e4', 1, 1254.0): "the first 'bin' is repeated text; 1,254 as stated after it",
    ('rsm080-00185', 'e7', 0, 900.0): "'meblağ-ı mezbûr dokuz' refers back to 'dokuz yüz riyâlî kuruş' earlier in the record",
    ('rsm080-00266', 'e5', 0, 25.0): "'beşakçeyi' = beş akçeyi, run together in the edition",
    ('rsm080-00288', 'e5', 26, 1430.0): "'bir dört yüz otuz' with the scribe's 'bin' left out",
    ('rsm080-00288', 'e5', 35, 75.0): "'beşakçe' = beş akçe, run together in the edition",
    ('usk001-00614', 'e3', 3, 1.0): 'one akçe for two or three loads, a rate',
    ('usk001-00689', 'e2', 0, 453.0): "'dört yüz altmış [elli üç]': the editors correct to 453",
    ('usk002-00188', 'e1', 0, 124.0): "'dör [t]' = dört, the editors complete the word",
    ('usk002-00729', 'e1', 0, 34.0): "'[dö] rt' = dört, the editors complete the word",
    ('usk005-00005', 'e1', 0, 4900.0): "'beşbinden yüz akçe eksik' = 100 short of 5,000",
    ('usk005-00473', 'e2', 1, 3000.0): "'üç bin ve üç binden aşağısın' = 3,000 or less",
    ('usk017-00188', 'e1', 0, 4400.0): "'dört bin dört yüz üç yüz' is garbled; 4,000 of it is a loan, and 4,400 is the debt the model read",
    ('usk017-00518', 'e1', 1, 1600.0): '50 sheep at 32 akçe each = 1,600',
    ('usk026-00706', 'e1', 0, 1590.0): "'bin beş yüz ... doksan' = 1,590",
    ('usk026-00740', 'e5', 0, 3000.0): "'üç verdik' = we paid three [thousand]; the settlement was 'üç bin akçe'",
    ('usk084-00264', 'e1', 0, 1960.0): "'iki binden kırk akçe eksik' = 40 short of 2,000",
    ('usk084-00270', 'e2', 2, 1200.0): 'two at six hundred each',
    ('usk084-00464', 'e4', 0, 1000.0): "'on beş binden bini' = 1,000 of 15,000",
    ('usk084-01082', 'e1', 1, 500.0): "'iki binin beş yüz' = 500 of 2,000",
    ('usk084-01145', 'e3', 1, 12.0): 'two at six each',
    ('usk084-01167', 'e5', 1, 3.5): 'three whole and one half guruş',
}

NOTHING_LEFT = re.compile(r"\bbir\s+(akçe|habbe)|\bbir\s+nesne\b")
FRACTION_WORDS = re.compile(r"buçu|bucu|rub|sülüs|sulus|nısf|nisf|sümün|sumun|çeyrek|parmak|şinik|dirhem|pul\b|mıh|"
                            r"(guruş|gurus|kuruş|kurus)\w*\s+.*\b(akçe|akce|para|pâre|pare)")


def no_struck(text: str) -> str:
    """The text without page numbers and without words struck out in the register ('Çelebi b. <<Halil>> Abdullah'); same length."""
    return no_pages(re.sub(r"<<[^<>]{1,80}>>", lambda m: " " * len(m.group(0)), text))


def no_pages(text: str) -> str:
    """The text with the page numbers of the register ('yüz doksan [120] beş guruş') blanked out; every other character keeps its place."""
    return re.sub(r"(?<!\d)\[\d{1,3}(?:-?[abAB](?:-\d)?)?\](?!\d)", lambda m: " " * len(m.group(0)), text)


def digits_in(text: str) -> set[float]:
    out = set()
    text = re.sub(r"\[(\d+)\](?=\d)|(?<=\d)\[(\d+)\]", r"\1\2", text)  # 'sene [11]79' is one figure
    for m in re.finditer(r"\d[\d.,]*", text):
        s = m.group(0).rstrip(".,")
        cands = {s.replace(",", "").replace(".", ""), s.replace(",", ".") if s.count(",") == 1 and len(s.split(",")[1]) <= 2 else ""}
        for c in cands:
            try:
                if c:
                    out.add(float(c))
            except ValueError:
                pass
    return out


EN_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
          "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
          "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
          "seventy": 70, "eighty": 80, "ninety": 90}


def word_numbers(text: str, lang: str) -> set[float]:
    """All numbers written out as words in a translation (runs of number words)."""
    out: set[float] = set()
    if lang == "tr":
        vocab = set(TR_UNITS) | set(TR_TENS) | set(DISTRIBUTIVE) | {"yüz", "bin", "yük"}
        run: list[str] = []
        for tok in re.findall(r"[a-zçğıöşü]+", text.replace("İ", "i").lower()) + ["."]:
            if tok in vocab or all(x in vocab for x in _split_fused(tok)):
                run.append(tok)
            elif run:
                v = turkish_words_to_int(" ".join(run))
                if v:
                    out.add(float(v))
                run = []
    else:
        total = cur = 0
        seen = False
        for tok in re.findall(r"[a-z]+", text.lower().replace("-", " ")) + ["."]:
            if tok in EN_NUM:
                cur += EN_NUM[tok]; seen = True
            elif tok == "hundred" and seen:
                cur *= 100
            elif tok == "thousand" and seen:
                total += cur * 1000; cur = 0
            elif tok == "and" and seen:
                continue
            elif seen:
                out.add(float(total + cur)); total = cur = 0; seen = False
    return out


def _issue(level, code, path, detail=""):
    return {"level": level, "code": code, "path": path, "detail": str(detail)[:300]}


ORDINAL_DAYS = {"evvel": 1, "sânî": 2, "sani": 2, "sâlis": 3, "salis": 3, "râbi": 4, "rabi": 4, "hâmis": 5, "hamis": 5,
                "sâdis": 6, "sadis": 6, "sâbi": 7, "sabi": 7, "sâmin": 8, "samin": 8, "tâsi": 9, "tasi": 9, "âşir": 10, "asir": 10}


def _ordinal_day(expr: str) -> int | None:
    """'fî yevmi's-sâlis' (on the third day) -> 3."""
    m = re.search(r"yevm\w*\W+(?:\w{1,2}-)?(\w+)", expr.lower())
    if m:
        for k, v in ORDINAL_DAYS.items():
            if m.group(1).startswith(k):
                return v
    return None


def validate(ext: dict, rec: dict, volume: dict | None = None) -> tuple[list[dict], dict]:
    """Returns (issues, derived) where derived holds deterministic enrichments (date conversions)."""
    issues: list[dict] = []
    src = rec["text"] + " " + " ".join(rec.get("editor_notes") or []) + " " + rec.get("heading", "")
    sf = fold(src)
    if no_struck(rec["text"]) != no_pages(rec["text"]):  # or across struck-out words
        sf += " " + fold(no_struck(rec["text"]))
    if no_pages(rec["text"]) != rec["text"]:  # a name or a sum may run across a page number of the register
        sf += " " + fold(no_pages(rec["text"]))
    persons = {p["person_id"]: p for p in ext.get("persons", [])}
    places = {p["place_id"]: p for p in ext.get("places", [])}
    dates_ = {d["date_id"]: d for d in ext.get("dates", [])}
    events = {e["event_id"]: e for e in ext.get("events", [])}
    vy = (volume["hijri_start"], volume["hijri_end"]) if volume and volume.get("hijri_start") else None

    # -- support of quotes
    gap_in_source = bool(re.search(r"\(\s*\)|\(\s*(…|\.\.\.|°)\s*\)|…\?|\.\.+\?", src))
    for pid, p in persons.items():
        if re.fullmatch(r"\s*\[[^\]]+\]\s*", p["name_original"]):
            continue  # '[kadı]': a person the record mentions without a name, described in brackets (not a quote)
        if not fold(p["name_original"]) and gap_in_source:
            continue  # '( )', '(…)': the name is a gap in the edition, as the person entry says
        if not supported(p["name_original"], sf):
            toks = [fold(t) for t in re.findall(r"[^\s.]+", p["name_original"]) if len(fold(t)) > 2 and fold(t) not in ("ibn", "bin", "bint", "veled")]
            level = "warning" if toks and all(t in sf for t in toks) else "error"
            issues.append(_issue(level, "person_name_not_verbatim" if level == "warning" else "person_name_not_in_source",
                                 f"persons.{pid}", p["name_original"]))
        if not supported(p.get("evidence", ""), sf):
            issues.append(_issue("warning", "person_evidence_not_in_source", f"persons.{pid}", p.get("evidence")))
        if p.get("gender_explicit") and not supported(p.get("gender_evidence") or "", sf):
            issues.append(_issue("error", "gender_without_source_evidence", f"persons.{pid}", p.get("gender_evidence")))
        if p.get("religion_or_status_explicit") and not supported(p.get("status_evidence") or "", sf):
            issues.append(_issue("error", "status_without_source_evidence", f"persons.{pid}", p.get("religion_or_status_explicit")))
        if p.get("residence_place_id") and p["residence_place_id"] not in places:
            issues.append(_issue("error", "dangling_place_ref", f"persons.{pid}.residence_place_id", p["residence_place_id"]))
        for rel in p.get("relations", []):
            if rel.get("target_person_id") and rel["target_person_id"] not in persons:
                issues.append(_issue("error", "dangling_person_ref", f"persons.{pid}.relations", rel["target_person_id"]))
            if not supported(rel.get("evidence", ""), sf):
                issues.append(_issue("warning", "relation_evidence_not_in_source", f"persons.{pid}.relations", rel.get("evidence")))
    for w in ext.get("instrumental_witnesses", []):
        if not supported(w, sf):
            issues.append(_issue("warning", "witness_name_not_in_source", "instrumental_witnesses", w))
    for plid, pl in places.items():
        if not supported(pl["name_original"], sf):
            # the dictionary form of an inflected name ('Sarıgez sûkı' for 'Sarıgez sûkunda', 'Kostantıniyye-i
            # mahrûse' for 'Kostantıniyyeti'l-mahrûse'): every word's stem is in the source
            stems = [fold(t)[:max(3, len(fold(t)) - 3)] for t in re.findall(r"[^\s\-’'‘]+", pl["name_original"]) if len(fold(t)) > 2]
            level = "warning" if stems and all(st in sf for st in stems) else "error"
            issues.append(_issue(level, "place_name_not_verbatim" if level == "warning" else "place_name_not_in_source",
                                 f"places.{plid}", pl["name_original"]))
        if pl.get("modern_name") and fold(pl["modern_name"]) != fold(pl["name_original"]):
            issues.append(_issue("warning", "modern_identification_by_model", f"places.{plid}", f"{pl['name_original']} -> {pl['modern_name']}"))
        if pl.get("parent_place_id") and pl["parent_place_id"] not in places:
            issues.append(_issue("error", "dangling_place_ref", f"places.{plid}.parent_place_id", pl["parent_place_id"]))

    # -- dates: deterministic re-parse of the model-quoted expression
    derived_dates = {}
    for did, d in dates_.items():
        expr = d["expression"]
        if not supported(expr, sf):
            issues.append(_issue("error", "date_expression_not_in_source", f"dates.{did}", expr))
        hd = D.parse_expression(expr, vy)
        derived_dates[did] = hd.to_dict()
        if hd.precision != "unresolved":
            for fld, val in (("hijri_year", hd.year), ("hijri_month", hd.month), ("hijri_day", hd.day)):
                if d.get(fld) is not None and val is not None and d[fld] != val:
                    issues.append(_issue("warning", "date_component_model_vs_parser", f"dates.{did}.{fld}", f"model={d[fld]} parser={val}"))
            if d.get("hijri_day") and hd.day is None and hd.day_range and not (
                    str(d["hijri_day"]) in re.findall(r"\d+", expr) or _ordinal_day(expr) == d["hijri_day"]):
                # a day the model gave although the text names only a third of the month ('evâhir-i Şa‘bân');
                # 'fî 7 evâhır-ı Cumâdeyn' or 'evâil ... fî yevmi's-sâlis' do state the day
                issues.append(_issue("error", "model_fabricated_day_for_range", f"dates.{did}", expr))
        elif d.get("hijri_year"):
            issues.append(_issue("warning", "date_unparsed_model_only", f"dates.{did}", expr))
        if hd.year and vy and not (vy[0] - 1 <= hd.year <= vy[1] + 1):
            issues.append(_issue("warning", "date_outside_volume_range", f"dates.{did}", f"{hd.year} vs {vy}"))

    # -- events
    seen_sigs = set()
    for eid, e in events.items():
        path = f"events.{eid}"
        if not supported(e.get("evidence", ""), sf):
            issues.append(_issue("error", "event_evidence_not_in_source", path, e.get("evidence", "")[:120]))
        for part in e.get("participants", []):
            if part["person_id"] not in persons:
                issues.append(_issue("error", "dangling_person_ref", f"{path}.participants", part["person_id"]))
        for x in e.get("place_ids", []):
            if x not in places:
                issues.append(_issue("error", "dangling_place_ref", f"{path}.place_ids", x))
        for x in e.get("date_ids", []):
            if x not in dates_:
                issues.append(_issue("error", "dangling_date_ref", f"{path}.date_ids", x))
        if e.get("depends_on_event_id") and e["depends_on_event_id"] not in events:
            issues.append(_issue("error", "dangling_event_ref", f"{path}.depends_on_event_id", e["depends_on_event_id"]))
        et = (e.get("event_type", "") + " " + e.get("subcategory", "")).lower()
        if e["status"] == "completed_transaction" and re.search(r"alleg|claim|accus|complain|dava|lawsuit", et):
            issues.append(_issue("warning", "status_type_inconsistent", path, f"{e['status']} vs {e['event_type']}"))
        amts = e.get("amounts", [])
        for i, a in enumerate(amts):
            ap = f"{path}.amounts[{i}]"
            vt = a.get("value_text", "")
            if not supported(vt, sf):
                issues.append(_issue("error", "amount_text_not_in_source", ap, vt))
            num_words = turkish_words_to_int(vt)
            in_digits = a["value"] in digits_in(vt) or a["value"] in digits_in(src)
            if re.search(r"\byük\w*", vt.lower()):
                # amounts counted in yük (100,000 akçe, or a load of goods: 'yüz otuz yükü'): accept the
                # count of yük or its akçe value
                n_wo = turkish_words_to_int(re.sub(r"\byük\w*", " ", vt.lower()))
                if n_wo is not None and a["value"] in (n_wo, n_wo * 100_000):
                    num_words = a["value"]
                elif num_words is not None and abs(num_words - a["value"] * 100_000) < 1e-6:
                    num_words = a["value"]
            wa = turkish_word_amounts(vt)
            if a["value"] == 0 and NOTHING_LEFT.search(vt.lower()):
                wa = wa | {0.0}  # 'bir akçe ve bir habbe bâkī kalmadı': not one akçe remained, a balance of zero
            if num_words is not None and any(abs(w - a["value"]) < 1e-6 for w in wa):
                num_words = a["value"]
            elif (num_words is not None and a["value"] != int(a["value"]) and FRACTION_WORDS.search(vt.lower())
                  and any(w == int(a["value"]) for w in wa)):
                # whole part matches and the text names a fraction or a smaller unit ('iki yüz on altı guruş
                # seksen akçe' = 216.67, 'elli üç zirâ‘ sekiz parmak' = 53.33): the fraction is not checked
                num_words = a["value"]
            hand = HAND_CHECKED_AMOUNTS.get((rec.get("record_id"), eid, i, a["value"]))
            if hand and num_words is not None and not in_digits and abs(num_words - a["value"]) > 1e-6:
                issues.append(_issue("info", "amount_value_hand_checked", ap, f"value={a['value']} '{vt}': {hand}"))
            elif num_words is not None and not in_digits and abs(num_words - a["value"]) > 1e-6:
                issues.append(_issue("error", "amount_value_mismatch", ap, f"value={a['value']} words={num_words} '{vt}'"))
            elif num_words is None and not in_digits:
                issues.append(_issue("warning", "amount_value_unverified", ap, f"value={a['value']} '{vt}'"))
            co = (a.get("currency_original") or "").lower()
            if co:
                named = {n for rx, n in CURRENCY_MAP if re.search(rx, co)}
                if re.search(r"\blira", co):  # lira-yı Osmânî (gold, after 1844), not akçe-i Osmânî
                    named = (named - {"akce"}) | {"gold_coin", "other"}
                if "dirhem" in co:
                    named |= {"dirhem_money", "other"}  # dirhem is also a weight (e.g. of silver)
                    if re.search(r"fidd|fıdd|râyic|rayic", co):
                        named.add("akce")  # 'dirhemen fiddıyyen' (silver dirhams) = akçe in Arabic-language records
                if named and (len(named) > 1 or re.search(r"\baded\b|\badet\b", (a.get("value_text") or "").lower())):
                    named.add("other")  # several currencies in one sum ('akçe filori ile guruş'), or counted coins
                if re.search(r"\byük\w*", (a.get("value_text") or "").lower()):
                    # yük (100,000) also counts non-money units, e.g. inheritance shares ('kırk yük ... sehm')
                    named |= {"yuk"} if named else {"yuk", "other", "none"}
                if "kurus" in named:
                    named.add("foreign_silver_coin")
                if named and a["currency_normalized"] not in named:
                    issues.append(_issue("error", "currency_normalization_inconsistent", ap, f"{co} -> {a['currency_normalized']}"))
                if not supported(co, sf):
                    issues.append(_issue("warning", "currency_not_in_source", ap, co))
            j = a.get("equivalent_to_index")
            if j is not None:
                if not (0 <= j < len(amts)):
                    issues.append(_issue("error", "dangling_amount_ref", ap, j))
                else:
                    b = amts[j]
                    pair = {a["currency_normalized"], b["currency_normalized"]}
                    if pair == {"akce", "kurus"} and a["value"] and b["value"]:
                        ak = a["value"] if a["currency_normalized"] == "akce" else b["value"]
                        ku = b["value"] if a["currency_normalized"] == "akce" else a["value"]
                        ratio = ak / ku
                        if not (30 <= ratio <= 200):
                            issues.append(_issue("warning", "akce_per_kurus_implausible", ap, f"{ratio:.1f}"))
            for k in ("payer_person_id", "payee_person_id"):
                if a.get(k) and a[k] not in persons:
                    issues.append(_issue("error", "dangling_person_ref", f"{ap}.{k}", a[k]))
        for i, s in enumerate(e.get("assets", [])):
            if not supported(s.get("evidence", ""), sf) and not supported(s.get("description_original", ""), sf):
                issues.append(_issue("warning", "asset_evidence_not_in_source", f"{path}.assets[{i}]", s.get("description_original")))
            vi = s.get("value_amount_index")
            if vi is not None and not (0 <= vi < len(amts)):
                issues.append(_issue("error", "dangling_amount_ref", f"{path}.assets[{i}]", vi))
        # inventory reconciliation: sum(item values) vs stated total (same currency)
        items = [a for a in amts if a["amount_kind"] == "item_value"]
        totals = [a for a in amts if a["amount_kind"] == "total"]
        if items and totals:
            by_cur = {}
            for a in items:
                by_cur.setdefault(a["currency_normalized"], 0.0)
                by_cur[a["currency_normalized"]] += a["value"]
            for t in totals:
                s = by_cur.get(t["currency_normalized"])
                if s is not None and t["value"]:
                    rel = abs(s - t["value"]) / t["value"]
                    code = "inventory_total_matches" if rel <= 0.005 else "inventory_total_mismatch"
                    issues.append(_issue("info" if rel <= 0.005 else "warning", code, path,
                                         f"sum(items)={s:g} stated_total={t['value']:g} rel_diff={rel:.3f}"))
        sig = (e["category"], e["event_type"], tuple(sorted((a["value"], a["currency_normalized"]) for a in amts)))
        if amts and sig in seen_sigs:
            issues.append(_issue("warning", "possible_duplicate_event_amounts", path, str(sig)[:200]))
        seen_sigs.add(sig)

    # amounts double-booked across events
    amount_texts = {}
    for eid, e in events.items():
        for a in e.get("amounts", []):
            key = (fold(a.get("value_text", "")), a["value"], a["amount_kind"])
            amount_texts.setdefault(key, []).append(eid)
    for key, eids in amount_texts.items():
        if len(set(eids)) > 1 and key[0]:
            issues.append(_issue("warning", "same_amount_in_multiple_events", "events", f"{key[1]} in {sorted(set(eids))}"))

    # -- translations
    for lang in ("translation_tr", "translation_en"):
        t = ext.get(lang) or ""
        if not t.strip():
            issues.append(_issue("error", "translation_missing", lang))
            continue
        ratio = len(t) / max(1, len(rec["text"]))
        if ratio < 0.6 or ratio > 2.5:
            issues.append(_issue("warning", "translation_length_ratio", lang, f"{ratio:.2f}"))
        src_nums = {n for n in digits_in(no_pages(rec["text"])) if n >= 10}
        tr_nums = digits_in(t) | word_numbers(t, "en" if lang.endswith("en") else "tr")
        missing = [n for n in src_nums if n not in tr_nums]
        if src_nums and len(missing) / len(src_nums) > 0.2:
            issues.append(_issue("warning", "translation_drops_numbers", lang, f"{len(missing)}/{len(src_nums)} e.g. {missing[:5]}"))
        names = [p["name_original"].split()[0] for p in persons.values() if p.get("name_original")]
        if names:
            ft = fold(t)
            miss = [n for n in names if fold(n) and fold(n) not in ft]
            if len(miss) / len(names) > 0.3:
                issues.append(_issue("warning", "translation_drops_names", lang, f"{len(miss)}/{len(names)} {miss[:5]}"))

    if not events:
        issues.append(_issue("warning", "no_events_extracted", "events"))
    return issues, {"dates": derived_dates}


def status_from(issues: list[dict]) -> str:
    if any(i["level"] == "error" for i in issues):
        return "auto_checks_failed"
    if any(i["level"] == "warning" for i in issues):
        return "auto_checks_passed_with_warnings"
    return "auto_checks_passed"
