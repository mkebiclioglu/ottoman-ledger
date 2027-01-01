"""Re-run the date parser over a released Parquet file, for machines without the cached extractions behind it.

Use after changing ottoman_ledger/dates.py. The quoted expressions and everything the model wrote stay as they are; only what the
parser derives from them changes: the components, ranges and precision of `registration_date` and `event_dates`, the flat date columns,
the warnings about dates the parser could not read, and the closing date the program wrote under a translation. A record without a
registration date gets the one the parser finds in the text. An editors' correction that stands after the quoted date is added to it.

Usage: python scripts/refresh_released_dates.py IN.parquet OUT.parquet
"""
import re
import sys
from collections import Counter
from functools import cache
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger import dates as D  # noqa: E402
from ottoman_ledger.build import SCHEMA, _flat_date, date_row  # noqa: E402
from ottoman_ledger.validate import status_from  # noqa: E402

KEY = ("hijri_year", "hijri_month", "hijri_day", "hijri_day_range_start", "precision")
FLAT = ["date_original_expression", "date_type", "hijri_year", "hijri_month", "hijri_day", "gregorian_date_start", "gregorian_date_end",
        "western_civil_date_start", "western_civil_date_end", "date_precision", "date_conversion_method", "date_uncertainty_days"]
READ = ["source_record_id", "volume_hijri_start", "volume_hijri_end", "registration_date", "event_dates",
        "validation_issues", "validation_status", *FLAT]


@cache
def parsed(expr: str, vy) -> dict:
    return D.parse_expression(expr, vy).to_dict()


def again(d: dict, vy) -> dict:
    """The stored date with the parser's present reading of its expression; the same object if that has not changed."""
    p = parsed(d["expression"] or "", vy)
    m = {"expression": d["expression"], "date_type": d["date_type"], "calendar": d["calendar"], "note": d["note"],
         **{f"hijri_{k}": d[f"model_hijri_{k}"] for k in ("year", "month", "day")}}
    new = date_row(d["date_id"], m, p)
    if [new[k] for k in KEY] == [d[k] for k in KEY]:
        return d
    old = (d["note"] or "").split("; ")
    new["note"] = "; ".join([x for x in old if x] + [x for x in p.get("notes") or [] if x not in old]) or None
    return new


def with_correction(d: dict, text: str) -> dict:
    """'Fî 2 Muharrem sene 1162' where the source goes on with '[1163]': the editors' correction belongs to the expression."""
    e = d["expression"] or ""
    i = text.find(e) if e else -1
    m = D.CORRECTED_YEAR.match(text, i + len(e)) if i >= 0 else None
    return {**d, "expression": e + m[0]} if m else d


def main(src: str, dst: str):
    table = pq.read_table(src)
    rows = table.select(READ).to_pylist()
    text = table["source_transcription"]  # read one at a time: long, and repeated in every row of a record
    seen, moved, count = {}, {}, Counter()
    for k, r in enumerate(rows):
        vy = (r["volume_hijri_start"], r["volume_hijri_end"]) if r["volume_hijri_start"] else None
        rid, reg = r["source_record_id"], r["registration_date"]
        if rid not in seen:
            new = again(with_correction(reg, text[k].as_py()), vy) if reg else None
            if reg is None:  # as in build.py: a date the model quoted is kept even if the parser cannot read it
                det = D.registration_date(text[k].as_py(), vy)
                if det:
                    new = date_row(None, None, det.to_dict())
                    new["note"] = ((new["note"] or "") + "; registration date from deterministic parser (not quoted by model)").strip("; ")
            elif new["hijri_year"] != reg["hijri_year"] and reg["hijri_year"]:
                moved[rid] = (re.compile(rf"(\n(?:Date|Tarih): [^\n]*\b){reg['hijri_year']}(?=\.)"), rf"\g<1>{new['hijri_year']}")
            seen[rid] = new
            if new is not reg:
                count["gained" if not reg or reg["precision"] == "unresolved" else "changed"] += 1
        dates = [again(d, vy) for d in r["event_dates"] or []]
        first = dates[0] if dates else None
        if seen[rid] is not reg and seen[rid] != reg or any(a is not b for a, b in zip(dates, r["event_dates"] or [])):
            read = {d["date_id"] for d in [*dates, seen[rid] or {}] if d.get("precision") not in (None, "unresolved")}
            r["validation_issues"] = [i for i in r["validation_issues"] or []
                                      if not (i["code"] == "date_unparsed_model_only" and i["path"].removeprefix("dates.") in read)]
            if r["validation_status"] != "not_validated":
                r["validation_status"] = status_from(r["validation_issues"])
            r["registration_date"], r["event_dates"] = seen[rid], dates if r["event_dates"] is not None else None
            r.update(dict.fromkeys(FLAT))
            _flat_date(r, first or seen[rid])
            count["rows"] += 1
    for c in ["registration_date", "event_dates", "validation_issues", "validation_status", *FLAT]:
        i = table.schema.get_field_index(c)
        table = table.set_column(i, SCHEMA.field(c), pa.array([r[c] for r in rows], type=SCHEMA.field(c).type))
    for c in ("translation_tr", "translation_en"):  # the closing date that the program itself wrote under the translation
        i = table.schema.get_field_index(c)
        new = [moved[r["source_record_id"]][0].sub(moved[r["source_record_id"]][1], t) if t and r["source_record_id"] in moved else t
               for r, t in zip(rows, table[c].to_pylist())]
        table = table.set_column(i, SCHEMA.field(c), pa.array(new, type=SCHEMA.field(c).type))
    print("year changed:", *sorted(moved))
    pq.write_table(table.cast(SCHEMA), dst, compression="zstd", row_group_size=20000)
    print(dict(count), "records:", len(seen))


if __name__ == "__main__":
    main(*sys.argv[1:])
