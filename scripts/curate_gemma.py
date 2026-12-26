"""Deterministic clean-up of the error patterns of Gemma 4 26B-A4B (no API calls). Idempotent.

- religion / legal status without a supporting word: the evidence is taken from the person's name, quote or the words beside it
  if it holds the marker ('zimmî', 'câriye', 'mu‘tak' ...), otherwise the value is removed
- gender likewise ('bt.', 'Hâtun', 'b.', 'Ağa' ...), otherwise null
- an event quote with a word dropped or changed -> the exact passage of the source
- the same sum repeated in a second event that only refers back to it ('meblağ-ı mezbûr') -> kept in the event that
  states it in words
- the editor's heading copied in front of a translation -> removed
- two places joined in one name ('Mahmiye-i Galata, Okçu Musa mahallesi') -> the part that is in the source
- an event without a quote that is empty or only says the record was registered -> removed
- Istanbul's Ottoman names, event types and references to missing amounts tidied as in curate_manual.py
- the closing date: its missing beginning restored, or added from the source when the model left it out
- a status word written as the event type -> the subcategory; an amount listed twice in one event -> once
- persons who only attest the record (already in instrumental_witnesses) -> removed; roles of a lawsuit written as family relations -> removed
- a misread year repeated in the translations -> the year of the date's own words
- then the hand corrections of gemma_hand_fixes.py ('curation: ...')
- a relation target that is a place id for a person id ('p2' for 'h2') -> the person, if it exists and is not the same one

Each change is logged in record_ambiguity_flags as 'curation (structural): ...'.
Usage: python scripts/curate_gemma.py <volume_id> ...      run after repair_schema.py, before curate_auto.py
"""
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import gemma_hand_fixes as hand  # noqa: E402
from ottoman_ledger.dates import parse_expression  # noqa: E402
from curate_manual import FEM, MAL, STATUS_WORDS, canonical_istanbul  # noqa: E402
from ottoman_ledger.validate import _num_tokens, _runs, digits_in, fold, supported  # noqa: E402

D = ROOT / "work" / "extractions" / "gemma-4-26b-a4b"
YEAR_WORDS = re.compile(r"\bbin on (yirmi|otuz|kırk|elli|altmış|yetmiş|seksen|doksan)\b")
HAND_TRANSLATIONS = json.loads((ROOT / "data" / "hand_records" / "translations.json").read_text())
DATE_START = re.compile(r"(?:(?:[Cc]erâ zâlike ve )?(?:[Hh]urrire|[Tt]ahrîren)[, ]+)?(?:[Ff]i’l-yevmi|[Ff]i’[a-zşç]-|[Ff]î )[^.:]{0,45}$")
DATE_FORMULA = re.compile(r"(?:(?:[Cc]erâ zâlike ve )?(?:[Hh]urrire|[Tt]ahrîren) )?(?:[Ff]i’|[Ee]l-)[^.:]{0,60}?\b(?:min|mine’l-)[^.:]{5,60}? elf\b")
FILLER = re.compile(r"^$|^(?:end of record|empty event)", re.I)
REGISTRATION = re.compile(r"regist|record", re.I)


# spelling the model uses -> value of the documented vocabulary; the word that must be quoted for it
VOCAB = [(r"z[iı]mm|dhimm", "zimmi"), (r"jew|yah[uû]d|musev", "jewish"), (r"ermen|armen", "armenian"),
         (r"nasr[aâ]n|chris|h[ıi]risti", "christian"), (r"^r[uû]m$|greek", "greek_orthodox"), (r"kat[oô]l|cathol", "catholic"),
         (r"m[uü]ste.?m|har[bi]|foreign|efren|frenk", "foreign_mustemen"), (r"m[uü]hted|convert", "convert"),
         (r"freed|mu.?t[aâ]k|[aâ]z[aâ]d|manumit", "freed_slave"), (r"slave|c[aâ]riye|k[oö]le|meml[uû]k|abd", "slave"),
         (r"minor|sag[iī]r", "minor"), (r"deceas|m[uü]tevef|merh[uû]m|h[aâ]lik|vef[aâ]t|dead", "deceased"),
         (r"seyyid|[sş]er[iî]f", "seyyid"), (r"m[uü]slim|mosl", "muslim"), (r"asker", "askeri"), (r"re[aâ]y", "reaya"),
         (r"k[ıi]bt|gyps", "gypsy_kibti")]
