"""Deterministic parsing and conversion of Ottoman Hijri date expressions.

Conversion methodology
----------------------
* Hijri -> Julian Day uses the arithmetic (tabular) Islamic calendar with the
  civil epoch (1 Muharram 1 AH = 16 July 622 Julian) and the 30-year cycle with
  leap years 2, 5, 7, 10, 13, 16, 18, 21, 24, 26, 29. This is the scheme behind
  the standard Turkish conversion tables (F. R. Unat, *Hicrî Tarihleri Milâdî
  Tarihe Çevirme Kılavuzu*, TTK) that the editors of the series use.
* Real Ottoman month starts depended on sighting of the new moon, so a
  converted day can differ from the true day by up to two days. Every
  day-precise conversion therefore carries an uncertainty of +/-2 days, and
  month / decade / year precisions are expressed as ranges.
* Both calendars are emitted: proleptic Gregorian (ISO, machine-friendly) and
  Julian. `western_civil` follows historians' convention: Julian before
  1582-10-15, Gregorian from then on.

Nothing here guesses: expressions that cannot be resolved are returned with
precision "unresolved" and the reason.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date

UNCERTAINTY_DAYS_TABULAR = 2
GREGORIAN_REFORM_JDN = 2299161  # 1582-10-15 Gregorian

MONTH_NAMES_TR = [
    "Muharrem", "Safer", "Rebiülevvel", "Rebiülahir", "Cemaziyelevvel", "Cemaziyelahir",
    "Receb", "Şaban", "Ramazan", "Şevval", "Zilkade", "Zilhicce",
]


# ---------------------------------------------------------------- calendar math
def islamic_leap(year: int) -> bool:
    return (14 + 11 * year) % 30 < 11


def islamic_month_length(year: int, month: int) -> int:
    if month == 12:
        return 30 if islamic_leap(year) else 29
    return 30 if month % 2 == 1 else 29


def hijri_to_jdn(year: int, month: int, day: int) -> int:
    """Julian Day Number (integer, noon-based) of a tabular Hijri date."""
    if not (1 <= month <= 12 and 1 <= day <= 30):
        raise ValueError(f"invalid Hijri date {year}-{month}-{day}")
    return day + math.ceil(29.5 * (month - 1)) + (year - 1) * 354 + (3 + 11 * year) // 30 + 1948439


def jdn_to_gregorian(jdn: int) -> tuple[int, int, int]:
    a = jdn + 32044
    b = (4 * a + 3) // 146097
    c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461
    e = c - 1461 * d // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = 100 * b + d - 4800 + m // 10
    return year, month, day


def jdn_to_julian(jdn: int) -> tuple[int, int, int]:
    c = jdn + 32082
    d = (4 * c + 3) // 1461
    e = c - 1461 * d // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = d - 4800 + m // 10
    return year, month, day


def gregorian_to_jdn(y: int, m: int, d: int) -> int:
    a = (14 - m) // 12
    y2 = y + 4800 - a
    m2 = m + 12 * a - 3
    return d + (153 * m2 + 2) // 5 + 365 * y2 + y2 // 4 - y2 // 100 + y2 // 400 - 32045


def julian_to_jdn(y: int, m: int, d: int) -> int:
    a = (14 - m) // 12
    y2 = y + 4800 - a
    m2 = m + 12 * a - 3
    return d + (153 * m2 + 2) // 5 + 365 * y2 + y2 // 4 - 32083


def iso(ymd: tuple[int, int, int]) -> str:
    y, m, d = ymd
    return f"{y:04d}-{m:02d}-{d:02d}"


def western_civil(jdn: int) -> str:
    return iso(jdn_to_julian(jdn)) if jdn < GREGORIAN_REFORM_JDN else iso(jdn_to_gregorian(jdn))


# ---------------------------------------------------------------- normalisation
def fold(s: str) -> str:
    """Lowercase, strip diacritics/ayn/hemze marks, unify ı/i, collapse hyphens to spaces."""
    s = s.replace("İ", "i").replace("I", "ı").lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("ı", "i")
    s = re.sub(r"(?<!\w)›(?=[a-z])", "h", s)  # usk001 prints ḫ as '›' ('›amse' = hamse); elsewhere '›' is an apostrophe
    s = re.sub(r"[‘’'`ʿʾʻʼˈ´›]", "", s)
    s = s.replace("[", "").replace("]", "")
    s = re.sub(r"[-–‑‐]", " ", s)
    return re.sub(r"\s+", " ", s)


# Month patterns on the folded text (spaces allowed between parts).
MONTH_PATTERNS: list[tuple[int, str]] = [
    (5, r"evvel\w*\s*(?:i\s*)?l?\s*cumadeyn"),
    (6, r"ahir\w*\s*(?:i\s*)?l?\s*cumadeyn"),
    (1, r"muharrem\w*"),
    (2, r"safer\w*"),
    (3, r"rebi\w{0,3}\s*(?:i|u|ü)?\s*l?\s*evvel\w*"),
    (4, r"rebi\w{0,3}\s*(?:i|u|ü)?\s*[ls]?\s*(?:ahir|ahar|sani)\w*"),
    (5, r"(?:cuma|cema)\w{0,5}\s*(?:i|u|e)?\s*l?\s*(?:ula|evvel)\w*"),
    (6, r"(?:cuma|cema)\w{0,5}\s*(?:i|u|e)?\s*l?\s*(?:ahir|uhra|sani)\w*"),
    (7, r"receb\w*|recep\w*"),
    (8, r"saban\w*|şaban\w*"),
    (9, r"ramazan\w*|ramadan\w*"),
    (10, r"sevval\w*|şevval\w*"),
    (11, r"zi\s*l?\s*ka\s*de\w*|zilkade\w*|zilkaade\w*"),
    (12, r"zi\s*l?\s*hicce\w*|zilhicce\w*"),
]
MONTH_RE = re.compile("|".join(f"(?P<m{i}_{n}>\\b(?:{p}))" for i, (n, p) in enumerate(MONTH_PATTERNS)))

ABBR_MONTHS = {"m": 1, "s": 2, "ra": 3, "r": 4, "ca": 5, "c": 6, "b": 7, "ş": 8, "n": 9, "l": 10, "za": 11, "z": 12}

UNITS = {
    "vahid": 1, "ahad": 1, "ihda": 1, "ihdi": 1, "isneyn": 2, "isna": 2, "isneteyn": 2, "isnetey": 2, "isnetayn": 2, "isnetan": 2, "isnteyn": 2, "isney": 2, "iseneteyn": 2,
    "selas": 3, "selase": 3, "selese": 3, "erba": 4, "erbaa": 4, "hams": 5, "hamse": 5, "sitt": 6, "sitte": 6,
    "seb": 7, "seba": 7, "seman": 8, "semani": 8, "semaniye": 8, "semane": 8, "semaniyye": 8, "tis": 9, "tisa": 9, "tisi": 9,
}
TEENS_TEN = {"aser": 10, "asere": 10, "aserate": 10, "asr": 10, "asar": 10, "aşer": 10, "aşere": 10, "aşr": 10}
TENS = {
    "isrin": 20, "işrin": 20, "isrine": 20, "sittun": 60, "selasin": 30, "erbain": 40, "hamsin": 50, "sittin": 60, "sebin": 70,
    "semanin": 80, "tisin": 90,
    "sitti": 60, "semamin": 80,  # edition typos 'sittî', 'semâmîn' (ahi001, bab011)
    # accusative/genitive '-e' forms: 'sene selâsîne ve tis‘a mi’e' (usk005), 'seb‘îne' (usk026)
    "selasine": 30, "erbaine": 40, "hamsine": 50, "sittine": 60, "sebine": 70, "semanine": 80, "tisine": 90,
}
HUNDREDS = {"mie": 100, "miete": 100, "mia": 100, "miet": 100, "mieteyn": 200, "mietey": 200, "mieteyni": 200}
THOUSAND = {"elf": 1000, "elfeyn": 2000}
# Turkish number words (used in some Turkish-language records and Rumi dates)
TR_NUM = {
    "bir": 1, "iki": 2, "uc": 3, "üç": 3, "dort": 4, "dört": 4, "bes": 5, "beş": 5, "alti": 6, "altı": 6, "yedi": 7,
    "sekiz": 8, "dokuz": 9, "on": 10, "yirmi": 20, "otuz": 30, "otaz": 30, "kirk": 40, "kırk": 40, "elli": 50, "altmis": 60,
    "altmış": 60, "yetmis": 70, "yetmiş": 70, "seksen": 80, "doksan": 90, "yuz": 100, "yüz": 100, "bin": 1000,
}
ORDINAL_DAYS = {
    "evvel": 1, "hadi": 1, "sani": 2, "salis": 3, "rabi": 4, "hamis": 5, "sadis": 6, "sabi": 7, "samin": 8,
    "tasi": 9, "asir": 10, "aşir": 10,
}
CONNECTORS = {"ve", "vel", "v", "min", "li", "le", "mine", "fi", "fil", "sene", "senete", "seneti", "senesi", "i", "l", "el", "ul"}


_AR_WORDS = {**UNITS, **TENS, **HUNDREDS, **THOUSAND, **TEENS_TEN}
_CASE_ENDINGS = ("nin", "nun", "nden", "ndan", "nde", "nda", "den", "dan", "de", "da", "ye", "ya")


def _clean_num_token(tok: str, words: dict) -> str:
    """'mie.' -> 'mie', 'miede' -> 'mie' (punctuation and Turkish case endings after a number word)."""
    tok = re.sub(r"[^0-9a-zçğöşü]", "", tok)
    if tok in words:
        return tok
    for end in _CASE_ENDINGS:
        if tok.endswith(end) and tok[: -len(end)] in words:
            return tok[: -len(end)]
    return tok


def _strip_article(tok: str) -> str:
    tok = _clean_num_token(tok, _AR_WORDS)
    for pre in ("ve", "l", "el"):
        if tok.startswith(pre) and tok[len(pre):] in _AR_WORDS:
            return tok[len(pre):]
    return tok


def arabic_number(tokens: list[str]) -> tuple[int | None, int]:
    """Parse a cardinal number written in Arabic words (as transcribed).

    Returns (value, tokens_consumed). Handles forms such as
    'seb'a ve semanin ve mi'ete ve elf' (1087) or 'sitte aşere ve elf' (1016)."""
    total, consumed, pending_unit, any_num = 0, 0, 0, False
    ve_since_unit = False
    last_tens = 0  # a tens word directly before another tens word is a misspelt unit
    i = 0
    while i < len(tokens):
        raw = tokens[i]
        if re.fullmatch(r"\d{1,3}[ab]", raw):  # folio marker inside the year: 'ihdâ [40b] ve semânîn'
            i += 1
            continue
        t = _strip_article(raw)
        if t in ("ve", "vel"):
            ve_since_unit = True
            i += 1
            continue
        if raw != t and raw.startswith("ve"):
            ve_since_unit = True  # "vel-elf"
        if t in UNITS:
            if pending_unit and raw.startswith("["):  # editor's correction: 'selâse [erba‘a]' = erba‘a
                pending_unit = 0
            if pending_unit:
                total += pending_unit
            pending_unit = UNITS[t]
            ve_since_unit = False
            last_tens = 0
        elif t in TEENS_TEN:
            total += (pending_unit or 0) + 10
            pending_unit = 0
            last_tens = 0
        elif t in TENS:
            if last_tens and not pending_unit:  # 'seb‘în ve semânîn' for 'seb‘a ve semânîn' (87)
                total += last_tens // 10 - last_tens
            total += TENS[t] + pending_unit
            pending_unit = 0
            last_tens = TENS[t]
            i += 1
            consumed = i
            any_num = True
            continue
        elif t in HUNDREDS:
            last_tens = 0
            if pending_unit and not ve_since_unit:  # "selâse mi'e" = 300 (multiplicative)
                total += pending_unit * HUNDREDS[t]
            else:  # "hamse ve mi'ete" = 105 (additive)
                total += pending_unit + HUNDREDS[t]
            pending_unit = 0
        elif t in THOUSAND:
            last_tens = 0
            # In Hijri years of this corpus 'elf' is always the thousands place: "hamse ve elf" = 1005.
            total += pending_unit + THOUSAND[t]
            pending_unit = 0
        else:
            break
        any_num = True
        i += 1
        consumed = i
    total += pending_unit
    return (total if any_num else None), consumed


def turkish_number(tokens: list[str]) -> tuple[int | None, int]:
    total, cur, consumed, any_num = 0, 0, 0, False
    for i, t in enumerate(tokens):
        t = _clean_num_token(t, TR_NUM)
        if t not in TR_NUM:
            break
        v = TR_NUM[t]
        any_num = True
        if v == 1000:
            total += (cur or 1) * 1000
            cur = 0
        elif v == 100:
            cur = (cur or 1) * 100
        else:
            cur += v
        consumed = i + 1
    return ((total + cur) if any_num else None), consumed


# ---------------------------------------------------------------- data model
@dataclass
class HijriDate:
    expression: str  # verbatim source passage
    span: tuple[int, int] | None
    year: int | None = None
    month: int | None = None
    day: int | None = None
    day_range: tuple[int, int] | None = None  # for evâil / evâsıt / evâhir
    precision: str = "unresolved"  # day | decade | month | year | unresolved
    qualifier: str | None = None  # gurre, selh, evail, evasit, evahir, nisf
    year_inferred_from_volume: bool = False
    gregorian_start: str | None = None
    gregorian_end: str | None = None
    julian_start: str | None = None
    julian_end: str | None = None
    western_civil_start: str | None = None
    western_civil_end: str | None = None
    uncertainty_days: int | None = None
    method: str = "tabular-islamic-civil-epoch; Unat-equivalent; +/-2 days for lunar sighting"
    notes: list[str] = field(default_factory=list)
    calendar: str = "hijri"  # hijri | rumi | gregorian

    def to_dict(self) -> dict:
        d = asdict(self)
        d["span"] = list(self.span) if self.span else None
        d["day_range"] = list(self.day_range) if self.day_range else None
        d["month_name"] = MONTH_NAMES_TR[self.month - 1] if self.month else None
        return d


def resolve(hd: HijriDate) -> HijriDate:
    """Fill the converted ranges from year/month/day components."""
    if hd.year is None or not (1 <= hd.year <= 1500):
        hd.precision = "unresolved"
        if hd.year is not None:
            hd.notes.append("year out of range")
        return hd
    y = hd.year
    if hd.month is None:
        start = hijri_to_jdn(y, 1, 1)
        end = hijri_to_jdn(y + 1, 1, 1) - 1
        hd.precision = "year"
    else:
        mlen = islamic_month_length(y, hd.month)
        if hd.day is not None:
            if hd.day > 30 or hd.day < 1:
                hd.notes.append("day > 30" if hd.day > 30 else "day < 1")
                hd.precision = "month"
                start, end = hijri_to_jdn(y, hd.month, 1), hijri_to_jdn(y, hd.month, mlen)
            else:
                start = end = hijri_to_jdn(y, hd.month, min(hd.day, 30))
                hd.precision = "day"
        elif hd.day_range is not None:
            a, b = hd.day_range
            b = min(b, mlen) if b < 29 else mlen if b >= 29 else b
            start, end = hijri_to_jdn(y, hd.month, a), hijri_to_jdn(y, hd.month, b)
            hd.precision = "decade"
        else:
            start, end = hijri_to_jdn(y, hd.month, 1), hijri_to_jdn(y, hd.month, mlen)
            hd.precision = "month"
    hd.gregorian_start, hd.gregorian_end = iso(jdn_to_gregorian(start)), iso(jdn_to_gregorian(end))
    hd.julian_start, hd.julian_end = iso(jdn_to_julian(start)), iso(jdn_to_julian(end))
    hd.western_civil_start, hd.western_civil_end = western_civil(start), western_civil(end)
    hd.uncertainty_days = UNCERTAINTY_DAYS_TABULAR
    return hd


# ---------------------------------------------------------------- expression parsing
YEAR_DIGITS_RE = re.compile(r"\bsene(?:t[ie])?\s+(\d{1,4})\b|\b(\d{3,4})\s+senesi\w*")
SENE_RE = re.compile(r"\bsene(?:t[ie]|si)?\b")
QUAL_PATTERNS = [
    ("gurre", re.compile(r"\bgurre\w*")),
    ("selh", re.compile(r"\b(?:selh|salh)(?:i\w{0,4})?\b|\byevm\w*\s+(?:l\s+)?ahir\s+min\b")),
    ("evail", re.compile(r"\bevail\w*")),
    ("evasit", re.compile(r"\bevasit\w*")),
    ("evahir", re.compile(r"\bevahir\w*")),
    ("nisf", re.compile(r"\b(?:nisf|muntasif)\w*")),
]
DAY_DIGIT_RE = re.compile(r"(?:^|\b)(?:fi|fi'l|fil|tahriren fi|hurrire fi)?\s*(\d{1,2})\s*$")


# what may stand between the day and the month: 'Fî 16 min-şehri Ramazan', 'fî 7 el-Muharrem', '14 M [Muharrem]', 'fî 12 yevmü’l-ahad Rebî‘ilevvel'
DAY_BEFORE_MONTH_RE = re.compile(
    r"(?<![\d,.])([1-9]|0[1-9]|[12]\d|30)(?:\s+(?:ra|ca|za|[msrcbnlz]))?(?:\s+yevm\w*\s+(?:l\s*)?(?:ahad|ehad|isneyn|sulasa|erbaa?|hamis|cuma|sebt)\w*)?"
    r"(?:\s*min\w*)?(?:\s+(?:sehr|mah)(?:\s?[iu])?(?:\s?l)?)?(?:\s+[eu]l)?\s*$")


def _month_in(folded: str):
    m = MONTH_RE.search(folded)
    if not m:
        return None, None
    for k, v in m.groupdict().items():
        if v:
            return int(k.split("_")[1]), m
    return None, None


RELATIVE_RE = re.compile(r"\b(?:tarih\w*|kitabdan|ilamdan)\b(?:\s+\S+){0,5}?\s+sene\w*\b.*\b(?:mukaddem\w*|evvel|sonra\w*|tamamina|zarfinda|muddet\w*)")
SOLAR_MONTHS = [(1, r"kanun\s*i?\s*sani"), (12, r"kanun\s*i?\s*evvel"), (10, r"tesrin\s*i?\s*evvel"),
                (11, r"tesrin\s*i?\s*sani"), (2, r"subat"), (3, r"mart"), (4, r"nisan"), (5, r"mayis"),
                (6, r"haziran"), (7, r"temmuz"), (8, r"agustos"), (9, r"eylul")]
SOLAR_RE = re.compile(r"\b(\d{1,2})\s+(" + "|".join(f"(?P<s{m}>{p})" for m, p in SOLAR_MONTHS)
                      + r")\w*\s+(?:sene\s+)?(\d{3,4})\b")


def _infer_elided(hd: "HijriDate", year: int, words: list[str], vy: tuple[int, int] | None) -> int:
    """Years written in words often leave out the thousand ('iki yüz otuz beş senesi' = 1235) or the
    thousand and the century ('otuz yedi senesi'). Earlier deeds quoted in a register fall outside its
    own years, so the century is the latest one that does not pass the volume's end."""
    if vy is None:
        return year
    if any(w in ("bin", "elf", "elfeyn") for w in words):
        return year
    has_hundreds = any(w in ("yuz", "yüz") or w in HUNDREDS for w in words)
    # Turkish 'yüz elli' (no multiplier) is literally 150: only the thousand is left out
    plain_yuz = 100 <= year < 200 and any(w in ("yuz", "yüz") for w in words)
    if year < 1000 and not plain_yuz:
        # a reading inside the volume's own years wins (also rescues slips such as 'mi'ete' for 'mi'eteyn')
        for base in (900, 1000, 1100, 1200, 1300):
            if vy[0] - 2 <= base + year <= vy[1] + 2 and (year < 300 or vy[0] >= 1000):
                hd.year_inferred_from_volume = True
                hd.notes.append("century of abbreviated year inferred from volume date range")
                return base + year
    has_tens = any(w in TENS or w in TEENS_TEN or w in ("on", "yirmi", "otuz", "kirk", "kırk", "elli", "altmis",
                   "altmış", "yetmis", "yetmiş", "seksen", "doksan") for w in words)
    if year < 10 and not has_hundreds and not has_tens:
        y = (vy[1] + 2 - year) // 10 * 10 + year  # only the last digit written: 'sene erba‘' = 964
        if y >= vy[0] - 10:
            hd.year_inferred_from_volume = True
            hd.notes.append("only the last digit of the year written; decade taken from the volume")
            return y
    if year < 100 and not has_hundreds:
        cands = [base + year for base in (900, 1000, 1100, 1200, 1300) if base + year <= vy[1] + 2]
        if cands:
            hd.year_inferred_from_volume = True
            hd.notes.append("thousand and century left out in the text; latest century before the volume taken")
            return max(cands)
    elif has_hundreds and year < 1000 and vy[0] >= 1000 and year + 1000 <= vy[1] + 50:
        hd.year_inferred_from_volume = True
        hd.notes.append("thousand left out in the text ('iki yüz ...' = 1200 ...)")
        return year + 1000
    return year


