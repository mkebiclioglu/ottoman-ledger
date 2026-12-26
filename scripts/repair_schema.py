"""Deterministic schema repair for extractions that failed validation only on enum values or
missing evidence (no API calls). Each change is logged as 'curation (schema repair): ...'.

- invalid secondary category      -> dropped
- malformed list item (a text fragment where an object belongs) -> dropped
- invalid event status            -> nearest valid status (STATUS_MAP) or 'other'
- invalid place type              -> 'other'
- missing event evidence          -> empty string, flagged on the event
- invalid primary category        -> first valid secondary category, else 'other'
- null list field                 -> empty list
- invalid gender (e.g. '')        -> null
- non-numeric amount ref ('')    -> null; invalid payment status -> 'not_stated'
- non-numeric Hijri day/month/year ('') -> null
- missing event confidence        -> mean of the record's other events
- event confidence above 1 (percent or 0-10 scale) -> 0-1
- invalid asset type              -> 'other'
- invalid payment frequency / ownership status -> 'unknown'; invalid amount kind -> 'other'

Usage: python scripts/repair_schema.py <volume_id> ...   Idempotent (only touches failed records).
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pydantic import ValidationError  # noqa: E402

from ottoman_ledger.extract import lenient_clean  # noqa: E402
from ottoman_ledger.llm import parse_json_text  # noqa: E402
from ottoman_ledger.schema import RecordExtraction  # noqa: E402

D = ROOT / "work" / "extractions" / os.environ.get("LEDGER_MODEL", "hy4-flash")
STATUS_MAP = {"official_report": "inspection_report", "report": "inspection_report", "documentary": "reported_past_event",
              "order": "court_order", "claim": "allegation", "agreement": "settlement"}

FALLBACK = {"asset_type": "other", "payment_frequency": "unknown", "ownership_status": "unknown", "amount_kind": "other",
            "payment_status": "not_stated"}


def get(obj, loc):
    for p in loc:
        obj = obj[p]
    return obj


def repair(obj: dict) -> tuple[dict | None, list[str]]:
    notes = []
    for _ in range(50):
        try:
            return RecordExtraction.model_validate(obj).model_dump(mode="json"), notes
        except ValidationError as e:
            er = e.errors()[0]
            loc = list(er["loc"])
            *parent, last = loc
            holder = get(obj, parent)
            where = ".".join(map(str, loc))
            if isinstance(holder, list) and er["type"] == "model_type":
                notes.append(f"dropped malformed item at {where} (a fragment of text, not an object)")
                del holder[last]
            elif "secondary_categories" in loc and isinstance(last, int):
                notes.append(f"dropped invalid secondary category '{holder[last]}' at {where}")
                del holder[last]
            elif last == "category" and "events" in loc:
                sec = holder.get("secondary_categories") or []
                new = sec[0] if sec else "other"
                notes.append(f"{where} '{holder[last]}' (not in schema) -> '{new}'")
                holder[last] = new
                if sec:
                    holder["secondary_categories"] = sec[1:]
            elif isinstance(holder, dict) and holder.get(last, 0) is None and er["type"] == "list_type":
                holder[last] = []
                notes.append(f"{where} null -> []")
            elif last == "status":
                new = STATUS_MAP.get(holder[last], "other")
                notes.append(f"{where} '{holder[last]}' (not in schema) -> '{new}'")
                holder[last] = new
            elif last in ("hijri_day", "hijri_month", "hijri_year") and er["type"] == "int_parsing":
                notes.append(f"{where} '{holder[last]}' (not a number) -> null")
                holder[last] = None
            elif last == "value_amount_index" and er["type"] == "int_parsing":
                notes.append(f"{where} '{holder[last]}' (not an index) -> null")
                holder[last] = None
            elif er["type"] == "list_type" and isinstance(holder.get(last), str):
                holder[last] = [holder[last]] if holder[last].strip() else []
                notes.append(f"{where} single string -> list")
            elif last == "equivalent_to_index" and er["type"] == "int_parsing":
                notes.append(f"{where} '{holder[last]}' (not an index) -> null")
                holder[last] = None
            elif last == "model_confidence" and er["type"] == "missing" and "events" in loc:
                others = [ev.get("model_confidence") for ev in obj.get("events", []) if isinstance(ev, dict) and isinstance(ev.get("model_confidence"), (int, float))]
                holder[last] = round(sum(others) / len(others), 2) if others else 0.5
                notes.append(f"{where} missing -> {holder[last]} (mean of the record's other events)")
            elif last == "model_confidence" and er["type"] == "less_than_equal" and 1 < holder[last] <= 100:
                new = holder[last] / (100 if holder[last] > 10 else 10) if holder[last] >= 2 else 1.0
                notes.append(f"{where} {holder[last]} -> {new} (written on another scale)")
                holder[last] = new
            elif last == "gender_explicit" and er["type"] == "literal_error":
                notes.append(f"{where} '{holder[last]}' (not in schema) -> null")
                holder[last] = None
            elif last in FALLBACK and er["type"] == "literal_error":
                new = FALLBACK[last]
                notes.append(f"{where} '{holder[last]}' (not in schema) -> '{new}'")
                holder[last] = new
            elif last == "place_type":
                notes.append(f"{where} '{holder[last]}' (not in schema) -> 'other'")
                holder[last] = "other"
            elif last == "evidence" and er["type"] == "missing":
                holder["evidence"] = ""
                if loc[0] == "events":
                    holder.setdefault("ambiguity_flags", []).append("curation: model gave no evidence quote for this event")
                notes.append(f"{where} missing; left empty")
            elif er["type"] == "extra_forbidden":
                notes.append(f"{where} (not in schema) removed")
                del holder[last]
            elif last == "description" and "assets" in loc and er["type"] == "missing":
                holder["description"] = holder.get("description_original") or ""
                notes.append(f"{where} missing; filled from description_original")
            elif last == "subcategory" and er["type"] == "missing":
                holder["subcategory"] = ""
                notes.append(f"{where} missing; left empty")
            elif last == "asset_type" and er["type"] == "missing":
                holder["asset_type"] = "other"
                notes.append(f"{where} missing; set to 'other'")
            else:
                return None, notes + [f"unrepairable: {where}: {er['msg']}"]
    return None, notes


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