STATUS_WORDS = {**STATUS_WORDS, "muslim": r"müslim|muslim|şeref-i islâm", "greek_orthodox": r"\brûm\b|\brum\b", "catholic": r"katol",
                "foreign_mustemen": r"müste|harbî|harbi|frenk|efrenc|françe|ingiliz|nemçe|venedik", "reaya": r"re[‘’']?âyâ|raiyyet",
                "gypsy_kibti": r"kıbt", "slave": r"abd-i|\babd\b|câriye|cariye|memlûk|memluk|\brıkk|\bgulâm|\bkul\b",
                "freed_slave": r"mu[‘’']?[âa]?t[âa]k|âzâd|azâd|âzad|azad|atîk", "deceased": STATUS_WORDS["deceased"] + r"|mürd|maktûl",
                "askeri": r"sipâhî|sipahi|yeniçeri|askerî|cebeci|topçu|racil|râcil"}


def vocabulary(value: str) -> str | None:
    return next((v for pat, v in VOCAB if re.search(pat, value, re.I)), None)


def marker(value: str, texts: list[str]) -> str | None:
    """The words around a status marker in the person's own quotes, or None."""
    pat = STATUS_WORDS.get(value)
    if not pat:
        return None
    for t in texts:
        m = re.search(r"[\w‘’'\-]*(?:" + pat + r")[\w‘’'\-]*", t or "", re.I)
        if m:
            return m.group(0)
    return None


LABEL = r"(?:editor(?:'s)? heading|editör başlığı)\s*:"
HEADINGS = [re.compile(p, re.I | re.S) for p in (
    r"^\s*\[" + LABEL + r"[^\]]*\]\.?\s*",  # [Editor heading: ...]
    r"^\s*\(" + LABEL + r"(?:[^()]|\([^()]*\))*\)\.?\s*",  # (Editor heading: ... (gloss) ...)
    r"^\s*" + LABEL + r".{0,400}?\[(?:text|metin)\]\s*:?\s*",  # Editor heading: ... [Text]: ...
    r"^\s*" + LABEL + r".*?(?<!\bb)(?<!\bv)(?<!\bbt)(?<!\bno)(?:\.|(?<=\w)\n)\s*(?=[^a-zçğıöşü])",  # one sentence
    r"^[^.]{10,300}\.\s*\[(?:editor heading|editör başlığı)\]\.?\s*",  # ... . [Editor heading].
)]


def without_heading(t: str) -> str:
    """The translation without the editor's heading that the model copied in front of it, and without <br> tags."""
    t = re.sub(r"\s*(?:<br\s*/?>\s*)+", " ", t).strip()
    for pat in HEADINGS:
        m = pat.match(t)
        if m and m.end() < min(600, len(t) * 0.6):
            return re.sub(r"^\s*(?:<br\s*/?>\s*|[/:]\s+)+", "", t[m.end():]).lstrip()
    return t