def _parse_solar(hd: "HijriDate", f: str) -> bool:
    """Solar-month dates ('22 Temmuz sene [1]340', '14 Kânûn-ı sânî [1]929'): Rumi (fiscal) years below
    1900, Gregorian years from 1900. Rumi: +584 years (+585 in Jan-Feb) on the Julian calendar until
    the 1917 reform, then Gregorian months with year + 584."""
    m = SOLAR_RE.search(f)
    if not m:
        return False
    day, year = int(m.group(1)), int(m.group(len(SOLAR_MONTHS) + 3))
    month = next(int(k[1:]) for k, v in m.groupdict().items() if v)
    if year >= 1900:
        jdn, hd.calendar, hd.method = gregorian_to_jdn(year, month, day), "gregorian", "gregorian year with Ottoman month name"
    elif year >= 1333:
        jdn, hd.calendar, hd.method = gregorian_to_jdn(year + 584, month, day), "rumi", "rumi after the 1917 reform: year + 584"
    elif year >= 1200:
        gy = year + 584 if month >= 3 else year + 585
        jdn, hd.calendar, hd.method = julian_to_jdn(gy, month, day), "rumi", "rumi before 1917: Julian calendar, year + 584 (+585 Jan-Feb)"
    else:
        return False
    hd.precision = "day"
    hd.gregorian_start = hd.gregorian_end = iso(jdn_to_gregorian(jdn))
    hd.julian_start = hd.julian_end = iso(jdn_to_julian(jdn))
    hd.western_civil_start = hd.western_civil_end = western_civil(jdn)
    hd.uncertainty_days = 0
    hd.notes.append(f"{hd.calendar} date ({day}.{month}.{year} as written)")
    return True


