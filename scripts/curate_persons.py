"""Settle gender and status claims whose evidence is not in the source (no API calls). Idempotent.

Only persons that `validate` reports are touched. The source is searched around the person's name for the nearest word that
states the claim ('sagīr oğlu', 'kızları', 'bt.', 'müteveffâ' ...):
- found                      -> the evidence becomes that passage, copied from the source
- not found, or the nearest word says otherwise ('kebîr' for a claimed minor) -> the claim is removed
- values that are no status ('heir', 'deceased_spouse', 'minor_no' ...) -> removed

Each change is logged in record_ambiguity_flags as 'curation: ...'. Run after curate_generic.py and curate_manual.py.
Usage: python scripts/curate_persons.py <volume_id> ...
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger.validate import fold, validate  # noqa: E402

D = ROOT / "work" / "extractions" / os.environ.get("LEDGER_MODEL", "hy4-flash")
STATUS = {"muslim", "zimmi", "christian", "jewish", "armenian", "greek_orthodox", "catholic", "foreign_mustemen", "convert", "slave",
          "freed_slave", "askeri", "reaya", "seyyid", "minor", "deceased", "gypsy_kibti"}
FEMALE = r"\bbt\.|\bbint[ei]?\b|\bk[ıi]z(?:[ıi]|lar[ıi]|kar)\w*|\bk[ıi]z kar[ıi]nda\w*|\bh[âa]t[uû]n\w*|\bsag[īi]re\w*|\bkeb[îi]re\w*|\bzevce\w*|\bv[âa]lide\w*|\bummuh\w*|\bnasr[âa]niye\w*|\bzimmiye\w*|\bc[âa]riye\w*|\bbikr\w*"
MALE = r"\bb\.|\bv\.|\bibn\w*|\bveled\w*|\bo[ğg](?:lu|lan|ullar)\w*|\bsag[īi]r\b|\bkeb[îi]r\b|\bs[âa]bb\w*"
MARK = {
    "minor": (r"\bsag[īi]r\w*|\bs[ıi]g[āa]r\w*", r"\bkeb[îi]r\w*|\bb[âa]li[ğg]\w*"),
    "deceased": (r"\bm[üu]teveff[âa]\w*|\bmerh[ûu]m\w*|\bfevt\b|\bvef[âa]t\w*|\bh[âa]lik\w*", None),
    "slave": (r"\bc[âa]riye\w*|\bmeml[ûu]k\w*|\brıkk\w*|\babd-i\b|\bgul[âa]m\w*", None),
    "freed_slave": (r"\bmu[‘’']?t[ae]k\w*|\b[âa]z[âa]d\w*|\b[ıi]t[âa]k\w*|\bat[îi]k\w*", None),
    "seyyid": (r"\bseyyid\w*|\bşer[îi]fe?\b", None),
    "zimmi": (r"\bzimm\w*", None), "christian": (r"\bnasr[âa]n\w*", None), "jewish": (r"\byah[ûu]d\w*", None),
    "muslim": (r"\bm[üu]sl[iü]m\w*|\bm[üu]sel?m[âa]n\w*", None), "armenian": (r"\bermeni\w*", None),
    "convert": (r"\bm[üu]hted[îi]\w*", None), "askeri": (r"\bbeşe\w*|\bsip[âa]h[îi]\w*|\byeniçeri\w*|\bçavuş\w*|\bcebeci\w*|\btopçu\w*", None),
    "gypsy_kibti": (r"\bk[ıi]bt[îi]\w*", None), "foreign_mustemen": (r"\bm[üu]ste[’‘']?min\w*", None),
}
BEFORE, AFTER = 80, 45


def passage(src: str, name: str, yes: str, no: str | None):
    """(verdict, quote): the marker nearest to any mention of the name, and the passage from it to the name."""
    first = re.split(r"\s+(?:b\.|bt\.|v\.|bint[ei]?|ibney?|ibn[iü]?|nâm)\s", name.strip())[0].strip(" ?()[]<>")
    best = None
    for m in re.finditer(re.escape(first), src) if len(first) > 2 else ():
        a, b = max(0, m.start() - BEFORE), min(len(src), m.end() + AFTER)
        for verdict, rx in ((True, yes), (False, no)):
            for k in re.finditer(rx, src[a:b], re.I) if rx else ():
                s, e = a + k.start(), a + k.end()
                if e <= m.start() and re.fullmatch(r"(?:b|bt|v)\.|bint[ei]?|ibney?|ibn[iü]?|veled\w*", k.group(0), re.I):
                    continue  # 'b. X' before a name makes X the father of the person named earlier
                between = src[e:m.start()] if e <= m.start() else src[m.end():s] if s >= m.end() else ""
                dist = len(between) + (0 if e <= m.start() or s < m.end() else 15)  # words before a name usually belong to it
                # after a name only what follows at once belongs to it ('X bt. Y', 'X nâm sagīr'); the rest is about others
                if s >= m.end() and not re.fullmatch(r"[\s’‘']*(?:(?:nâm|nân|gāibe?|dahi|mezbûre?|Çelebi|Efendi|Ağa|Bey)\s+)*", between):
                    continue
                if best is None or dist < best[0]:
                    best = (dist, verdict, " ".join(src[min(s, m.start()):max(e, m.end())].split()))
    return (best[1], best[2]) if best else (None, None)


def fix(x: dict, rec: dict, vol: dict) -> list[str]:
    notes, by = [], {p["person_id"]: p for p in x["persons"]}
    for q in validate(x, rec, vol)[0]:
        if q["level"] != "error" or q["code"] not in ("gender_without_source_evidence", "status_without_source_evidence"):
            continue
        p = by.get(q["path"].split(".")[-1])
        if not p:
            continue
        name = p["name_original"]
        if q["code"].startswith("gender"):
            female = p["gender_explicit"] == "female"
            ok, quote = passage(rec["text"], name, FEMALE if female else MALE, MALE if female else FEMALE)
            if ok:
                p["gender_evidence"] = quote
                notes.append(f"{p['person_id']} gender evidence quoted again from the source: '{quote}'")
            else:
                notes.append(f"{p['person_id']} gender '{p['gender_explicit']}' removed (not stated next to the name)")
                p["gender_explicit"] = p["gender_evidence"] = None
        else:
            keep, quotes = [], []
            for v in p["religion_or_status_explicit"]:
                yes, no = MARK.get(v, (None, None))
                ok, quote = passage(rec["text"], name, yes, no) if yes and v in STATUS else (None, None)
                if ok:
                    keep.append(v)
                    quotes.append(quote)
                else:
                    notes.append(f"{p['person_id']} status '{v}' removed (" + ("not stated next to the name)" if v in STATUS else "not a status)"))
            p["religion_or_status_explicit"], p["status_evidence"] = keep, " | ".join(dict.fromkeys(quotes)) or None
            if keep:
                notes.append(f"{p['person_id']} status evidence quoted again from the source: '{p['status_evidence']}'")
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