def verbatim(quote: str, text: str) -> str | None:
    """The source passage an almost exact quote was copied from (a word dropped, an ending changed, '...' in the
    middle): at least 80% of its words occur there in the same order and the passage is at most 1.5 times as long."""
    src = [(m.group(0), m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    q = [fold(w) for w in re.findall(r"\S+", quote) if fold(w)]
    if len(q) < 4:
        return None
    a = [fold(w) for w, _, _ in src]
    best = None
    for start in [i for i, w in enumerate(a) if w == q[0]] or range(0):
        end = min(len(a), start + int(len(q) * 1.5) + 2)
        blocks = [b for b in SequenceMatcher(None, a[start:end], q, autojunk=False).get_matching_blocks() if b.size]
        n, last = sum(b.size for b in blocks), blocks[-1]
        if n >= 0.8 * len(q) and last.b + last.size == len(q) and (best is None or n > best[0]):
            best = (n, start, start + last.a + last.size - 1)
    return text[src[best[1]][1]:src[best[2]][2]].rstrip(",;") if best else None


def has_number(text: str) -> bool:
    return bool(digits_in(text) or any(v for v, _ in _runs(_num_tokens(text)) if v))


def clean(x: dict, text: str) -> list[str]:
    notes, sf = [], fold(text)
    ids = {p["person_id"] for p in x["persons"]}
    for k in ("translation_tr", "translation_en"):
        if (t := without_heading(x[k])) != x[k]:
            x[k] = t
            notes.append(f"{k}: editor's heading or layout tags removed")
    for p in x["persons"]:
        own = [p["name_original"], p.get("evidence") or ""]
        own = [t for t in own if supported(t, sf)]
        at = text.find(p["name_original"])
        if at >= 0:  # 'müteveffâ-yı mezbûr X', 'X nâm zimmî'; not across a comma or into the next name
            end = at + len(p["name_original"])
            own += [re.split(r"[,;.]| ve |\bb\.|\bbt\.", text[max(0, at - 28):at])[-1], re.split(r"[,;.]| ve ", text[end:end + 16])[0]]
        vals = p.get("religion_or_status_explicit") or []
        if vals:
            ev = p.get("status_evidence") or ""
            texts = ([ev] if supported(ev, sf) else []) + own
            found = {}
            for v in vals:
                w = vocabulary(v)
                if w and w not in found and (m := marker(w, texts)):
                    found[w] = m
            if "armenian" not in found and "zimmi" in map(vocabulary, vals) and (m := marker("armenian", texts)):
                found["armenian"] = m  # 'Ermeni' quoted for zimmi: it states the community, not the legal status
            covers = [t for t in texts if t.strip() and found and all(marker(w, [t]) for w in found)]
            quote = (ev if ev in covers else next(iter(found.values())) if len(set(found.values())) == 1
                     else covers[0].strip() if covers else next(iter(found.values()))) if found else None
            if list(found) != vals or quote != p.get("status_evidence"):
                p["religion_or_status_explicit"], p["status_evidence"] = list(found), quote
                lost = [v for v in vals if vocabulary(v) not in found]
                if lost:
                    notes.append(f"{p['person_id']} status {lost} removed (no word in the source states it)")
        if p.get("gender_explicit") and not supported(p.get("gender_evidence") or "", sf):
            nm = p["name_original"]
            ok = FEM.search(nm) if p["gender_explicit"] == "female" else MAL.search(nm) and not FEM.search(nm)
            if ok and supported(nm, sf):
                p["gender_evidence"] = nm
            else:
                notes.append(f"{p['person_id']} gender '{p['gender_explicit']}' removed (no evidence quoted)")
                p["gender_explicit"] = p["gender_evidence"] = None
        for rel in p.get("relations", []):
            t = rel.get("target_person_id")
            if t and t not in ids and re.fullmatch(r"p\d+", t):
                h = "h" + t[1:]
                rel["target_person_id"] = h if h in ids and h != p["person_id"] else None
                notes.append(f"{p['person_id']} relation target {t} -> {rel['target_person_id']}")
    for pl in x["places"]:
        nm = pl["name_original"]
        if "," in nm and not supported(nm, sf):
            part = next((s.strip() for s in reversed(nm.split(",")) if supported(s.strip(), sf)), None)
            if part:
                notes.append(f"{pl['place_id']} '{nm}' -> '{part}'")
                pl["name_original"] = part
    gone = [e["event_id"] for e in x["events"] if not (e.get("evidence") or "").strip() and not e["amounts"] and not e["assets"]
            and (REGISTRATION.search(e["event_type"] + " " + e["status"]) or FILLER.search(e["description_en"].strip()))]
    if gone and len(gone) < len(x["events"]):
        x["events"] = [e for e in x["events"] if e["event_id"] not in gone]
        for e in x["events"]:
            if e.get("depends_on_event_id") in gone:
                e["depends_on_event_id"] = None
        for d in x["dates"]:
            d["refers_to_event_ids"] = [i for i in d["refers_to_event_ids"] if i not in gone]
        notes.append(f"event(s) {', '.join(gone)} removed (closing formula or empty, no quote)")
    for e in x["events"]:
        if e.get("evidence") and not supported(e["evidence"], sf) and (v := verbatim(e["evidence"], text)):
            e["evidence"] = v
            notes.append(f"{e['event_id']} quote restored to the exact words of the source")
    # back-references to a sum stated in another event
    stated = {}
    for e in x["events"]:
        for a in e["amounts"]:
            if has_number(a.get("value_text") or ""):
                stated.setdefault((a["value"], a["currency_normalized"]), e["event_id"])
    for e in x["events"]:
        drop = [i for i, a in enumerate(e["amounts"]) if not has_number(a.get("value_text") or "")
                and stated.get((a["value"], a["currency_normalized"]), e["event_id"]) != e["event_id"]]
        if drop:
            keep = [i for i in range(len(e["amounts"])) if i not in drop]
            remap = {o: n for n, o in enumerate(keep)}
            for i in drop:
                a = e["amounts"][i]
                notes.append(f"{e['event_id']} amount {a['value']:g} removed (refers back to {stated[(a['value'], a['currency_normalized'])]})")
            e["amounts"] = [e["amounts"][i] for i in keep]
            for a in e["amounts"]:
                a["equivalent_to_index"] = remap.get(a.get("equivalent_to_index"))
            for s in e["assets"]:
                s["value_amount_index"] = remap.get(s.get("value_amount_index"))
    for d in x["dates"]:
        # the closing date quoted without its beginning ('Zilka‘deti’ş-şerîfe li sene ...'): the day was missing
        j = text.find(d["expression"]) if d["date_type"] == "registration" else -1
        if j > 0 and (m := DATE_START.search(text[:j])):
            d["expression"] = m[0].lstrip() + d["expression"]
            notes.append(f"{d['date_id']}: beginning of the date restored, '{m[0].strip()}'")
    if not any(d["date_type"] == "registration" for d in x["dates"]) and (ms := list(DATE_FORMULA.finditer(text.split("Şuhûdü")[0]))):
        q = ms[-1][0]
        old = next((d for d in x["dates"] if d["expression"] in q or q in d["expression"]), None)
        if old:
            old["date_type"], old["expression"] = "registration", q
        else:
            h = parse_expression(q)
            i = max([int(re.sub(r"\D", "", d["date_id"]) or 0) for d in x["dates"]] or [0]) + 1
            x["dates"].append({"date_id": f"d{i}", "expression": q, "date_type": "registration", "refers_to_event_ids": [], "calendar": "hijri",
                               "hijri_year": h.year, "hijri_month": h.month, "hijri_day": h.day, "note": None})
        notes.append(f"closing date of the record {'marked as registration date' if old else 'added'}: '{q}'")
    for e in x["events"]:
        t = re.sub(r"[\s\-]+", "_", (e.get("event_type") or "").replace("İ", "i").strip().lower()).strip("_")
        sub = re.sub(r"[\s\-]+", "_", (e.get("subcategory") or "").strip().lower())
        if t in STATUS_AS_TYPE and sub and sub not in STATUS_AS_TYPE | {"none", "unknown"}:
            t = sub  # the status had been written as the type of the event
        e["event_type"] = t if t not in ("", "none", "unknown") else "other"
        one = {}
        for a in e["amounts"]:
            one.setdefault((a["value"], a["value_text"], a["currency_original"]), []).append(a)
        for same in one.values():
            if len(same) == 2 and len(e["amounts"]) == 2 and (same[0]["evidence"] in same[1]["evidence"] or same[1]["evidence"] in same[0]["evidence"]):
                same.sort(key=lambda a: ["settlement", "dower", "wage", "price"].index(a["amount_kind"]) if a["amount_kind"] in ("settlement", "dower", "wage", "price") else 9)
                if any(a["amount_kind"] == "price" for a in same) or same[1]["amount_kind"] in ("total", "debt", same[0]["amount_kind"]) or same[0]["amount_kind"] == "settlement":
                    e["amounts"] = [same[0]]
                else:
                    continue
                same[0]["equivalent_to_index"] = None
                for s in e["assets"]:
                    s["value_amount_index"] = None if s.get("value_amount_index") is None else 0
                notes.append(f"{e['event_id']}: the same amount listed twice, '{same[0]['value_text']}'")
        for s in e["assets"]:
            j = s.get("value_amount_index")
            if j is not None and not 0 <= j < len(e["amounts"]):
                s["value_amount_index"] = None
    body = re.split(r"Şuh[ûu]d", text)[0]
    used = {q["person_id"] for e in x["events"] for q in e["participants"]}
    gone = {p["person_id"] for p in x["persons"] if p["person_id"] not in used and p["name_original"] in x["instrumental_witnesses"] and p["name_original"] not in body}
    if gone:
        x["persons"] = [p for p in x["persons"] if p["person_id"] not in gone]
        notes.append(f"{', '.join(sorted(gone))} removed (only an attesting witness, listed in instrumental_witnesses)")
    for p in x["persons"]:
        for k in ("titles", "occupations", "occupations_en"):
            p[k] = [v for v in p[k] if v.strip()]
        for q in p["relations"]:
            q["relation"] = re.sub(r"[\s\-]+", "_", q["relation"].strip())
            if re.match(r"(?:b|v|bt)\. ", q["evidence"] or "") and q["relation"] in ("mother_of", "father_of"):
                q["relation"] = "daughter_of" if q["evidence"].startswith("bt") else "son_of"
            if q.get("target_person_id") in gone:
                q["target_person_id"] = None
        p["relations"] = [q for q in p["relations"] if q["relation"] not in NOT_RELATIONS]
    for pl in x["places"]:
        n, m = pl["name_original"], pl.get("modern_name")
        new = ("Kos" if n.endswith("İstanköy") and m != "Kos" and m else "Galata" if m == "İstanbul" and re.search(r"Galata$", n)
               else None if m in ("Zeytin", "Santa Maria") or (pl["place_type"] == "mahalle" and m in ("Galata", "İstanbul", "Kasımpaşa", "İstinye")) else m)
        if new != m:
            notes.append(f"{pl['place_id']} '{n}': modern name '{m}' -> {new!r}")
            pl["modern_name"] = new
    for pl in x["places"]:
        if pl["place_type"] == "city" and (c := canonical_istanbul(pl["name_original"])):
            if c != pl["name_original"]:
                notes.append(f"{pl['place_id']} '{pl['name_original']}' -> '{c}'")
            pl["name_original"], pl["modern_name"], pl["modern_country"] = c, "İstanbul", "Türkiye"
    return notes


ONES = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
BIR, ON = "bir iki üç dört beş altı yedi sekiz dokuz".split(), "on yirmi otuz kırk elli altmış yetmiş seksen doksan".split()
STATUS_AS_TYPE = {"completed_transaction", "reported_past_event", "judicial_finding", "planned_or_conditional", "subsequent_event"}
NOT_RELATIONS = {"claimant", "petitioner", "petitioner_of", "defendant", "seller", "buyer", "deceased", "deceased_of", "none"}


def year_forms(y: int) -> tuple[str, str]:
    """(pattern for the English words, Turkish words) of a year between 1000 and 1999"""
    h, r = y // 100 % 10, y % 100
    en = ONES[r - 1] if 0 < r < 20 else "-".join([TENS[r // 10 - 2]] + ([ONES[r % 10 - 1]] if r % 10 else [])) if r else ""
    tr = ["bin"] + ([] if h == 0 else ["yüz"] if h == 1 else [BIR[h - 2 + 1], "yüz"]) + ([ON[r // 10 - 1]] if r // 10 else []) + ([BIR[r % 10 - 1]] if r % 10 else [])
    return "one thousand" + (rf",? (?:and )?{ONES[h - 1]} hundred" if h else "") + (rf",? (?:and )?{en}" if en else ""), " ".join(tr)


def fix_years(x: dict, text: str) -> tuple[dict, list[str]]:
    """The model misread the year of some dates (1073 as 1071, 1173 or 1273) and repeated it in its translations and
    descriptions. The right year is the one parsed from the date's own words."""
    notes = []
    for d in x["dates"]:
        wrong, right = d.get("hijri_year"), parse_expression(d["expression"]).year
        if not wrong or not right or wrong == right or not 1000 < right < 1200 or not 1000 < wrong < 2000:
            continue
        others = {parse_expression(o["expression"]).year for o in x["dates"] if o is not d}
        if wrong in others:
            continue  # the same number is right for another date: left to the hand corrections
        (wen, wtr), (ren, rtr) = year_forms(wrong), year_forms(right)
        ren = ren.replace(",? (?:and )?", " ")

        def walk(o, key=""):
            if isinstance(o, dict):
                return {k: v if k in ("evidence", "expression", "record_ambiguity_flags") else walk(v, k) for k, v in o.items()}
            if isinstance(o, list):
                return [walk(v, key) for v in o]
            if isinstance(o, str) and key in ("translation_tr", "translation_en", "summary_en", "description_en", "description_tr", "value", "note"):
                o = re.sub(rf"\b{wrong}\b", str(right), o)
                o = re.sub(rf"\b{wen}\b(?! akçe| hundred)", ren, o)
                o = re.sub(rf"\b{wtr}\b(?= *(?:\(|sene|yıl|tarih))", rtr, o)
                if wrong // 100 == right // 100:
                    o = re.sub(rf"(?<!bin )\b{wtr[4:]}(?:inci yılı)?(?= *\((?:H\. *)?{right}\))", rtr, o)
            return o

        y = walk(x)
        if y != x:
            x = y
            notes.append(f"year {wrong} -> {right} in the translations and descriptions ('{d['expression']}')")
    return x, notes


def replace_text(o, old: str, new: str):
    if isinstance(o, str):
        return o if new in o and old in new else o.replace(old, new)
    if isinstance(o, dict):
        return {k: v if k == "record_ambiguity_flags" else replace_text(v, old, new) for k, v in o.items()}
    return [replace_text(v, old, new) for v in o] if isinstance(o, list) else o


def by_hand(rid: str, x: dict, text: str) -> tuple[dict, list[str]]:
    x, notes = fix_years(x, text)
    event = lambda i: next((e for e in x["events"] if e["event_id"] == i), None)  # noqa: E731
    for r, old, new, why in hand.TEXT:
        if r == rid and (y := replace_text(x, old, new)) != x:
            x = y
            notes.append(f"'{old}' -> '{new}' ({why})")
    for r, e, i, upd in hand.AMOUNTS:
        if r == rid and any(event(e)["amounts"][i][k] != v for k, v in upd.items()):
            event(e)["amounts"][i].update(upd)
            notes.append(f"{e} amount {i}: {upd}")
    for r, e, t, why in hand.DROP_AMOUNTS:
        if r == rid and any(a["value_text"] == t for a in event(e)["amounts"]):
            event(e)["amounts"] = [a for a in event(e)["amounts"] if a["value_text"] != t]
            for a in event(e)["amounts"] + event(e)["assets"]:
                a.update({k: None for k in ("equivalent_to_index", "value_amount_index") if k in a})
            notes.append(f"{e}: amount '{t}' removed ({why})")
    for r, e, q in hand.EVIDENCE:
        if r == rid and event(e)["evidence"] != q:
            assert q in text, (rid, e, "quote is not verbatim")
            event(e)["evidence"] = q
            notes.append(f"{e} quote corrected")
    for r, ids, why in hand.DROP_PERSONS:
        if r == rid and any(p["person_id"] in ids for p in x["persons"]):
            x["persons"] = [p for p in x["persons"] if p["person_id"] not in ids]
            for p in x["persons"]:
                p["relations"] = [q for q in p["relations"] if q.get("target_person_id") not in ids]
            for e in x["events"]:
                e["participants"] = [q for q in e["participants"] if q["person_id"] not in ids]
                for a in e["amounts"]:
                    a.update({k: None for k in ("payer_person_id", "payee_person_id") if a.get(k) in ids})
            notes.append(f"{', '.join(ids)} removed ({why})")
    for r, i, name in hand.PLACE_NAMES:
        if r == rid and (pl := next(p for p in x["places"] if p["place_id"] == i))["name_original"] != name:
            pl["name_original"], pl["modern_name"], pl["evidence"] = name, None, name
            notes.append(f"{i} quoted as '{name}' (not Arnavutköy on the Bosphorus)")
    for r, ids, why in hand.DROP_PLACES:
        if r == rid and any(p["place_id"] in ids for p in x["places"]):
            x["places"] = [p for p in x["places"] if p["place_id"] not in ids]
            for p in x["places"]:
                p["parent_place_id"] = None if p.get("parent_place_id") in ids else p.get("parent_place_id")
            for p in x["persons"]:
                p["residence_place_id"] = None if p.get("residence_place_id") in ids else p.get("residence_place_id")
            for e in x["events"]:
                e["place_ids"] = [i for i in e["place_ids"] if i not in ids]
            notes.append(f"{', '.join(ids)} removed ({why})")
    if rid in HAND_TRANSLATIONS and x["translation_en"] != HAND_TRANSLATIONS[rid]["en"]:
        x["translation_tr"], x["translation_en"] = HAND_TRANSLATIONS[rid]["tr"], HAND_TRANSLATIONS[rid]["en"]
        notes.append("both translations rewritten by hand")
    if YEAR_WORDS.search(x["translation_tr"]):
        x["translation_tr"] = YEAR_WORDS.sub(r"bin \1", x["translation_tr"])
        notes.append("Turkish translation: year words corrected ('bin on yetmiş' -> 'bin yetmiş')")
    for r, lang, old, new in hand.DATES:
        key = f"translation_{lang}"
        # whole words, last occurrence ('eighth' does not match 'twenty-eighth')
        if r == rid and (m := list(re.finditer(rf"(?<![\w-]){re.escape(old)}(?!\w)", x[key]))) \
                and f"curation: date in the translation ({lang}): '{old}' -> '{new}'" not in x["record_ambiguity_flags"]:
            x[key] = x[key][:m[-1].start()] + new + x[key][m[-1].end():]
            notes.append(f"date in the translation ({lang}): '{old}' -> '{new}'")
    if rid in hand.WITNESS_LIST:
        names = ", ".join(x["instrumental_witnesses"])
        for key, gap, end in zip(("translation_tr", "translation_en"), hand.WITNESS_LIST[rid], (" ve başkaları.", " and others.")):
            if gap in x[key]:
                x[key] = x[key].replace(gap, names + end)
                notes.append(f"{key}: names of the witnesses put in place of '{gap}'")
    return x, notes


def main(vols):
    text = {}
    for line in open(ROOT / "work" / "corpus" / "records.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["volume_id"] in vols:
            text[r["record_id"]] = r["text"]
    n = c = 0
    for rid in sorted(text):
        f = D / f"{rid}.json"
        if not f.exists():
            continue
        d = json.loads(f.read_text())
        if not d.get("extraction"):
            continue
        before = json.dumps(d["extraction"], ensure_ascii=False)
        notes = clean(d["extraction"], text[rid])
        d["extraction"], manual = by_hand(rid, d["extraction"], text[rid])
        d["extraction"]["record_ambiguity_flags"] += [f"curation (structural): {m}" for m in notes] + [f"curation: {m}" for m in manual]
        notes += manual
        if json.dumps(d["extraction"], ensure_ascii=False) != before:
            f.write_text(json.dumps(d, ensure_ascii=False))
            n += 1; c += len(notes)
    print(f"{n} records changed, {c} notes")


if __name__ == "__main__":
    main(set(sys.argv[1:]))
