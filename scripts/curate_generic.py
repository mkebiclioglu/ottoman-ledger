"""Deterministic structural clean-up of extractions (no API calls). Idempotent.

- the volume's own court listed as a place although its name is not in the record -> place removed
  (the court is already given by the provenance columns)
- places whose name has no letters ('(°)', the edition's mark for a missing name) -> removed
- references to persons / places / dates / amounts that do not exist in the record -> reference removed
- gold coins (altın, filori, sultânî ...) normalised as 'foreign_silver_coin' -> 'gold_coin'
- a currency word naming exactly one currency (kuruş, akçe ...) normalised as 'other' -> that currency

Each change is logged in record_ambiguity_flags as 'curation (structural): ...'.
Usage: python scripts/curate_generic.py <volume_id> ...
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger.validate import CURRENCY_MAP, fold, supported  # noqa: E402

D = ROOT / "work" / "extractions" / os.environ.get("LEDGER_MODEL", "hy4-flash")


def clean(x: dict, rec: dict, court_name: str) -> list[str]:
    notes = []
    sf = fold(rec["text"])
    # court as place
    court_f = {fold(court_name), fold(court_name.replace(" Mahkemesi", "")) + "mahkemesi"}
    for pl in list(x.get("places", [])):
        if fold(pl["name_original"]) in court_f and not supported(pl["name_original"], sf):
            x["places"].remove(pl)
            notes.append(f"removed place {pl['place_id']} '{pl['name_original']}' (the court itself, not named in the record)")
    for pl in list(x.get("places", [])):
        if not re.search(r"[^\W\d_]", pl.get("name_original") or ""):
            x["places"].remove(pl)
            notes.append(f"removed place {pl['place_id']} '{pl['name_original']}' (no name, only an editorial mark)")
    persons = {p["person_id"] for p in x.get("persons", [])}
    places = {p["place_id"] for p in x.get("places", [])}
    for p in x.get("persons", []):
        if p.get("residence_place_id") and p["residence_place_id"] not in places:
            notes.append(f"removed dangling residence {p['residence_place_id']} of {p['person_id']}")
            p["residence_place_id"] = None
        for rel in p.get("relations", []):
            if rel.get("target_person_id") and rel["target_person_id"] not in persons:
                notes.append(f"removed dangling relation target {rel['target_person_id']} of {p['person_id']}")
                rel["target_person_id"] = None
    for pl in x.get("places", []):
        if pl.get("parent_place_id") and pl["parent_place_id"] not in places:
            notes.append(f"removed dangling parent place {pl['parent_place_id']} of {pl['place_id']}")
            pl["parent_place_id"] = None
    for e in x.get("events", []):
        keep = [pa for pa in e.get("participants", []) if pa["person_id"] in persons]
        for pa in e.get("participants", []):
            if pa["person_id"] not in persons:
                notes.append(f"removed dangling participant {pa['person_id']} from {e['event_id']}")
        e["participants"] = keep
        dates = {dd["date_id"] for dd in x.get("dates", [])}
        bad_d = [did for did in e.get("date_ids", []) if did not in dates]
        if bad_d:
            e["date_ids"] = [did for did in e["date_ids"] if did in dates]
            notes.append(f"removed dangling date refs {bad_d} from {e['event_id']}")
        bad = [pid for pid in e.get("place_ids", []) if pid not in places]
        if bad:
            e["place_ids"] = [pid for pid in e["place_ids"] if pid in places]
            notes.append(f"removed dangling place refs {bad} from {e['event_id']}")
        amts = e.get("amounts", [])
        for i, a in enumerate(amts):
            j = a.get("equivalent_to_index")
            if j is not None and not (0 <= j < len(amts)) or j == i:
                if j is not None:
                    notes.append(f"removed dangling amount ref {j} in {e['event_id']}.amounts[{i}]")
                    a["equivalent_to_index"] = None
            for k in ("payer_person_id", "payee_person_id"):
                if a.get(k) and a[k] not in persons:
                    notes.append(f"removed dangling {k} {a[k]} in {e['event_id']}.amounts[{i}]")
                    a[k] = None
            co = (a.get("currency_original") or "").lower()
            named = {n for rx, n in CURRENCY_MAP if re.search(rx, co)}
            if named == {"gold_coin"} and a.get("currency_normalized") == "foreign_silver_coin":
                a["currency_normalized"] = "gold_coin"
                notes.append(f"{e['event_id']}.amounts[{i}] '{co}' normalised as gold_coin (was foreign_silver_coin)")
            elif named == {"kurus", "para"} and a.get("currency_normalized") in ("other", "none"):
                # 'X guruş Y para' given by the model as a decimal number of guruş
                notes.append(f"{e['event_id']}.amounts[{i}] '{co}' normalised as kurus (was {a['currency_normalized']})")
                a["currency_normalized"] = "kurus"
            elif len(named) == 1 and a.get("currency_normalized") in ("other", "none") and not re.search(r"\blira", co):
                notes.append(f"{e['event_id']}.amounts[{i}] '{co}' normalised as {next(iter(named))} (was {a['currency_normalized']})")
                a["currency_normalized"] = next(iter(named))
        for asset in e.get("assets", []):
            vi = asset.get("value_amount_index")
            if vi is not None and not (0 <= vi < len(amts)):
                notes.append(f"removed dangling amount ref {vi} of an asset in {e['event_id']}")
                asset["value_amount_index"] = None
            if asset.get("owner_person_id") and asset["owner_person_id"] not in persons:
                notes.append(f"removed dangling asset owner {asset['owner_person_id']} in {e['event_id']}")
                asset["owner_person_id"] = None
        if e.get("depends_on_event_id") and e["depends_on_event_id"] not in {ev["event_id"] for ev in x["events"]}:
            notes.append(f"removed dangling event ref {e['depends_on_event_id']} in {e['event_id']}")
            e["depends_on_event_id"] = None
    return notes


def main(vols):
    vol_meta = {json.loads(l)["volume_id"]: json.loads(l) for l in open(ROOT / "work/corpus/volumes.jsonl", encoding="utf-8")}
    recs = {}
    for line in open(ROOT / "work/corpus/records.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["volume_id"] in vols:
            recs[r["record_id"]] = r
    total = 0
    for rid, rec in sorted(recs.items()):
        f = D / f"{rid}.json"
        if not f.exists():
            continue
        d = json.loads(f.read_text())
        if d.get("status") != "ok":
            continue
        notes = clean(d["extraction"], rec, vol_meta[rec["volume_id"]]["court_name"])
        if notes:
            d["extraction"].setdefault("record_ambiguity_flags", []).extend(f"curation (structural): {n}" for n in notes)
            if "structural_curation" not in d.setdefault("schema_repairs", []):
                d["schema_repairs"].append("structural_curation")
            f.write_text(json.dumps(d, ensure_ascii=False))
            total += len(notes)
    print(f"{total} structural fixes")


if __name__ == "__main__":
    main(set(sys.argv[1:]))
