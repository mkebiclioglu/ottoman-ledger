"""Hand corrections to Hy4 Flash extractions for ist147 (no API calls). Idempotent.
Run after scripts/fix_ist147_failures.py and scripts/curate_auto.py ist147."""
import json
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "work" / "extractions" / "hy4-flash"


def main():
    f = D / "ist147-00019.json"
    d = json.loads(f.read_text())
    x = d["extraction"]
    for e in x["events"]:
        for a in e.get("amounts", []):
            if a["value"] == 11616.0:
                a["value"] = 11600.45
                x["record_ambiguity_flags"].append(
                    f"curation: {e['event_id']} amount 11616 -> 11600.45 forint ('on bir bin altı yüz forint "
                    "yirmi yedi kırisiye': 27 kreuzer = 0.45 forint)")
    if "manual_curation" not in d["schema_repairs"]:
        d["schema_repairs"].append("manual_curation")
    f.write_text(json.dumps(d, ensure_ascii=False))


if __name__ == "__main__":
    main()