def _parse_christian_era(hd: "HijriDate", f: str) -> bool:
    """'mîlâd-ı İseviyye'nin bin sekiz yüz otuz beş senesi Martı'nın yedinci günü': a year of the Christian era
    (in records about European merchants and consuls), taken as Gregorian. Not a Hijri year."""
    # 'bin sekiz yüz seksen sekiz senesi Kânûn-ı sânîsinin yirminci günü': no Hijri year is that high
    high = re.search(r"\bbin (?:yedi|sekiz|dokuz) yuz\b.*\bsenesi", f) and any(re.search(r"\b" + pat, f) for _, pat in SOLAR_MONTHS)
    if not high and not re.search(r"\bmilad|iseviyye|\bisevi\b", f):
        return False
    toks = f.split()
    year = None
    m = re.search(r"\b(1[5-9]\d\d)\b", f)
    if m:
        year = int(m.group(1))
    else:
        for i, t in enumerate(toks):
            if t.startswith("sene") and i:
                j = i
                while j > 0 and _clean_num_token(toks[j - 1], TR_NUM) in TR_NUM:
                    j -= 1
                v, _ = turkish_number(toks[j:i])
                if v and 500 <= v < 950:  # 'târîh-i İseviyye’nin sekiz yüz otuz yedi senesi': the thousand left out
                    v += 1000
                if v and 1400 <= v <= 1950:
                    year = v
                    break
    if year is None:
        return False
    month = next((mo for mo, pat in SOLAR_MONTHS if re.search(r"\b" + pat, f)), None)
    day = None
    ords = {"birinci": 1, "ikinci": 2, "ucuncu": 3, "dorduncu": 4, "besinci": 5, "altinci": 6, "yedinci": 7,
            "sekizinci": 8, "dokuzuncu": 9, "onuncu": 10, "yirminci": 20, "otuzuncu": 30}
    dm = re.search(r"(?:\b(on|yirmi|otuz) )?(\w+)\s+gun", f)
    if dm and dm.group(2) in ords:
        day = ords[dm.group(2)] + {"on": 10, "yirmi": 20, "otuz": 30}.get(dm.group(1) or "", 0)
        day = day if 1 <= day <= 31 else None
    if month and day:
        a = b = gregorian_to_jdn(year, month, day)
        hd.precision = "day"
    elif month:
        a = gregorian_to_jdn(year, month, 1)
        b = gregorian_to_jdn(year + (month == 12), month % 12 + 1, 1) - 1
        hd.precision = "month"
    else:
        a, b = gregorian_to_jdn(year, 1, 1), gregorian_to_jdn(year, 12, 31)
        hd.precision = "year"
    hd.calendar, hd.method = "gregorian", "Christian-era year (mîlâd-ı İseviyye) as written, taken as Gregorian"
    hd.gregorian_start, hd.gregorian_end = iso(jdn_to_gregorian(a)), iso(jdn_to_gregorian(b))
    hd.julian_start, hd.julian_end = iso(jdn_to_julian(a)), iso(jdn_to_julian(b))
    hd.western_civil_start, hd.western_civil_end = western_civil(a), western_civil(b)
    hd.uncertainty_days = 0
    hd.notes.append(f"Christian-era date ({year}{'-%02d' % month if month else ''}{'-%02d' % day if day else ''} as written)")
    return True


