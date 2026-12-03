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
    (r"filori|flori|altın|altun|sultânî|sultani|şerîfî|şerifi|eşrefî|zer-i|zincirli|mahbûb|fındık", "gold_coin"),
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
NUM_TYPOS = {"elliş": "elli", "otanz": "otuz", "otaz": "otuz", "kırı": "kırk"}
# case / possessive endings on a number word: 'dört yüzünü', 'iki binini', 'yüz kırkını', 'beş yüzden'
NUM_ENDINGS = ("ünü", "ünün", "ü", "ün", "unu", "u", "ini", "ını", "inin", "ının", "i", "ı", "in", "ın", "sini", "sın",
               "sin", "si", "sı", "den", "dan", "ten", "tan", "e", "a", "ye", "ya", "de", "da", "ne", "na",
               "üne", "una", "ine", "ına", "sine", "sına")  # yüzüne, altısına: dative after the possessive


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
    out, total, cur, seen, i = [], 0, 0, False, 0
    while i < len(toks):
        t = toks[i]
        if t in TR_UNITS:
            cur += TR_UNITS[t]; seen = True
        elif t in TR_TENS:
            cur += TR_TENS[t]; seen = True
        elif t in ("yüz", "yuz"):
            cur = (cur or 1) * 100; seen = True
        elif t in big:
            total += (cur or 1) * big[t]; cur = 0; seen = True
        elif t == "ve" and seen:
            pass
        elif seen:
            out.append((None if t in ("buçuk", "bucuk") else total + cur, i))
            total, cur, seen = 0, 0, False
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


def digits_in(text: str) -> set[float]:
    out = set()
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
        for tok in re.findall(r"[a-zçğıöşü]+", text.lower()) + ["."]:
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


def validate(ext: dict, rec: dict, volume: dict | None = None) -> tuple[list[dict], dict]:
    """Returns (issues, derived) where derived holds deterministic enrichments (date conversions)."""
    issues: list[dict] = []
    src = rec["text"] + " " + " ".join(rec.get("editor_notes") or []) + " " + rec.get("heading", "")
    sf = fold(src)
    persons = {p["person_id"]: p for p in ext.get("persons", [])}
    places = {p["place_id"]: p for p in ext.get("places", [])}
    dates_ = {d["date_id"]: d for d in ext.get("dates", [])}
    events = {e["event_id"]: e for e in ext.get("events", [])}
    vy = (volume["hijri_start"], volume["hijri_end"]) if volume and volume.get("hijri_start") else None

    # -- support of quotes
    for pid, p in persons.items():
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
            issues.append(_issue("error", "place_name_not_in_source", f"places.{plid}", pl["name_original"]))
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
            if d.get("hijri_day") and hd.day is None and hd.day_range:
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
            if num_words is not None and any(abs(w - a["value"]) < 1e-6 for w in turkish_word_amounts(vt)):
                num_words = a["value"]
            if num_words is not None and not in_digits and abs(num_words - a["value"]) > 1e-6:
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
        src_nums = {n for n in digits_in(rec["text"]) if n >= 10}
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
