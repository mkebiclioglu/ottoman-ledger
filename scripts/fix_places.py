"""Take wrong coordinates out of a released file, for registers whose raw answers are not on this machine.

A location goes when the gazetteer entry behind it has since been reviewed and rejected, or when the record itself puts the
quarter or building in a city other than Istanbul. Nothing else in the file changes.

    python scripts/fix_places.py <released.parquet> <out.parquet>
"""
from __future__ import annotations

import sys

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from ottoman_ledger.build import _flat_place
from ottoman_ledger.geocode import Gazetteer, in_istanbul, in_other_city

FLAT = ["historical_location_name", "modern_location_name", "neighborhood", "village", "district", "city", "modern_country",
        "latitude", "longitude", "geographic_precision", "geocoding_source", "located_place_name"]


def wrong(p: dict, text: str, court: str, gaz: Gazetteer) -> bool:
    if p["latitude"] is None:
        return False
    e = gaz.data.get(gaz.key(p["name_original"], p["place_type"], court)) or {}
    if e.get("rule") == "reviewed_no_reliable_match":
        return True
    return in_istanbul(p["latitude"], p["longitude"]) and in_other_city(text, p["name_original"], p["place_type"])


def main(src: str, dst: str) -> None:
    t = pq.read_table(src)
    gaz = Gazetteer.load()
    cols = {c: t[c].to_pylist() for c in ["places", *FLAT]}
    texts, courts, ids = (t[c].to_pylist() for c in ("source_transcription", "court_code", "source_record_id"))
    changed: dict[str, set] = {}
    for i, places in enumerate(cols["places"]):
        bad = [p for p in places or [] if wrong(p, texts[i], courts[i], gaz)]
        if not bad:
            continue
        row: dict = {}
        _flat_place(row, places)
        differs = [c for c in FLAT if row[c] != cols[c][i]]
        if differs:
            raise SystemExit(f"{ids[i]}: the flat columns {differs} do not follow from its places; nothing written")
        for p in bad:
            changed.setdefault(ids[i], set()).add(f"{p['name_original']} ({p['place_type']}) was {p['modern_name']}")
            p.update(latitude=None, longitude=None, modern_name=None, modern_country=None, geographic_precision="unlocated", geocoding_source=None)
        _flat_place(row, places)
        for c in FLAT:
            cols[c][i] = row[c]
    for c, values in cols.items():
        t = t.set_column(t.schema.get_field_index(c), t.schema.field(c), pa.chunked_array([pa.array(values, type=t.schema.field(c).type)]))
    pq.write_table(t, dst, compression="zstd", row_group_size=20000)
    for rid in sorted(changed):
        print(rid, "; ".join(sorted(changed[rid])))
    print(len(changed), "records changed;", t.num_rows, "rows,", pc.count_distinct(t["source_record_id"]).as_py(), "records")


if __name__ == "__main__":
    main(*sys.argv[1:3])
