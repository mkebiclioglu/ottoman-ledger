"""Deterministic schema repair for extractions that failed validation only on enum values or
missing evidence (no API calls). Each change is logged as 'curation (schema repair): ...'.

The rules are in `ottoman_ledger.repair`; `extract` applies them itself, so this is only needed for older failed records.

Usage: python scripts/repair_schema.py <volume_id> ...   Idempotent (only touches failed records).
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger.extract import lenient_clean  # noqa: E402
from ottoman_ledger.llm import parse_json_text  # noqa: E402
from ottoman_ledger.repair import repair  # noqa: E402

D = ROOT / "work" / "extractions" / os.environ.get("LEDGER_MODEL", "hy4-flash")


def main(vols):
    for f in sorted(D.glob("*.json")):
        if f.name[:6] not in vols:
            continue
        d = json.loads(f.read_text())
        if d.get("status") == "ok" or not d.get("raw_output"):
            continue
        try:
            obj, _ = lenient_clean(parse_json_text(d["raw_output"]))
        except ValueError as e:
            print(d["record_id"], "NOT repaired: output is not parseable JSON:", str(e)[:80])
            continue
        parsed, notes = repair(obj)
        if parsed is None:
            print(d["record_id"], "NOT repaired:", notes[-1])
            continue
        parsed.setdefault("record_ambiguity_flags", [])
        parsed["record_ambiguity_flags"] += [f"curation (schema repair): {n}" for n in notes]
        d.update(status="ok", errors=[], extraction=parsed, raw_output=None,
                 schema_repairs=d.get("schema_repairs", []) + ["deterministic_schema_repair"])
        f.write_text(json.dumps(d, ensure_ascii=False))
        print(d["record_id"], "repaired:", "; ".join(notes))


if __name__ == "__main__":
    main(set(sys.argv[1:]))