# Hand readings for slips the rules cannot settle: (volume start, folded expression) -> (year, note).
# Checked against the register: a year after the register ends is not possible for a registration date.
HAND_YEARS = {
    (966, "li sene seba ve sittin ve seba mie"):
        (967, "'seb‘a mi’e' (767) in a 966-68 register; read as tis‘a mi’e, 967"),
    (1171, "1069 senesi zilkadesinin dokuzuncu gunu"):
        (1169, "1069 is a century before this register of 1171-72; read as 1169"),
    (1154, "fi sene 300"): (None, "a yearly rent in an account, not a date"),
    (1154, "fi sene 420"): (None, "a yearly rent in an account, not a date"),
    (1154, "sene 500 sinin 1000"): (None, "a yearly payment in an account, not a date"),
    (966, "cera zalike ve hurrire fi gurreti recebil murecceb li sene seba ve sittin ve seba mie"):
        (967, "'seb‘a mi’e' (767) in a 966-68 register; read as tis‘a mi’e, 967"),
    (1027, "fil yevmis salis min sabanil muazzam sene sitte seba ve isrin ve velf"):
        (1027, "'sitte seb‘a' (six, corrected to seven) 've ışrîn ve velf [elf]' = 1027"),
    (1171, "bin yetmis bir senesi cemaziyelahiresinin onuncu gunu"):
        (1171, "'işbu bin yetmiş bir senesi': 'yüz' left out; the year of the register"),
    (1171, "bin yetmis bir senesi cemaziyelahiresinde"):
        (1171, "'yüz' left out ('bin yetmiş bir' in the register of 1171-72)"),
    (1171, "bin altmis bes senesi muharreminde"):
        (1165, "'yüz' left out: a loan between the parties to a case of 1171"),
    (1171, "bin yuz altmsi iki senesi muharremi evahirine"):
        (1162, "'altmşı' is a misprint of 'altmışı'"),
    (1047, "fil yevmit tasi vel isrin min sehri recebil ferd sene seba ve erbaa ve elf"):
        (1047, "'erba‘a' (four) for 'erba‘în' (forty) in the register of 1047"),
    (1109, "bin yuz seksen senesi sabanil muazzami gurresinde"):
        (1108, "'seksen' (80) for 'sekiz' (8): the account runs nineteen months, from Şa‘bân to the end of Safer 1110"),
    (1073, "fi 13 sevval sene 10 73"):
        (1073, "the editors' 'sene [10] 73'"),
    (1073, "hurrire fil yevmis sadis aser min zilkadetis serife selase ve sebin ve elf"):
        (1073, "'sene' left out before the year"),
    (1073, "bin elli dokuz tarihi senesi sevvalilmukerreminin on besinci gununde"):
        (1059, "'bin elli dokuz târihi senesi'"),
    (1073, "bin yetmis iki senelerinde"):
        (1072, "'bin yetmiş iki senelerinde', about that year"),
    (1073, "bin yetmis tarihi senesinde"):
        (1070, "'bin yetmiş târihi senesinde'"),
    (1073, "4 saban min tarihil mezbur"):
        (1073, "'of the said date': the year of the records before it"),
    (1138, 'fil yevmis sadis min muharremil haram li sene seba ve selasin ve elf'):
        (1137, "'mi’e' omitted from the year (1037 is a century before this 1138-1151 register); read as 1137"),
    (985, 'fi evasiti ramazanil mubarek sene hamse ve semanin ve elf'):
        (985, "'ve elf' where the register (985-986) needs 've tis‘a mi’e': 1085 is a century after it; read as 985"),
    (1042, 'tahriren fil yevmil asir min muharremil haram li sene 1143'):
        (1043, "the editors' '[1]143' in a register of 1042-1043; the year is 1043, the editors' added digit gives 1143"),
    (1042, 'tahriren fil yevmi sehri rebiilahir li sene 1143'):
        (1043, "the editors' '[1]143' in a register of 1042-1043; the year is 1043, the editors' added digit gives 1143"),
    (1020, 'tahriren fil yevmil hamis vel isrin min cumadelula sene 1550'):
        (1050, "'1550' in a register of 1020-1053; a misprint for 1050"),
    (1099, 'fil yevmil sadis vel isrin min saferil hayr li sene sitte mie ve elf'):
        (1106, "'sitte mi’e ve elf' reads literally as 1600; 'sitte [ve] mi’e ve elf' = 1106, just after this 1099-1100 register"),
    (1251, 'fi 22 ca sene 1156'):
        (1256, "'[1]156' in a register of 1251-1257; the hundreds digit is a slip, read as 1256"),
    (1138, 'evasiti sabanil muazzam li sene semanin ve selasin ve elf'):
        (1138, "'mi’e' omitted from the year (1038 is a century before this 1138-1151 register); read as 1138"),
    (1138, 'fil yevmil hadi vel isrin min sabanil muazzam li sene semanin ve selasin ve elf'):
        (1138, "'mi’e' omitted from the year (1038 is a century before this 1138-1151 register); read as 1138"),
    (1138, 'fil yevmil hamis min muharremil haram li sene seba ve selasin ve elf'):
        (1137, "'mi’e' omitted from the year; read as 1137, a year before the register's stated start (1138)"),
    (1138, 'fil yevmis sadis vel isrin min muharremil haram ve li sene tisa ve selasin ve elf'):
        (1139, "'mi’e' omitted from the year (1039 is a century before this 1138-1151 register); read as 1139"),
    (1150, 'bin elli senesi muharremil haraminin ucuncu gunu duhul eden ruz i hizirdan senesi tamamina degin'):
        (1150, "'bin elli' omits 'yüz' (1050 is a century before this 1150-1151 register); read as 1150"),
    (1150, 'tahriren fil yevmis salis aser min sevval li seneti hamse ve miete ve elf'):
        (1150, "'hamse ve mi’ete' (1105) omits 'hamsîn'; this register is 1150-1151, read as 1150"),
    (919, "sene tisa aser ve isrin yillarinin"):
        (919, "'tis‘a aşer ve işrîn yılları' = the years [9]19 and [9]20; the first is given"),
    (1063, "fi gurreti saferil hayr li sene erbaa ve hamsin ve mie ve elf"):
        (1054, "'mi’e' slipped into the year (1154 is after this 1063-64 register); read as 1054"),
    (1247, "doksan dokuz senesi"):
        (1099, "listed between appointments of 1098 and 1100 in the same record"),
    (1063, "fil yevmit tasi min cemaziyelula li sene erbaa ve sittin ve mie ve elf"):
        (1064, "'mi’e' slipped into the registration year (1164 is after this 1063-64 register); read as 1064"),
    (1196, "fi 3 ra sene 119"):
        (1197, "last digit missing in the edition ('sene 119'); the records around it are dated 1-11 Rebî‘ülevvel 1197"),
    (1196, "iki yuz doksan senesi evahirinde"):
        (None, "'iki yüz doksan' (290) cannot be a date in this 1196-97 record (perhaps [bin] yüz doksan, 1190); left unresolved"),
    (940, "tahriren fi sene isrin min zilkade mines suhur sene ihda ve erbain ve tisa mie"):
        (941, "'fî sene ışrîn min Zilka‘de' = on the 20th of Zilkade; the year is 'sene ihdâ [ve] erba‘în ve tis‘a mi’e' (941)"),
    (940, "tahriren fi evahiri saferil muzaffer sene 491"):
        (941, "the edition corrects 'sene 491' to [941] right after the date"),
    (966, "hurrire fi gurreti recebil murecceb li sene seba ve sittin ve seba mie"):
        (967, "'seb‘a mi’e' (767) in a 966-68 register; read as tis‘a mi’e, 967"),
    (930, "tahriren fi evahiri muharremil haram sene 93"):
        (930, "'sene 93' with the last digit missing; the register is 930-36 and the records around it are 930"),
    (930, "cemaziyelevvelinin yirminci gununden uc yila her senesi uc bin"):
        (931, "the year comes before the month ('sene ihdâ ve selâsîne ve tis‘a mi’e Cemâziyelevvelinin yirminci günü'); 'üç bin' is the yearly rent"),
    (1154, "zilhiccetis serife asl i mal i vakf ba muhasebe i evvel sene 26400 an mahsul i murabaha 1800 mahsul i icarat sene 1560"):
        (None, "an account table ('sene 1560' is an amount), not a date"),
    (953, "sene isna ve hamsine ve tisa mie ve selase ve hamsine ve tisa mie iki senede"):
        (952, "two years, 952 and 953 ('iki senede'); the first is given"),
    (956, "sene hamse ve sitte yillarinin"):
        (955, "'hamse ve sitte yılları' = the years [95]5 and [95]6; the first is given"),
    (1154, "bin elli bes senesi muharremil harami gurresinden"):
        (1155, "'yüz' left out ('bin elli ...' in this 1154-55 register, whose other records write 'bin yüz elli ...')"),
    (1154, "bin elli dort senesi tarihiyle"):
        (1154, "'yüz' left out ('bin elli ...' in this 1154-55 register, whose other records write 'bin yüz elli ...')"),
    (1154, "bin elli bes senesi cemaziyelevvelinin yirmi sekizinci gunu"):
        (1155, "'yüz' left out ('bin elli ...' in this 1154-55 register, whose other records write 'bin yüz elli ...')"),
    (1154, "bin elli bes senesinde"):
        (1155, "'yüz' left out ('bin elli ...' in this 1154-55 register, whose other records write 'bin yüz elli ...')"),
    (1154, "bin yirmi uc senesi sehr i rebiulevvelinin yirmi ucuncu gunu"):
        (1123, "'yüz' left out (cited with 1131 and 1154 documents in the same record); read as 1123"),
    (1154, "bin elli dokuz senesi muharremi gurresinden"):
        (1159, "'işbu bin elli dokuz senesi ... altmış senesi' in a 1154-61 register: 'yüz' left out, the account runs 1159-60"),
}


