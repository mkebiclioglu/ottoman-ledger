"""Replace quotes that are not verbatim by the passage of the source they misquote (no API calls). Idempotent.

Only what `validate` reports as not in the source is touched:
- amount wording ('elliş sekiz bin' for 'elli sekiz bin')  -> the same stretch of the source, if it is at least 85% identical
                                                              and states the same number
- person and place names with a slip of a letter or two    -> the same, if at least 88% identical
- rates ('binde on beş' = 15 per thousand)                  -> the number, not the fraction 0.015
- sums that are not stated ('bir mikdâr akçe') given as 0      -> removed
- event evidence stitched from several passages            -> its parts that are in the source, else its longest part (40+ characters)
- date expressions that are not in the source and carry no year, month or day -> removed

- events the model itself calls a placeholder, with no evidence -> removed

Everything else is left for a decision by hand. Changes are logged in record_ambiguity_flags as 'curation: ...'.
Usage: python scripts/curate_quotes.py <volume_id> ...
"""
import json
import os
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger.validate import fold, supported, turkish_words_to_int, validate  # noqa: E402

D = ROOT / "work" / "extractions" / os.environ.get("LEDGER_MODEL", "hy4-flash")


UNSTATED = re.compile(r"mikd[âa]r|f[üu]l[ûu]s|n[âa]-?\s?ma[‘’']?l[ûu]m|mech[ûu]l", re.I)


def nearest(src: str, quote: str, least: float) -> str | None:
    """The run of whole words of `src` most like `quote`."""
    words = [(m.start(), m.end()) for m in re.finditer(r"\S+", src)]
    n, want, best = len(quote.split()), fold(quote), (0.0, None)
    for k in (n - 1, n, n + 1):
        for i in range(len(words) - k + 1) if k > 0 else ():
            s = src[words[i][0]:words[i + k - 1][1]]
            sm = SequenceMatcher(None, fold(s), want, autojunk=False)
            if sm.real_quick_ratio() > best[0] and sm.quick_ratio() > best[0] and sm.ratio() > best[0]:
                best = (sm.ratio(), s)
    return best[1].strip(" .,;:|") if best[0] >= least else None


def parts(src: str, quote: str) -> str | None:
    sf = fold(src)
    good = [q.strip() for q in re.split(r"\s*(?:\||\.\.\.|…)\s*", quote) if len(fold(q)) >= 12 and fold(q) in sf]
    if good:
        return " | ".join(dict.fromkeys(good))[:600]
    m = SequenceMatcher(None, src, quote, autojunk=False).find_longest_match(0, len(src), 0, len(quote))
    a, b = m.a, m.a + m.size
    while a < b and a > 0 and src[a - 1].isalnum() and src[a].isalnum():
        a += 1
    while b > a and b < len(src) and src[b].isalnum() and src[b - 1].isalnum():
        b -= 1
    return src[a:b].strip(" .,;:|") if b - a >= 40 else None


