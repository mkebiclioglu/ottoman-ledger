"""Repair an extraction that is valid JSON but breaks the schema in a few fields.

Two steps, both far cheaper than asking for the whole record again (the answer is about 95% of a record's cost):

1. `patch_request` / `apply_patch`: the model is shown the transcription and only the faulty fields, and returns only their
   values. The rest of the first answer is untouched.
2. `repair`: deterministic rules for whatever is still wrong. Each change is logged as 'curation (schema repair): ...'.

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
"""

from __future__ import annotations

import json

from pydantic import ValidationError

from .schema import RecordExtraction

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


PATCH_SYSTEM = (
    "You correct single fields in structured data extracted from the transcription of an Ottoman court record. You get the "
    "transcription and a list of faulty fields: the path, the problem, the current value and the object the field belongs to. "
    "Give the right value for each field and nothing else. `evidence` is a short passage copied character for character from the "
    "transcription that supports the object. Where values are listed, pick the closest one. If the text gives no answer, use null. "
    'Return JSON only: {"<path>": <value>, ...}'
)
MAX_PATCH = 40


def _key(loc) -> str:
    return ".".join(map(str, loc))


def patch_request(obj: dict, text: str) -> str | None:
    """The question for the faulty fields of `obj`, or None when there are none (or too many for a patch to make sense)."""
    try:
        RecordExtraction.model_validate(obj)
        return None
    except ValidationError as e:
        errors = e.errors()
    if len(errors) > MAX_PATCH:
        return None
    items = []
    for er in errors:
        loc = er["loc"]
        holder = get(obj, loc[:-1])
        owner = holder if isinstance(holder, dict) else get(obj, loc[:-2])
        if isinstance(owner, dict):  # its own simple fields are enough to recognise it
            owner = {k: v for k, v in owner.items() if not isinstance(v, (dict, list))}
        items.append({"path": _key(loc), "problem": er["msg"], "current": None if er["type"] == "missing" else er["input"], "object": owner})
    return "TRANSCRIPTION:\n" + text + "\n\nFAULTY FIELDS:\n" + "\n".join(json.dumps(i, ensure_ascii=False) for i in items)


def apply_patch(obj: dict, patch: dict) -> tuple[dict, list[str]]:
    """Put the answered values in place, only where the schema had found a fault. Null answers are left to `repair`."""
    try:
        RecordExtraction.model_validate(obj)
        return obj, []
    except ValidationError as e:
        faulty = {_key(er["loc"]): er["loc"] for er in e.errors()}
    obj, done = json.loads(json.dumps(obj)), []
    for path, value in patch.items():
        if path in faulty and value is not None:
            get(obj, faulty[path][:-1])[faulty[path][-1]] = value
            done.append(path)
    return obj, done