def _hand_key(expr: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", "", fold(expr).replace("-", " ")).split())


def _apply_hand(hd: "HijriDate", expr: str, volume_years) -> None:
    hand = HAND_YEARS.get((volume_years[0] if volume_years else None, _hand_key(expr)))
    if hand:
        hd.year = hand[0]
        hd.notes.append(hand[1])


def _editor_corrections(expr: str) -> str:
    """'sene 1023 [1043]' -> 'sene 1043'; 'selâse [erba‘a] ve sittîn' -> 'erba‘a ve sittîn';
    'sene <<seb‘>> semân ve elf' -> 'sene semân ve elf' (<< >> marks text struck out in the register)."""
    expr = re.sub(r"\s*<<[^<>]*>>\s*", " ", expr)
    # 'sene 1023 [1043]', 'sene 491 [941]', '[1]220 [1221]' are corrections; 'sene 926 [1520]' adds the
    # Gregorian year (about 580 more than the Hijri year in these centuries) and is left alone
    def bracket(m):
        a, b = int((m.group(1) or "") + m.group(2)), int(m.group(3))
        return m.group(0)[: m.end(2) - m.start(0)] if 520 <= b - a <= 640 else m.group(3)
    expr = re.sub(r"(?:\[(\d{1,2})\])?\b(\d{2,4})\s*\[(\d{2,4})\]", bracket, expr)

    def kind(w):  # same kind of number word on both sides = a correction; otherwise an insertion
        for k, d in (("u", UNITS), ("t", TENS), ("x", TEENS_TEN), ("h", HUNDREDS), ("k", THOUSAND)):
            if w in d:
                return k
        w = _clean_num_token(w, TR_NUM)
        return ("tr", len(str(TR_NUM[w]))) if w in TR_NUM else None

    def word(m):
        a, b = kind(_strip_article(fold(m.group(1)))), kind(_strip_article(fold(m.group(2))))
        return m.group(2) if a is not None and a == b else m.group(0)
    return re.sub(r"(\S+)\s+\[([^\]\s\d]+)\]", word, expr)


def _add_thousand(expr: str, volume_years: tuple[int, int] | None) -> tuple[str, int]:
    """'fî 24 Şevval sene 302' in a register of the 13th or 14th century H. is 1302: the century is written, the thousand is not.
    A year from 300 up may lie after the register: 'ihrâc şüd fî 25 L sene 300' is a later note beside a record of 1279.
    'Teşrîn-i evvel sene 908' (month of the solar year) is 1908."""
    if not volume_years or volume_years[0] < 1200:
        return expr, 0
    expr0 = expr
    if volume_years[0] >= 1270:
        expr = re.sub(r"(?i)((?:evvel|s[aâ]n[iî]|[sş]ubat|mart|nisan|may[ıi]s|haziran|temmuz|a[gğ]ustos|eyl[uû]l)\w*\s+sene\s+)(9[0-4]\d)\b", r"\g<1>1\2", expr)
    new = re.sub(r"(?i)(\bsene(?:si|ti)?\s+|\s(?:ra|ca|za|m|s|r|c|b|ş|n|l|z)\.?\s+)([23]\d\d)\b(?![.,]\d)",
                 lambda m: f"{m[1]}1{m[2]}" if int(m[2]) >= 300 or 1000 + int(m[2]) <= volume_years[1] + 2 else m[0], expr)
    return new, int(new != expr0)


FORMULA_RE = re.compile(r"\s(?=(?:Tahr[iî]ren|Hurrire)\s)")  # the date begins here, not at a name before it


def parse_expression(expr: str, volume_years: tuple[int, int] | None = None) -> HijriDate:
    """Parse one date expression (the verbatim passage) into Hijri components."""
    hd = HijriDate(expression=expr, span=None)
    formula = FORMULA_RE.search(expr)
    fixed = _editor_corrections(expr[formula.end():] if formula else expr)
    if "<<" in expr:
        hd.notes.append("text struck out in the register (<< >>) ignored")
    if not formula and re.sub(r"\s*<<[^<>]*>>\s*", " ", expr) != fixed:
        hd.notes.append("editor's bracketed correction of the year used")
    fixed = re.sub(r"\[(\d{1,3})\](?=\d)", r"\1", fixed)  # 'sene [11]79', '[1]178': digits the editors supply
    fixed = re.sub(r"\b(gurre|selh)-i\b", r"\1i", fixed)  # 'selh-i Ra'
    fixed = re.sub(r"\bsene(?=1\d{3}\b)", "sene ", fixed)  # 'sene1206'
    fixed = re.sub(r"\bmin[\s-]+şehri[\s-]+(?=(?:Ra|Ca|Za|M|S|R|C|B|Ş|N|L|Z)\b)", "min-", fixed)  # '15 min-şehri R'
    fixed = re.sub(r"(\b\d{1,2}|\bgurre\w*|\bselh\w*|\(\s*\))[\s-]+min[\s-]+(?=\w)", r"\1 ", fixed)  # 'Fî 3 min-Zilhicce', '27 min-Ş'
    fixed, thousand = _add_thousand(fixed, volume_years)
    if thousand:
        hd.year_inferred_from_volume = True
        hd.notes.append("thousand left out in the text ('sene 302' = 1302)")
    f = fold(fixed)
    f = re.sub(r"\bbade(?:l)? elf\b", "ve elf", f)  # 'semân ba‘de elf' = eight after the thousand = 1008
    f = re.sub(r"\b(tisa|seba|sitte|hamse|erbaa|selase|semane|isna)mie\b", r"\1 mie", f)  # 'tis‘ami’e' = tis‘a mi’e
    f = re.sub(r"\bsene(?=(?:selas|erba|hams|sitt|seba|seman|tisa|isna|ihda))", "sene ", f)  # 'li-seneselâsîn' (fused)
    # 'Cumâdelûlâsene 925', 'Rebî‘ülâhirsene 1154', 'şühûrisene seb‘a' (word fused to the following 'sene')
    f = re.sub(r"(?<=[a-z])sene(?=\s+(?:\d{2,4}\b|selas|erba|hams|sitt|seba|seman|tisa|isna|isne|ihda))", " sene", f)
    if _parse_christian_era(hd, f):
        return hd
    f = re.sub(r"\b(yevm[iu]?l)(?=(?:isrin|hadi|asir|sani|salis|rabi|hamis|sadis|sabi|samin|tasi)\b)", r"\1 ", f)  # 'yevmi’lışrîn' (fused)
    month, mm = _month_in(f)
    if month is None and _parse_solar(hd, f):
        return hd
    # numeric abbreviated month: "15 Ra 1178", "Fî 3 Za sene 1180"
    if month is None:
        low = fixed.lower().replace("[", "").replace("]", "").replace("i̇", "i")
        am = re.search(r"(\d{1,2}|\(\s*\)|gurre\w*|selh\w*|evâil\w*|evâsıt\w*|evâhir\w*)\s+(ra|ca|za|m|s|r|c|b|ş|n|l|z)\.?\s+(?:sene\s+)?(\d{2,4})\b", low)
        if am:
            month, hd.year = ABBR_MONTHS[am.group(2)], int(am.group(3))
            hd.month = month
            dtok = am.group(1)
            if dtok.isdigit():
                hd.day = int(dtok)
            elif dtok.startswith("("):
                hd.notes.append("day left blank in the register")
            elif dtok.startswith("gurre"):
                hd.day, hd.qualifier = 1, "gurre"
            elif dtok.startswith("selh"):
                hd.qualifier = "selh"
                hd.day = islamic_month_length(hd.year, month) if hd.year >= 300 else None
            else:
                hd.qualifier = {"evâi": "evail", "evâs": "evasit", "evâh": "evahir"}[dtok[:4]]
                hd.day_range = {"evail": (1, 10), "evasit": (11, 20), "evahir": (21, 30)}[hd.qualifier]
            hd.notes.append("abbreviated month name")
            _apply_hand(hd, expr, volume_years)
            if hd.year is None:
                return hd
            if hd.year < 300 and volume_years:
                for base in (900, 1000, 1100, 1200, 1300):
                    if volume_years[0] - 2 <= base + hd.year <= volume_years[1] + 2:
                        hd.year += base
                        hd.year_inferred_from_volume = True
                        hd.notes.append("century of abbreviated year inferred from volume date range")
                        break
            return resolve(hd)
    hd.month = month

    # year: digits after "sene" (with [1]178 style editor brackets already folded) or Arabic/Turkish words
    ym = YEAR_DIGITS_RE.search(f)
    words_used: list[str] = []
    if ym:
        hd.year = int(ym.group(1) or ym.group(2))
        if hd.year < 300 and volume_years:
            # abbreviated year ("sene 78"): take the century that falls inside the volume's range
            for base in (900, 1000, 1100, 1200, 1300):
                if volume_years[0] - 2 <= base + hd.year <= volume_years[1] + 2:
                    hd.year = base + hd.year
                    hd.year_inferred_from_volume = True
                    hd.notes.append("century of abbreviated year inferred from volume date range")
                    break
            else:
                hd.notes.append(f"abbreviated year {hd.year}: century not inferable from the volume")
                hd.year = None
    else:
        # "bin yüz yetmiş yedi senesi", "iki yüz otuz beş senesi" (Turkish words before 'sene...')
        # 'senesi...' only: a bare 'bir sene' / 'iki sene üç ay' is a duration, not a year label
        tm = re.search(r"((?:\b(?:bin|yuz|yüz|bir|iki|uc|üç|dort|dört|bes|beş|alti|altı|yedi|sekiz|dokuz|on|yirmi|otuz|otaz|kirk|kırk|elli|altmis|altmış|yetmis|yetmiş|seksen|doksan)\b\s*)+)senesi\w*", f)
        if tm:
            words_used = tm.group(1).split()
            hd.year, _ = turkish_number(words_used)
        else:
            sm = SENE_RE.search(f)
            if sm:
                toks = f[sm.end():].split()
                # skip 'li', 'min'
                while toks and toks[0] in ("li", "min", "mine"):
                    toks = toks[1:]
                val, n = arabic_number(toks)
                if val is None:
                    val, n = turkish_number(toks)
                if val is None:  # 'sene min şuhûr-ı sene seb‘a ve işrîn ...': the year follows a later 'sene'
                    for sm2 in SENE_RE.finditer(f, sm.end(), sm.end() + 40):
                        toks2 = f[sm2.end():].split()
                        while toks2 and toks2[0] in ("li", "min", "mine"):
                            toks2 = toks2[1:]
                        v2, n2 = arabic_number(toks2)
                        if v2 is not None and v2 >= 100:
                            toks, val, n = toks2, v2, n2
                            break
                hd.year = val
                words_used = [_strip_article(t) for t in toks[:n]]
                gap = next((k for k in range(n, min(n + 2, len(toks))) if toks[k].startswith("(")), None)
                if val is not None and gap is not None and not re.search(r"\([^)]{0,3}\)\s*\[", fixed) and \
                        any(_strip_article(t) in _AR_WORDS for t in toks[gap + 1:gap + 5] if t not in ("ve", ")")):
                    hd.notes.append("part of the year is missing in the edition ('( )')")
                    hd.year = None
        if hd.year is not None:
            if hd.year < 100 and RELATIVE_RE.search(f):
                hd.notes.append(f"relative period ({hd.year} years) counted from the document, not a calendar year")
                hd.year = None
            else:
                hd.year = _infer_elided(hd, hd.year, words_used, volume_years)
    _apply_hand(hd, expr, volume_years)

    # day
    for q, rx in QUAL_PATTERNS:
        if rx.search(f):
            hd.qualifier = q
            break
    pre = f[: mm.start()] if mm else f
    if hd.qualifier == "gurre":
        hd.day = 1
    elif hd.qualifier == "selh" and hd.month:
        hd.notes.append("selh = last day of the month")
        hd.day = None
        hd.day_range = (29, 30)  # resolved to month length in resolve()
    elif hd.qualifier == "evail":
        hd.day_range = (1, 10)
    elif hd.qualifier == "evasit":
        hd.day_range = (11, 20)
    elif hd.qualifier == "evahir":
        hd.day_range = (21, 30)
    elif hd.qualifier == "nisf":
        hd.day = 15
        hd.notes.append("nısf (middle) read as the 15th")
    else:
        dm = DAY_BEFORE_MONTH_RE.search(pre)
        if dm and month:
            hd.day = int(dm.group(1))
        else:
            # Arabic ordinal day: "fi'l-yevmi's-samin ve'l-isrin min şehri ..."
            tro = re.search(r"((?:\b(?:bir|iki|uc|dort|bes|alti|yedi|sekiz|dokuz|on|yirmi|otuz)\w*\s*){1,2})\s*gun", f)
            trd = _turkish_ordinal(tro.group(1)) if tro else None
            if trd and month:
                hd.day = trd
            ym2 = None if trd else re.search(r"\byevm\w*\s+(.*)$", pre) or re.search(r"\bfi[ltsrh]?\s+(?:[tsrhl]\s+)?(.*)$", pre)
            if ym2:
                toks = [t for t in ym2.group(1).split() if t not in ("s", "t", "r", "l", "el", "ul", "min", "sehri", "mine", "şehri")]
                d = _ordinal_day(toks)
                if d:
                    hd.day = d
    if hd.qualifier == "selh" and hd.month and hd.year:
        hd.day_range = None
        hd.day = islamic_month_length(hd.year, hd.month)
    return resolve(hd)


TR_ORD = {"bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10,
          "yirmi": 20, "otuz": 30}


def _turkish_ordinal(phrase: str) -> int | None:
    """'yirmi besinci' -> 25, 'yirminci' -> 20 (folded input)."""
    total = 0
    for tok in phrase.split():
        stem = re.sub(r"(?:inci|nci|uncu|ncu|ıncı|ncı|üncü)\w*$", "", tok)
        stem = {"birinc": "bir", "dordu": "dort", "ucu": "uc", "ilk": "bir"}.get(stem, stem)
        stem = stem.rstrip("ı")
        if stem in TR_ORD:
            total += TR_ORD[stem]
        elif stem + "i" in TR_ORD:
            total += TR_ORD[stem + "i"]
        else:
            return None
    return total if 1 <= total <= 30 else None


def _ordinal_day(toks: list[str]) -> int | None:
    total, seen = 0, False
    for t, after in zip(toks, [*toks[1:], ""]):
        if t in ("i", "u") and after in ("aser", "asere", "aşer", "aşere"):
            continue  # 'yevmi’l-hâmis-i aşer' = the 15th
        t2 = t[1:] if t.startswith(("s", "t", "r", "l")) and t[1:] in ORDINAL_DAYS else t
        t2 = t2[2:] if t2.startswith("ve") and t2[2:] in {**TENS, **ORDINAL_DAYS} else t2
        if t2 in ("ve", "vel"):
            continue
        if t2 in ORDINAL_DAYS:
            total += ORDINAL_DAYS[t2] if not (seen and ORDINAL_DAYS[t2] == 1 and total) else 0
            seen = True
        elif t2 in ("aser", "asere", "aşer", "aşere"):
            total += 10
            seen = True
        elif t2 in TENS:
            total += TENS[t2]
            seen = True
        elif t2 in ("isrin", "işrin", "ışrin"):
            total += 20
            seen = True
        else:
            if seen:
                break
    return total if seen and 1 <= total <= 30 else None


# Candidate date passages in a record: a month name or 'sene' with a number near it.
ABBR_CANDIDATE_RE = re.compile(
    r"(?:F[iî][\s-]*)?(?:\[?\d{1,2}\]?|gurre\w*(?:-i)?|selh\w*(?:-i)?|evâ\w+|\(\s*\)(?=[^\n]{1,20}sene))[\s-]+(?:min[\s-]+)?(?:şehri[\s-]+)?"
    r"(?:Ra|Ca|Za|M|S|R|C|B|Ş|N|L|Z)\b\.?(?:\s+\[[^\]\d\s]{3,20}\](?=\s+sene))?\s+(?:sene\s+|sene(?=1))?"
    r"(?:\d{3}\[\d\]|(?:\[\d{1,3}\]\d{1,3}|\[?\d\]?\d{2,3})\b)"
)
CANDIDATE_RE = re.compile(
    r"(?:(?<!\w)(?:tahr[iî]ren|hurrire|f[iî](?:’l)?|fi’l-yevm|fî-)[^.\n]{0,80}?)?"
    r"(?:\b\d{1,2}\s+)?"
    r"(?:Muharrem|Safer|Rebî|Rebi|Cemâzi|Cemazi|Cumâde|Cumade|Receb|\[Re\]ceb|Şa‘bân|Şaban|Şa‘ban|Ramazân|Ramazan|Şevvâl|Şevval|Zi’l-ka|Zilka|Zil‘ka|Zi’l-hicce|Zilhicce|Âhiri’l-Cumâdeyn|evâhir|evâil|evâsıt)"
    r"[^.\n]{0,140}?(?:sene(?:te|ti|si)?|li-sene)\s+(?:\d{3}\[\d\]|\[\d{1,3}\]\d{1,3}|\[?\d\]?\d{2,3}|[^.\n]{3,80}?(?:elf|elfeyn|mi’e|mi’ete|mie|bin)\b|\d{2,4})",
    re.I,
)


CORRECTED_YEAR = re.compile(r"(?<=\d)\s*\[(?:9\d\d|1\d{3})\]")  # 'sene 1162 [1163]': the editors' correction belongs to the date; '[148]' is a page


def find_dates(text: str, volume_years: tuple[int, int] | None = None) -> list[HijriDate]:
    out = []
    spans = []
    plain = text.replace("ˈ", "’")  # glt114 prints the apostrophe as 'ˈ': same length, so the places in the text stay
    for rx in (CANDIDATE_RE, ABBR_CANDIDATE_RE):
        for m in rx.finditer(plain):
            if any(a <= m.start() < b or a < m.end() <= b for a, b in spans):
                continue
            a, b = m.span()
            formula = FORMULA_RE.search(plain[a:b])
            b = c.end() if (c := CORRECTED_YEAR.match(plain, b)) else b
            a += formula.end() if formula else 0  # 'Halil b. Şaban şehâdetleriyle ... Tahrîren fî 2 Cemâziyelevvel': a man, not the month
            hd = parse_expression(text[a:b], volume_years)
            hd.span = (a, b)
            spans.append(hd.span)
            out.append(hd)
    out.sort(key=lambda d: d.span[0])
    return out


# before a list: the months an account covers ('gurre-i Muharrem sene 1043 ilâ-gāyeti Zilhicce'), or the day of a death ('mâte ... fî evâil-i')
_OTHER_DATE = re.compile(r"\bil[âa][-\s]+g[āâa]ye|\ban-zam[âa]n|\bder-tahv[îi]l|\bg[uü]rre\S*\s*\[?$|\bg[uü]rre\S*\s+[^.\n]{0,30}\n|\b(?:m[âa]t(?:e|et)|fevt|vef[âa]t)\b[^.\n]*\n(?![^.]*tahr)|(?:sene|senesi)\s*[\[\]\d]+\s*\]?\s*[’'ˈ]")


def registration_date(text: str, volume_years: tuple[int, int] | None = None) -> HijriDate | None:
    """The record's own date: conventionally the last date formula of the record,
    usually introduced by 'Tahrîren', 'Hurrire', 'Fî' and followed by the witness list."""
    ds = [d for d in find_dates(text, volume_years) if d.precision != "unresolved" and d.calendar == "hijri"]
    if not ds:
        return None
    last = ds[-1]
    tail_start = len(text) * 0.5
    if last.span and last.span[0] >= tail_start:
        return last
    if last.span and text.count("|", last.span[1]) >= 2 and "|" not in text[:last.span[0]] and not _OTHER_DATE.search(
            text[max(0, last.span[0] - 160):last.span[0]] + "\n" + text[last.span[0]:last.span[1] + 25]):
        return last  # an estate: the date stands before the list of goods ('Kaftan | 250 Leğen | 130 ...')
    return None
