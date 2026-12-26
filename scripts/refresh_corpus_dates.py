"""Re-run the deterministic date parser over work/corpus/records.jsonl (no PDF re-segmentation, no API).

Use after changing ottoman_ledger/dates.py; record ids and texts are untouched. Prints how many
registration dates changed."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger import dates as D  # noqa: E402

C = ROOT / "work" / "corpus"


def main():
    lines = lambda f: [ln for ln in (C / f).read_text(encoding="utf-8").split("\n") if ln.strip()]  # not splitlines: U+2028 in texts
    vols = {v["volume_id"]: v for v in map(json.loads, lines("volumes.jsonl"))}
    out, changed = [], 0
    for line in lines("records.jsonl"):
        r = json.loads(line)
        v = vols[r["volume_id"]]
        vy = (v["hijri_start"], v["hijri_end"]) if v.get("hijri_start") else None
        reg = D.registration_date(r["text"], vy)
        new = reg.to_dict() if reg else None
        old = r.get("registration_date_deterministic")
        if (old or {}).get("gregorian_start") != (new or {}).get("gregorian_start"):
            changed += 1
        r["registration_date_deterministic"] = new
        r["all_date_expressions_deterministic"] = [x.to_dict() for x in D.find_dates(r["text"], vy)]
        out.append(json.dumps(r, ensure_ascii=False))
    tmp = C / "records.jsonl.tmp"  # replaced in one step: other scripts may be reading the file
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    tmp.replace(C / "records.jsonl")
    print(f"records: {len(out)}, registration dates changed: {changed}")


if __name__ == "__main__":
    main()
