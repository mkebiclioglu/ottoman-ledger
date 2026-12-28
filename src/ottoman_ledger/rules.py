"""Facts of a record that need no language model: the attesting witnesses and the sums of money.

Small local models misread number words and mix the attesting witnesses with the parties, so for them these are read by rule
and given to the model as fixed facts (see local.py)."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from .validate import CURRENCY_MAP, DISTRIBUTIVE, NUM_MORPH, digits_in, no_struck, turkish_word_amounts

WITNESSES = re.compile(r"[ŞS][uü]h[ûu]d[üuûi][‘’']?l[- ]?\s?h[âa]l[^:\n]{0,12}:?\s*", re.I)
STOP = re.compile(r"^(?:ve\s+)?(?:gayruhum|gayruhüm|gayrihim|gayruhu|gayrihüm|ve\s*g[aâ]yr\w*|ve\s+sâir\w*|ve\s+sâ’ir\w*)\b.*$", re.I)
# words that stand between the number and the coin: 'kırk kıt‘a esedî guruş', 'bin nakd-i râyic fi’l-vakt akçe'
COIN = (r"(?:(?:aded|kıt[‘’]?a|nak[iı]?d(?:-i)?|fıddî|Osmânî|râyic\w*|râyicü[’']?l-vakt|fi[’']l-vakt|hasene|şerîfî|şerîfi|sağ|cedîd|esedî|riyâlî|riyâl|sîm|hâlis|sikke-i|zer-i|fındık|zincirli|mahbûb|tuğralı|İstanbul[îi]?|Mısır[îi]?|kebîr|tâm)\s+)*"
        r"(?:sikke-i\s+hasene\w*(?!\s+alt[ıu]n)|zer-i\s+mahbûb\w*(?!\s+(?:zincirli\s+)?alt[ıu]n)|akç\w*|akça\w*|gur[uû]ş\w*|kuruş\w*|pâre\w*|para(?:ya|yı|dan|nın|lık|dır)?\b|altın(?!c[ıi])\w*|altun(?!c)\w*|filori\w*|flori\w*|kîse\w*|kese\w*|sultânî\w*|riyâl\w*|esedî\w*)")
_W = "|".join(sorted([*NUM_MORPH, *DISTRIBUTIVE], key=len, reverse=True))
NUMBER = rf"(?:(?:{_W})(?:yüz|bin)?" + r"(?:[eiıuüşsrna]{0,4})?|buçuk|\d[\d.,]*)"
SUM = re.compile(rf"\b(?!alt[ıu]n(?:[ıiu]|lar\w*)?\b){NUMBER}(?:\s+(?:ve\s+|ker+e\s+(?=yüz\s+bin))?{NUMBER})*\s+{COIN}(?:(?<=[şŞ])\s+{NUMBER}(?:\s+{NUMBER})*\s+(?:pâre\w*|para\w*))?", re.I)
QUARTER = re.compile(r"(?:(?:(?<=[şŞ])|(?<=esedî)|(?<=riyâlî))\s+(?:(?:ve|ile)\s+)?|(?<=ş[ua])\s+(?:ve|ile)\s+)(bir|üç)\s+rub[‘’']?\w*(?:\s+(?:esedî\s+)?gur[uû]ş\w*)?", re.I)  # 'üç yüz on dört guruş ve bir rub‘' = 314.25
# 'yüz yirmi dokuz guruşa ve bir sülüs guruşa' = 129.33; not 'guruşdan bir sülüs', a third of the sum
THIRD = re.compile(r"(?:(?<=[şŞ])|(?<=ş[ua])|(?<=şla)|(?<=esedî))\s+(?:(?:ve|ile)\s+)?(bir)\s+s[üu]l[üu]s(?!\w*[âa]n)\w*\b(?:\s+(?:esedî\s+)?gur[uû]ş\w*)?(?!\s+(?:his|m[âa]l))", re.I)
FRACTION = re.compile(rf"\b(?:((?:{NUMBER}\s+)+?)(?:ve\s+)?)?(bir|üç)\s+rub[‘’']?\w*\s+{COIN}", re.I)  # 'üç rub‘ guruş', 'beş ve bir rub‘ guruş'
WHOLE = re.compile(rf"\b(?!alt[ıu]n(?:[ıiu]|lar\w*)?\b)({NUMBER}(?:\s+(?:ve\s+)?{NUMBER})*)\s+(?:{COIN}\s+)?tam[âa]m\w*\s+(?:ve\s+)?(bir|üç)\s+rub[‘’']?\w*\s+{COIN}", re.I)  # 'yedi tamâm ve üç rub‘ esedî guruş' = 7.75
# 'iki yüz Macar altını', 'on üç yaldız altını'
NAMED_GOLD = re.compile(rf"\b(?!alt[ıu]n(?:[ıiu]|lar\w*)?\b)({NUMBER}(?:\s+(?:ve\s+)?{NUMBER})*)\s+(?:(?:aded|kıt[‘’]?a)\s+)?(?:(?:Macar|yaldız|yaldızlı|fındık|Freng?[îi]|Frenk|Efrenc[îi]|Venedik|tuğralı|İstanbul[îi]?|Mısır[îi]?|cedîd|atîk|sikke|zincirli)\s+){{1,3}}alt[ıu]n(?!c)\w*", re.I)
# the coin is described before it is named: 'iki yüz kırk bin fıddî ve râyicü’l-vakt akçeyi', 'üç bin ceyyid akçe'
_QUALITY = (r"(?:\w+[üi][’'‘]l-\w+|ve[’'‘]l-[\w‘’]+|[âa]yn[îi]|esed[îi]|riy[âa]l[îi]?|şer[îi]f[îi]|çil|ve|aded|kıt[‘’]?a|fıddî|ceyyid|cedîd|atîk|nakid|râyic|sahîh|hâlis|tâmm?|kâmil|hurde|Osmânî)")
DESCRIBED = re.compile(rf"\b(?!alt[ıu]n(?:[ıiu]|lar\w*)?\b)({NUMBER}(?:\s+(?:ve\s+)?{NUMBER})*)\s+(?:{_QUALITY}\s+){{1,7}}"
                       r"(?P<coin>akç\w*|gur[uû]ş\w*|sikke-i\s+hasene\w*|para(?:ya|yı|dan|nın)?\b|alt[ıu]n(?!c)\w*)", re.I)
PARASI = re.compile(rf"\b({NUMBER}(?:\s+(?:ve\s+)?{NUMBER})*)\s+paras[ıi]\w*", re.I)  # 'otuz beş parasını bana edâ edip'
# number words written as one: 'yetmişbirbin akçeye', 'dört yüzyirmi guruşa', 'kırküçbuçuk kuruş'
_JOINED = r"(?:yirmi|otuz|k[ıi]rk|elli|altm[ıi]ş|yetmiş|seksen|doksan|yüz|bin|bir|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|buçuk)"
JOINED = re.compile(rf"\b({_JOINED}+(?:\s+{_JOINED}+)*)\s+(?:{_QUALITY}\s+)?(?P<coin>{COIN})", re.I)
TABLE = re.compile(r"\bmebla[ğg]\s*:?\s*(\d[\d.,]*)")  # price lists: '25 kıyye, fî 16 meblağ 400' (akçe, guruş or para: not said there)
IDIOM = re.compile(r"^bir\s+(?:akçe(?:\s+ve\s+bir\s+habbe)?|alt[ıu]n)$", re.I)  # 'bir altın sâ‘at' is a gold watch


# the formula under which a judge or scribe signs, or a text after the list: no witness
CLOSING = re.compile(r"\b(?:nemekah|nemakah|harrereh|hurrir|temm[eü]|sahha\b|sutira\b|zükira\b|mâ[- ](?:hüve|hurrire|vaka|fîhi)|hüccet|El-cev[âa]b|mebl[âa]ğ|tahrîr olunan)", re.I)


def witnesses(text: str) -> list[str]:
    """The names after 'Şuhûdü’l-hâl', in order."""
    m = None
    for m in WITNESSES.finditer(text):
        pass
    if not m:
        return []
    out, rest = [], re.sub(r"\s+ve\s+(?:gayr|s[âa]’?ir)\w*[^,;]*$", "", text[m.end():].strip(" .\n"))
    for name in re.split(r"\s*[,;]\s*|\s+ve\s+(?=[A-ZÇĞİÖŞÜÂÎ]|e[sşl]-)", rest):
        name = STOP.sub("", re.sub(r"\s+", " ", name)).strip(" .")
        if len(name) >= 90:  # titles of honour make long entries; what follows a full stop or a weekday is no longer the witness
            parts = [re.sub(r"\s+", " ", x).strip(" .") for x in re.split(r"(?<=\w\w\w)\.\s|(?<=\))\.\s|\s+Yevm\w*[-’'‘]|\s+Hâzihî\s|>>|\s*\[(?i:mühür)", no_struck(re.sub(r"<<[^<>]*>>", " ", name)).replace("|", " "))]
            name = next((x for x in parts[1:] if " b. " in x and not CLOSING.search(x)), parts[0]) if CLOSING.search(parts[0]) else parts[0]
            if " b. " not in name and CLOSING.search(name):
                continue
        if name and len(name) < 170:
            out.append(name)
    return out


def currency(text: str) -> str:
    found = [n for rx, n in CURRENCY_MAP if re.search(rx, text.lower())]
    if not found:
        return "other"
    return "kurus" if set(found[:2]) == {"kurus", "para"} else found[0]


def value(t: str) -> float | None:
    """The number that the words or digits of one sum give; None if they are not clear."""
    t = re.sub(r"\b(iki|üç|dört|beş|altı|yedi|sekiz|dokuz)(yüz|bin)", r"\1 \2", t, flags=re.I)  # 'beşyüz'
    t = re.sub(r"^(\w+\s+\w+\s+\w.*?)\s+(?:\[\w+\]\s+)?(?=\1\s)", "", t)  # words written twice at a page break: 'bin iki yüz yirmi [9] bin iki yüz yirmi sekiz'
    d = re.match(r"(\d{1,3}(?:\.\d{3})+|\d+),(\d{1,2})(?!\d)", t)
    if d:  # '172,5 guruş', '2.088,5 guruş'
        return float(f"{d[1].replace('.', '')}.{d[2]}")
    vals = turkish_word_amounts(t) or digits_in(t)
    if not vals:
        return None
    return float(max(vals))  # 'on buçuk' = 10 and 10.5


def sums(text: str) -> list[dict]:
    """Every sum of money in the running text, with the value its own words give. A sum whose words are not one clear
    number is left out here and stays for the model or a reader."""
    out = []
    body = no_struck(WITNESSES.split(text)[0])
    # 'yir[mi] dört guruş', 'on [-beş] bin akçe': words the editors supplied; the brackets are left out for reading, `at` leads back
    skipped = {i for m in re.finditer(r"\[(-?)[^\W\d][\w\s‘’]{0,18}\]", body) for i in (m.start(), m.end() - 1, *([m.end(1) - 1] * len(m[1])))}
    at = [i for i in range(len(body)) if i not in skipped] + [len(body)]
    flat = "".join(body[i] for i in at[:-1]).replace("ik iyüz", "iki yüz")  # a slip of rsm161, same length
    flat = re.sub(r"\bBeşe\b", "B_şe", flat)  # the title: 'Ali Beşe yüz guruş' is 100, not 500
    quarters = {"bir": 0.25, "üç": 0.75}
    for m in WHOLE.finditer(flat):
        whole = value(m[1])
        if whole is not None:
            a, b = at[m.start()], at[m.end() - 1] + 1
            out.append({"value": whole + quarters[m[2].lower()], "value_text": text[a:b], "start": a,
                        "currency_original": re.search(COIN, m[0], re.I).group(0), "currency_normalized": currency(m[0])})
    done = [(o["start"], o["start"] + len(o["value_text"])) for o in out]
    for m in SUM.finditer(flat):
        if any(a <= at[m.start()] < b for a, b in done):
            continue
        t, rub = m.group(0).strip(), QUARTER.match(flat, m.end()) or THIRD.match(flat, m.end())
        if IDIOM.match(t):
            continue
        if re.match(r"\s*\?\s*(?:gün|ay|sene|re’s|aded|kıt)", flat[m.end():]):
            continue  # 'elli beş esedî? gün': a doubtful reading, not money
        per = re.match(r"(?:bin[iı]|yüz[üu](?:n[üu])?)\s+(?=\S+\s)", t, re.I)  # 'beher bini dört guruş': 4 for each thousand
        skip = per.end() if per else 0
        t = t[skip:]
        two = re.match(r"(.+?gur[uû]ş)\s+(\S.*p[aâ]r\w*)$", t, re.I)  # 'altı guruş on para' = 6 + 10/40
        v = value(two[1]) if two else value(t)
        if two and v is not None:
            v += (value(two[2]) or 0) / 40
        if v is None:
            continue
        v = round(v + 1 / 3, 2) if rub and rub.re is THIRD else v + quarters[rub[1].lower()] if rub else v
        unit = re.search(COIN, t, re.I)
        a, b = at[m.start() + skip], at[(rub or m).end() - 1] + 1
        while a - 1 in skipped:  # the quotation keeps the brackets at its ends
            a -= 1
        while b in skipped:
            b += 1
        out.append({"value": float(v), "value_text": text[a:b].strip(), "currency_original": unit.group(0) if unit else None,
                    "currency_normalized": currency(t), "start": at[m.start()]})
    for m in FRACTION.finditer(flat):
        a, b = at[m.start()], at[m.end() - 1] + 1
        whole = value(m[1]) if m[1] else 0
        if whole is not None and not any(o["start"] < b and a < o["start"] + len(o["value_text"]) for o in out):
            out.append({"value": whole + quarters[m[2].lower()], "value_text": text[a:b], "start": a,
                        "currency_original": re.search(COIN, m[0], re.I).group(0), "currency_normalized": currency(m[0])})
    for m in TABLE.finditer(body):
        v = digits_in(m.group(1))
        if v and not any(o["start"] <= m.start(1) < o["start"] + len(o["value_text"]) for o in out):
            out.append({"value": max(v), "value_text": m.group(0), "currency_original": None, "currency_normalized": "none", "start": m.start()})
    out.sort(key=lambda o: o["start"])
    # after the others, so that the numbers given to the sums before this rule stay the same
    for m in [*NAMED_GOLD.finditer(flat), *PARASI.finditer(flat), *DESCRIBED.finditer(flat), *JOINED.finditer(flat)]:
        a, b, v = at[m.start()], at[m.end() - 1] + 1, value(" ".join(re.findall(_JOINED, m[1], re.I)) if m.re is JOINED else m[1])
        if m.re is JOINED and len(re.findall(_JOINED, m[1], re.I)) == len(m[1].split()):
            continue  # no joined word: the rule for all sums has seen it
        if v is not None and not any(o["start"] < b and a < o["start"] + len(o["value_text"]) for o in out):
            coin = m.groupdict().get("coin") or re.search(r"(?:alt[ıu]n|para)\w*$", m[0], re.I).group(0)
            out.append({"value": float(v), "value_text": text[a:b], "currency_original": coin,
                        "currency_normalized": "gold_coin" if re.match("alt[ıu]n", coin, re.I) else "para" if coin.lower().startswith("para") else currency(coin), "start": a})
    return out


# --------------------------------------------------------------------------- names of persons
_CAP = r"(?:[ae][lşnrstzd]{1,2}-)?[A-ZÇĞİÖŞÜÂÎÛĪŪĀ‘][\w‘]*[a-zçğıöşüâîûāīū]"  # the ending after ’ is left off
_TITLE = r"(?:Ağa|Efendi|Çelebi|Beşe|Bey|Paşa|Usta|H[âa]tun|Hanım|Molla|Hâfız|Derviş|Reis|Çavuş|Kadın|Halîfe|Kalfa|Bölükbaşı|Odabaşı|Kethudâ|Kethüdâ|Bostancı|Şeyh|Dede|Baba)"
_FRONT = r"(?:Molla|Hâfız|Derviş|Şeyh|Hacı|Seyyid|el-H[âa]c|es-Seyyid)"  # titles that stand before the name
_LINK = r"(?:b\.|bt\.|v\.|bin|bint|ibn|veled-i)"
_GAP = r"(?:\(\s*…?\s*\)|\[\s*…?\s*\])"
LINKED = re.compile(rf"(?<![\w’‘-])(?:{_CAP}\s+){{1,4}}(?:{_LINK}\s+(?:{_CAP}|{_GAP})(?:\s+{_CAP})*\s*)+")
TITLED = re.compile(rf"(?<![\w’‘-])(?:{_CAP}\s+){{0,3}}{_CAP}\s+{_TITLE}\b(?:\s+{_TITLE}\b)?")
HONOURED = re.compile(rf"(?<![\w’‘-])(?:es-Seyyid|el-H[âa]c|eş-Şeyh|Seyyid|Hacı|Molla|Derviş|Hâfız|Usta)\s+{_CAP}(?:\s+{_CAP})*")
CALLED = re.compile(rf"(?<![\w’‘-])((?:{_CAP}\s+){{0,2}}{_CAP})(?:[’'][a-zçğıöşü]+)?\s+(?:nâm|nâmân)\s+(?:kimesne|zimmî|hat[ûu]n|yahûdî|nasrân|zimmiye|mer’e|mu‘tak|câriye|acem|erm|müslim)")
NOT_PERSON = re.compile(r"(?:[A-ZÇĞİÖŞÜ][\w‘]+\s+)?(?i:mah[âa]lle|kary|kaz[âa]|c[âa]mi|vakf|mescid|\bhan[ıi]?\b|sûk|çarşı|kapı|iskele|medrese|hamam|bâğçe|bahçe|sokak|kal‘a)")
# a word that begins the next phrase, or a town: not part of the name before it
AFTER_NAME = re.compile(r"\s+(?:Bâb\b|Müslimîn|Dükkân|Cem‘an|Oda\b|Asl\b|Huzûr|Bundan|Ma‘rûz|Meclis|Mahmiye|Mahrûse|Medîne|Mahkeme|Arzuh[âa]l|Âsitâne|İstanbul|İslambol|Erzurum|Galata|Eyüb|Üsküdar)\b.*$"
                        r"|\s+(?:Pazar|Pazartesi|Salı|Çarşamba|Perşembe|Cuma|Cumartesi)$")


@cache
def given_names() -> frozenset[str]:
    lines = (Path(__file__).resolve().parents[2] / "data" / "given_names.txt").read_text(encoding="utf-8").splitlines()
    return frozenset(x for x in lines if x and x[0] != "#")


MONTH_BEFORE = re.compile(r"(?:\d|\bmin|gurre\w*|selh\w*|evâ\w+|m[âa]h-ı|şehr-?i|hil[âa]l-i|f[îi]|senesi)(?:[-’\s]\w{0,2})?[\s-]*$", re.I)
MONTH_AFTER = re.compile(r"\]?\s+(?:sene|günü|ay[ıi]|gurre|selh|evâ[îi]l|evâs[ıi]t|evâh[ıi]r)|’(?:[ıi]n|dan|a\s+(?:kadar|dek|değin))|\]")  # 'Ramazan’ında', 'Kasım’dan on gün sonra'
BARE = re.compile(r"(?<![\w’‘-])[A-ZÇĞİÖŞÜÂÎÛ][\w‘]{2,}(?![\w‘]|-)")


def names(text: str) -> list[str]:
    """Persons named in the running text, in order: 'X b. Y', a name with a title, 'X nâm kimesne', or a single word that is a
    common given name in the released registers. Other single names (they cannot be told from places) are left to the model."""
    src = no_struck(WITNESSES.split(text)[0])  # 'Bedros v. [161] Bogos' is one name
    hits, places = [], []
    for rx in (LINKED, TITLED, HONOURED, CALLED):
        for m in rx.finditer(src):
            g = 1 if rx is CALLED else 0
            a, b = m.span(g)
            if any(a < d and c < b for c, d, _ in hits):
                continue
            if rx is not LINKED and NOT_PERSON.match(src[b:b + 22].lstrip("’'aeıinuüsy ")):
                places.append((a, b))  # 'Mehmed Ağa mahallesi', 'Kasım Paşa Câmii'
                continue
            if rx is TITLED and re.search(rf"\b{_FRONT}$", src[a:b]):  # 'Berber Molla' goes on: 'Berber Molla Ahmed'
                more = re.match(rf"\s+({_CAP})(?![\w‘-])", src[b:])
                b += more.end() if more and more[1] in given_names() else 0
            hits.append((a, b, AFTER_NAME.sub("", src[a:b].strip())))
    for m in re.finditer(rf"(?<![\w’‘-])({_CAP})\s+({_CAP})(?![\w‘-])", src):  # an epithet or a trade before the name: 'Uzun Mehmed', 'Balcı Musa'
        a, b = m.span()
        more = re.match(rf"\s+({_CAP})(?![\w‘-])", src[b:])  # 'Yorgancı Mehmed Said'
        if more and more[1] in given_names():
            b += more.end()
        if (m[2] in given_names() and not re.search(r"[.:;]\s*$|^$", src[:a]) and not re.fullmatch(_LINK + "|" + _TITLE, m[1])
                and not any(a < d and c < b for c, d in [*places, *((c, d) for c, d, _ in hits)])
                and not NOT_PERSON.match(src[b:b + 22].lstrip("’'aeıinuüsy "))):
            hits.append((a, b, src[a:b]))
    words = {w for _, _, n in hits for w in re.split(r"[\s-]+", n)}
    for m in BARE.finditer(src):  # 'mezbûr Mehmed' after 'Mehmed b. Ali' is the same man: not listed again
        a, b, w = m.start(), m.end(), m.group(0)
        if (w in given_names() and w not in words and not any(a < d and c < b for c, d in [*places, *((c, d) for c, d, _ in hits)])
                and not NOT_PERSON.match(src[b:b + 22].lstrip("’'aeıinuüsy "))
                and not (w in ("Receb", "Ramazan", "Kasım") and (MONTH_BEFORE.search(src[max(0, a - 22):a]) or MONTH_AFTER.match(src[b:])))):
            hits.append((a, b, w))
            words.add(w)
    # 'diğer Mehmed' is a second man of that name: marked when the name alone would not tell the two apart
    for m in re.finditer(rf"\bdiğer\s+({_CAP})(?![\w‘-])", src):
        if m[1] in given_names() and not any(x < m.end() and m.start(1) < y for x, y, _ in hits):
            hits.append((m.start(1), m.end(), m[1]))
    hits.sort()
    hits = [(x, y, "diğer " + n if re.search(r"\bdiğer\s+$", src[max(0, x - 7):x]) and any(o == n for u, _, o in hits if u != x) else n)
            for x, y, n in hits]
    found = list(dict.fromkeys(re.sub(r"\s+", " ", n) for _, _, n in sorted(hits)))
    # 'Hüseyin Usta' beside 'Hüseyin Usta b. Mehmed' is the short form of the same name
    found = [n for n in found if not re.fullmatch(r"(?:Müslim\w*|Bismill\w*(?: Efendi)?|Nasrâniye|Ensârî|Yasemin|Penbe)", n) and not re.search(r"C[âa]mi|Vakf|Mescid|Medrese|Mahalle|Zâviye|Han[ıi]\b|Kapısı", n)]
    return [n for n in found if not any(re.match(re.escape(n) + rf"\s+{_LINK}\s", o) for o in found)]


AGENT = re.compile(r"(?:taraf[ıi]ndan|taraflar[ıi]ndan)(?:(?!taraf).){0,90}?\bvek[îi]l(?:i|-i\s\S+)?\s+(?:olduğu|olan|olup)", re.S)
PROVEN = re.compile(r"\bs[âa]bit(?:\s+(?:olan|olup))?\s+")
FACING = re.compile(r"\s+(?:mahzar[ıi]nda|muv[âa]cehesinde|mahzarlar[ıi]nda|muv[âa]cehelerinde)\b")
SPEAKS = re.compile(r"\b(?:ikr[âa]r|takr[îi]r|da[‘’']?v[âa]|bast-ı)\b")


def speakers(text: str) -> str:
    """Who speaks in a deed, for whom and before whom, by the fixed formulas; '' when they are not there or not clear.
    People are given by their numbers in names()."""
    src, listed = no_struck(WITNESSES.split(text)[0]), names(text)
    at = sorted((m.start(), m.end(), i) for i, n in enumerate(listed) for m in re.finditer(re.escape(n), src))
    before = lambda pos, far: next((i for a, b, i in reversed(at) if b <= pos and pos - b <= far), None)  # noqa: E731
    after = lambda pos, far: next((i for a, b, i in at if a >= pos and a - pos <= far), None)  # noqa: E731
    out, speaker, m = [], None, AGENT.search(src)
    if m:
        principal, end = before(m.start(), 25), m.end()
        p = PROVEN.search(src, end, end + 260)
        speaker = after(p.end(), 60) if p else after(end, 40)
        if principal is None or speaker is None or principal == speaker:
            return ""
        out.append(f"{speaker} speaks as agent of {principal}")
        seen = [i for a, b, i in at if p and end <= a < p.start() and i not in (principal, speaker)]
        if seen and re.search(r"[şs]eh[âa]det", src[end:p.start()]):
            out.append(" and ".join(map(str, dict.fromkeys(seen))) + " only testified that the agency is valid")
    f = FACING.search(src)
    if f and SPEAKS.search(src[f.end():f.end() + 300]):
        other = before(f.start(), 12)
        if speaker is None:
            c = src.rfind("meclis-i şer", 0, f.start())
            speaker = before(c, 60) if c > 0 else None
            if speaker is not None and other is not None and speaker != other:
                out.append(f"{speaker} speaks (alone or with those named just before)")
        if out and other is not None and other != speaker:
            out.append(f"in the presence of {other}")
    return "; ".join(out)