def fix(x: dict, rec: dict, vol: dict) -> list[str]:
    notes, src, sf = [], rec["text"], fold(rec["text"])
    linked = {e.get("depends_on_event_id") for e in x["events"]}
    for e in [e for e in x["events"] if not e["evidence"].strip() and re.search("placeholder", e["description_en"], re.I)]:
        if e["event_id"] not in linked and len(x["events"]) > 1:
            x["events"].remove(e)
            for t in x["dates"]:
                t["refers_to_event_ids"] = [i for i in t["refers_to_event_ids"] if i != e["event_id"]]
            notes.append(f"{e['event_id']} removed: an empty placeholder, not an event")
    for e in x["events"]:  # 'bir mikdâr akçe', 'adedi nâma‘lûm bir kabza fülûs': a sum that is not stated is no amount of 0
        for a in [a for a in e["amounts"] if a["value"] == 0 and (not a["value_text"].strip() or UNSTATED.search(a["value_text"]))]:
            e["amounts"].remove(a)
            notes.append(f"{e['event_id']} amount '{a['value_text']}' removed: the sum is not stated")
    for q in validate(x, rec, vol)[0]:
        if q["level"] != "error":
            continue
        key = q["path"].split(".")[-1]
        if q["code"] == "amount_text_not_in_source" and (m := re.match(r"events\.(\w+)\.amounts\[(\d+)\]", q["path"])):
            a = next(e for e in x["events"] if e["event_id"] == m[1])["amounts"][int(m[2])]
            bare = re.sub(r"\s+(?:akçe|guruş)$", "", a["value_text"])  # '312710 akçe' where the source has only the figure
            new = bare if bare != a["value_text"] and fold(bare) in sf else nearest(src, a["value_text"], .85)
            words = turkish_words_to_int(new) if new else None
            if words is not None and words != a["value"]:  # a passage about another sum
                continue
            if new and re.findall(r"\d", new) == re.findall(r"\d", a["value_text"].replace("O", "0")):
                notes.append(f"{m[1]} amount {m[2]} wording quoted from the source: '{new}' (was '{a['value_text']}')")
                a["value_text"] = new
        elif q["code"] == "amount_value_mismatch" and (m := re.match(r"events\.(\w+)\.amounts\[(\d+)\]", q["path"])):
            a = next(e for e in x["events"] if e["event_id"] == m[1])["amounts"][int(m[2])]
            rate = re.search(r"\b(yüzde|binde)\b", a["value_text"])
            n = turkish_words_to_int(a["value_text"])
            if rate and n and 0 < a["value"] < 1 and abs(a["value"] * (100 if rate[1] == "yüzde" else 1000) - n) < 1e-6:
                a["value"] = float(n)  # as in all other registers: '15 per thousand' is 15, not 0.015
                notes.append(f"{m[1]} amount {m[2]}: rate '{a['value_text']}' given as {n} per {'hundred' if rate[1] == 'yüzde' else 'thousand'}")
        elif q["code"] == "event_evidence_not_in_source":
            e = next((e for e in x["events"] if e["event_id"] == q["path"].split(".")[1]), None)
            new = e and parts(src, e["evidence"])
            if new and new != e["evidence"]:
                e["evidence"] = new
                notes.append(f"{e['event_id']} evidence reduced to the part that is in the source")
        elif q["code"] in ("person_name_not_in_source", "place_name_not_in_source"):
            o = next((o for o in x["persons"] + x["places"] if key in (o.get("person_id"), o.get("place_id"))), None)
            city = o and re.fullmatch(r"(?i)(?:mahmiye|mahr[ûu]se|mahm[ûu]se|med[îi]ne)-i (\S+)", o["name_original"])
            if city:  # 'mahmiye-i Galata' for 'mahrûse-i Galata': two epithets of a city that are easily confused
                m = re.search(rf"(?i)\b(?:mahmiye|mahr[ûu]se|med[îi]ne)-i {re.escape(city[1])}", src)
                if m:
                    notes.append(f"{key} name quoted from the source: '{m[0]}' (was '{o['name_original']}')")
                    o["name_original"] = m[0]
                    continue
            new = o and len(o["name_original"]) > 4 and nearest(src, o["name_original"], .88)
            if new and len(new.split()) == len(o["name_original"].split()):
                notes.append(f"{key} name quoted from the source: '{new}' (was '{o['name_original']}')")
                o["name_original"] = new
        elif q["code"] == "date_expression_not_in_source":
            t = next((t for t in x["dates"] if t["date_id"] == key), None)
            if t and not (t["hijri_year"] or t["hijri_month"] or t["hijri_day"]) and not supported(t["expression"], sf):
                x["dates"].remove(t)
                for e in x["events"]:
                    e["date_ids"] = [i for i in e["date_ids"] if i != key]
                notes.append(f"date {key} removed: '{t['expression'][:60]}' is not in the source")
    return notes


def main(vols):
    from ottoman_ledger.cli import load_config, load_records, load_volumes, paths

    p = paths(load_config())
    V, n = load_volumes(p), 0
    for rec in load_records(p):
        f = D / f"{rec['record_id']}.json"
        if rec["volume_id"] not in vols or not f.exists():
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if not d.get("extraction"):
            continue
        notes = fix(d["extraction"], rec, V[rec["volume_id"]])
        if notes:
            n += 1
            d["extraction"].setdefault("record_ambiguity_flags", []).extend(f"curation: {t}" for t in notes)
            f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            print(rec["record_id"], "; ".join(notes))
    print(n, "records changed")


if __name__ == "__main__":
    main(set(sys.argv[1:]))
