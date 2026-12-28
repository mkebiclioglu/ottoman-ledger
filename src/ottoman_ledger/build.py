"""Stage 3: validated extractions -> one denormalized, strongly typed Parquet file.

One row = one atomic event. Rows of the same court record share `source_record_id`.
Every source record yields at least one row; records whose extraction failed (or that were not
processed) get a single row with event_type = "unextracted" so coverage can be audited.
Amounts live only inside the event they belong to, so summing amounts over rows never double
counts a transaction (filter amount_kind to avoid adding totals to item values).
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from . import dates as D
from .geocode import Gazetteer, in_istanbul, in_other_city
from .pdftext import EXTRACTOR_VERSION
from .validate import status_from, validate

PIPELINE_VERSION = "0.1.0"
ARCHIVE = "İstanbul Müftülüğü Şer‘iyye Sicilleri Arşivi"

DATE_STRUCT = pa.struct([
    ("date_id", pa.string()), ("expression", pa.string()), ("date_type", pa.string()), ("calendar", pa.string()),
    ("hijri_year", pa.int32()), ("hijri_month", pa.int32()), ("hijri_day", pa.int32()),
    ("hijri_day_range_start", pa.int32()), ("hijri_day_range_end", pa.int32()), ("qualifier", pa.string()),
    ("precision", pa.string()), ("gregorian_start", pa.date32()), ("gregorian_end", pa.date32()),
    ("julian_start", pa.string()), ("julian_end", pa.string()),
    ("western_civil_start", pa.string()), ("western_civil_end", pa.string()),
    ("uncertainty_days", pa.int32()), ("year_inferred_from_volume", pa.bool_()),
    ("conversion_method", pa.string()), ("model_hijri_year", pa.int32()), ("model_hijri_month", pa.int32()),
    ("model_hijri_day", pa.int32()), ("parser_model_agree", pa.bool_()), ("note", pa.string()),
])
RELATION_STRUCT = pa.struct([("relation", pa.string()), ("target_person_id", pa.string()), ("target_name", pa.string())])
PERSON_STRUCT = pa.struct([
    ("person_id", pa.string()), ("role", pa.string()), ("name_original", pa.string()), ("name_normalized", pa.string()),
    ("given_name", pa.string()), ("patronym", pa.string()), ("titles", pa.list_(pa.string())),
    ("occupations", pa.list_(pa.string())), ("occupations_en", pa.list_(pa.string())),
    ("gender_explicit", pa.string()), ("gender_evidence", pa.string()),
    ("religion_or_status_explicit", pa.list_(pa.string())), ("status_evidence", pa.string()),
    ("origin_explicit", pa.string()), ("residence_place", pa.string()), ("relations", pa.list_(RELATION_STRUCT)),
    ("is_court_official", pa.bool_()),
])
AMOUNT_STRUCT = pa.struct([
    ("amount_index", pa.int32()), ("value", pa.float64()), ("value_text", pa.string()),
    ("currency_original", pa.string()), ("currency_normalized", pa.string()), ("amount_kind", pa.string()),
    ("payment_purpose", pa.string()), ("payment_frequency", pa.string()), ("payment_status", pa.string()),
    ("payer_person_id", pa.string()), ("payee_person_id", pa.string()), ("equivalent_to_index", pa.int32()),
    ("evidence", pa.string()),
])
ASSET_STRUCT = pa.struct([
    ("asset_type", pa.string()), ("description", pa.string()), ("description_original", pa.string()),
    ("quantity", pa.float64()), ("unit_original", pa.string()), ("property_characteristics", pa.list_(pa.string())),
    ("ownership_status", pa.string()), ("owner_person_id", pa.string()), ("location_place", pa.string()),
    ("value_amount_index", pa.int32()), ("evidence", pa.string()),
])
PLACE_STRUCT = pa.struct([
    ("place_id", pa.string()), ("name_original", pa.string()), ("place_type", pa.string()),
    ("parent_name", pa.string()), ("modern_name", pa.string()), ("modern_country", pa.string()),
    ("latitude", pa.float64()), ("longitude", pa.float64()), ("geographic_precision", pa.string()),
    ("geocoding_source", pa.string()), ("evidence", pa.string()),
])
ISSUE_STRUCT = pa.struct([("level", pa.string()), ("code", pa.string()), ("path", pa.string()), ("detail", pa.string())])
KV_STRUCT = pa.struct([("key", pa.string()), ("value", pa.string())])

SCHEMA = pa.schema([
    # identification & provenance
    ("event_id", pa.string()), ("source_record_id", pa.string()), ("event_index", pa.int32()),
    ("n_events_in_record", pa.int32()), ("volume_id", pa.string()), ("volume_number", pa.int32()),
    ("court_code", pa.string()), ("court_name", pa.string()), ("court_location", pa.string()),
    ("record_number", pa.int32()), ("record_sequence_in_volume", pa.int32()),
    ("printed_page_start", pa.int32()), ("printed_page_end", pa.int32()),
    ("pdf_page_start", pa.int32()), ("pdf_page_end", pa.int32()),
    ("folio_reference", pa.string()), ("folios", pa.list_(pa.string())), ("manuscript_reference", pa.string()),
    ("source_filename", pa.string()), ("source_url", pa.string()), ("source_sha256", pa.string()),
    ("publication_series", pa.string()), ("subject_heading", pa.string()), ("index_heading", pa.string()),
    ("record_language_note", pa.string()), ("record_cancelled_in_manuscript", pa.bool_()),
    ("record_flags", pa.list_(pa.string())), ("possible_duplicate_record_ids", pa.list_(pa.string())),
    ("document_type", pa.string()), ("source_language", pa.string()),
    ("supporting_passage", pa.string()),
    # temporal
    ("registration_date", DATE_STRUCT), ("event_dates", pa.list_(DATE_STRUCT)),
    ("date_original_expression", pa.string()), ("date_type", pa.string()),
    ("hijri_year", pa.int32()), ("hijri_month", pa.int32()), ("hijri_day", pa.int32()),
    ("gregorian_date_start", pa.date32()), ("gregorian_date_end", pa.date32()),
    ("western_civil_date_start", pa.string()), ("western_civil_date_end", pa.string()),
    ("date_precision", pa.string()), ("date_conversion_method", pa.string()), ("date_uncertainty_days", pa.int32()),
    ("volume_hijri_start", pa.int32()), ("volume_hijri_end", pa.int32()),
    ("volume_gregorian_start", pa.int32()), ("volume_gregorian_end", pa.int32()),
    # geography
    ("places", pa.list_(PLACE_STRUCT)), ("historical_location_name", pa.string()), ("modern_location_name", pa.string()),
    ("neighborhood", pa.string()), ("village", pa.string()), ("district", pa.string()), ("city", pa.string()),
    ("modern_country", pa.string()), ("latitude", pa.float64()), ("longitude", pa.float64()),
    ("geographic_precision", pa.string()), ("geocoding_source", pa.string()), ("located_place_name", pa.string()),
    # event
    ("primary_category", pa.string()), ("secondary_categories", pa.list_(pa.string())), ("subcategory", pa.string()),
    ("event_type", pa.string()), ("event_status", pa.string()), ("claim_or_evidence_type", pa.string()),
    ("event_description_en", pa.string()), ("event_description_tr", pa.string()),
    ("depends_on_event_id", pa.string()), ("event_attributes", pa.list_(KV_STRUCT)),
    # participants
    ("participants", pa.list_(PERSON_STRUCT)), ("instrumental_witnesses", pa.list_(pa.string())),
    # economic
    ("amounts", pa.list_(AMOUNT_STRUCT)), ("assets", pa.list_(ASSET_STRUCT)),
    # text
    ("source_transcription", pa.string()), ("translation_tr", pa.string()), ("translation_en", pa.string()),
    ("record_summary_en", pa.string()), ("editor_footnotes", pa.list_(pa.string())),
    # data quality
    ("extraction_status", pa.string()), ("extraction_model", pa.string()), ("extraction_model_version", pa.string()),
    ("extraction_effort", pa.string()), ("extraction_prompt_version", pa.string()), ("extraction_timestamp", pa.timestamp("s", tz="UTC")),
    ("pipeline_version", pa.string()), ("validation_status", pa.string()), ("validation_issues", pa.list_(ISSUE_STRUCT)),
    ("ambiguity_flags", pa.list_(pa.string())), ("record_ambiguity_flags", pa.list_(pa.string())),
    ("missing_information", pa.list_(pa.string())), ("model_confidence", pa.float32()),
    ("human_review_status", pa.string()),
])


def _date(s: str | None):
    if not s:
        return None
    y, m, d = map(int, s.split("-"))
    if y < 1:
        return None
    return dt.date(y, m, d)


def date_row(did: str | None, mention: dict | None, parsed: dict | None) -> dict | None:
    if parsed is None and mention is None:
        return None
    p = parsed or {}
    m = mention or {}
    dr = p.get("day_range") or [None, None]
    agree = None
    if m and p.get("precision") not in (None, "unresolved"):
        agree = all(m.get(f"hijri_{k}") in (None, p.get(k)) for k in ("year", "month", "day"))
    return {
        "date_id": did, "expression": m.get("expression") or p.get("expression"), "date_type": m.get("date_type", "registration"),
        "calendar": p.get("calendar") if p.get("calendar") not in (None, "hijri") else m.get("calendar", "hijri"),
        "hijri_year": p.get("year"), "hijri_month": p.get("month"), "hijri_day": p.get("day"),
        "hijri_day_range_start": dr[0], "hijri_day_range_end": dr[1], "qualifier": p.get("qualifier"),
        "precision": p.get("precision", "unresolved"),
        "gregorian_start": _date(p.get("gregorian_start")), "gregorian_end": _date(p.get("gregorian_end")),
        "julian_start": p.get("julian_start"), "julian_end": p.get("julian_end"),
        "western_civil_start": p.get("western_civil_start"), "western_civil_end": p.get("western_civil_end"),
        "uncertainty_days": p.get("uncertainty_days"), "year_inferred_from_volume": p.get("year_inferred_from_volume", False),
        "conversion_method": p.get("method"),
        "model_hijri_year": m.get("hijri_year"), "model_hijri_month": m.get("hijri_month"), "model_hijri_day": m.get("hijri_day"),
        "parser_model_agree": agree, "note": "; ".join(filter(None, [m.get("note"), *(p.get("notes") or [])])) or None,
    }


def manuscript_ref(vol: dict, rec: dict) -> str:
    return f"{ARCHIVE}, {vol['court_name']} {vol['register_number']} Numaralı Sicil, vr. {rec['ref']}"


def build_rows(rec: dict, vol: dict, res: dict | None, gaz: Gazetteer | None, model_name: str,
               dups: dict[str, list[str]] | None = None) -> list[dict]:
    from .volumes import COURT_SEAT

    base = {
        "source_record_id": rec["record_id"], "volume_id": rec["volume_id"], "volume_number": vol["register_number"],
        "court_code": vol["court_code"], "court_name": vol["court_name"], "court_location": COURT_SEAT.get(vol["court_code"]),
        "record_number": rec["num"], "record_sequence_in_volume": rec["seq"],
        "printed_page_start": rec.get("printed_page_start"), "printed_page_end": rec.get("printed_page_end"),
        "pdf_page_start": rec["pdf_page_start"] + 1, "pdf_page_end": rec["pdf_page_end"] + 1,
        "folio_reference": rec["ref"], "folios": rec.get("folios") or [], "manuscript_reference": manuscript_ref(vol, rec),
        "source_filename": rec["source_filename"], "source_url": rec["source_url"], "source_sha256": rec["source_sha256"],
        "publication_series": vol["series"], "subject_heading": rec["heading"], "index_heading": rec.get("index_heading"),
        "record_language_note": rec.get("language_note"), "record_cancelled_in_manuscript": rec.get("cancelled", False),
        "record_flags": rec.get("flags") or [],
        "possible_duplicate_record_ids": (dups or {}).get(rec["record_id"], []),
        "volume_hijri_start": vol.get("hijri_start"), "volume_hijri_end": vol.get("hijri_end"),
        "volume_gregorian_start": vol.get("gregorian_start"), "volume_gregorian_end": vol.get("gregorian_end"),
        "source_transcription": rec["text"], "editor_footnotes": rec.get("editor_notes") or [],
        "pipeline_version": f"{PIPELINE_VERSION}+pdf{EXTRACTOR_VERSION}", "human_review_status": "not_reviewed",
        "extraction_model": model_name,
    }
    reg_det = rec.get("registration_date_deterministic")
    ext = (res or {}).get("extraction")
    if not ext:
        row = dict(base)
        row.update({
            "event_id": f"{rec['record_id']}-e0", "event_index": 0, "n_events_in_record": 0,
            "event_type": "unextracted", "extraction_status": (res or {}).get("status", "not_processed"),
            "registration_date": date_row(None, None, reg_det) if reg_det else None,
            "validation_status": "not_validated",
            "validation_issues": [{"level": "error", "code": "extraction_failed", "path": "", "detail": "; ".join((res or {}).get("errors", []))[:300]}] if res else [],
        })
        _flat_date(row, row["registration_date"])
        return [row]

    issues, derived = validate(ext, rec, vol)
    persons = {p["person_id"]: p for p in ext["persons"]}
    places = {p["place_id"]: p for p in ext["places"]}
    mentions = {d["date_id"]: d for d in ext["dates"]}
    date_rows = {did: date_row(did, mentions[did], derived["dates"].get(did)) for did in mentions}
    reg = next((date_rows[d] for d in mentions if mentions[d]["date_type"] == "registration"), None)
    if reg is None and reg_det:
        reg = date_row(None, None, reg_det)
        reg["note"] = ((reg.get("note") or "") + "; registration date from deterministic parser (not quoted by model)").strip("; ")
    place_rows = {pid: _place_row(pl, places, gaz, vol["court_code"], rec["text"]) for pid, pl in places.items()}
    ts = dt.datetime.fromisoformat(res["finished_at"]).replace(microsecond=0)
    events = ext["events"] or []
    rows = []
    rec_level_issues = [i for i in issues if not i["path"].startswith("events.")]
    for k, e in enumerate(events or [None]):
        row = dict(base)
        if e is None:
            row.update({"event_id": f"{rec['record_id']}-e0", "event_index": 0, "n_events_in_record": 0, "event_type": "no_event_extracted"})
            ev_issues = []
        else:
            ev_issues = [i for i in issues if i["path"].startswith(f"events.{e['event_id']}")]
            parts = []
            for pt in e["participants"]:
                p = persons.get(pt["person_id"])
                if not p:
                    continue
                parts.append({
                    "person_id": p["person_id"], "role": pt["role"], "name_original": p["name_original"],
                    "name_normalized": p["name_normalized"], "given_name": p.get("given_name"), "patronym": p.get("patronym"),
                    "titles": p["titles"], "occupations": p["occupations"], "occupations_en": p["occupations_en"],
                    "gender_explicit": p.get("gender_explicit"), "gender_evidence": p.get("gender_evidence"),
                    "religion_or_status_explicit": p["religion_or_status_explicit"], "status_evidence": p.get("status_evidence"),
                    "origin_explicit": p.get("origin_explicit"),
                    "residence_place": places.get(p.get("residence_place_id") or "", {}).get("name_original"),
                    "relations": [{"relation": r["relation"], "target_person_id": r.get("target_person_id"),
                                   "target_name": r.get("target_name") or persons.get(r.get("target_person_id") or "", {}).get("name_original")}
                                  for r in p["relations"]],
                    "is_court_official": p["is_court_official"],
                })
            ev_places = [place_rows[x] for x in e["place_ids"] if x in place_rows]
            ev_dates = [date_rows[x] for x in e["date_ids"] if x in date_rows]
            row.update({
                "event_id": f"{rec['record_id']}-{e['event_id']}", "event_index": k + 1, "n_events_in_record": len(events),
                "document_type": ext["document_type"], "source_language": ext["source_language"],
                "supporting_passage": e["evidence"], "event_dates": ev_dates, "places": ev_places,
                "primary_category": e["category"], "secondary_categories": e["secondary_categories"],
                "subcategory": e["subcategory"], "event_type": e["event_type"], "event_status": e["status"],
                "claim_or_evidence_type": e["evidence_type"], "event_description_en": e["description_en"],
                "event_description_tr": e["description_tr"],
                "depends_on_event_id": f"{rec['record_id']}-{e['depends_on_event_id']}" if e.get("depends_on_event_id") else None,
                "event_attributes": e["attributes"], "participants": parts,
                "amounts": [dict(a, amount_index=i) for i, a in enumerate(e["amounts"])],
                "assets": [{**{k2: a.get(k2) for k2 in ("asset_type", "description", "description_original", "quantity", "unit_original",
                                                          "property_characteristics", "ownership_status", "owner_person_id", "value_amount_index", "evidence")},
                            "location_place": places.get(a.get("location_place_id") or "", {}).get("name_original")} for a in e["assets"]],
                "ambiguity_flags": e["ambiguity_flags"], "model_confidence": e["model_confidence"],
            })
            _flat_place(row, ev_places)
            primary = ev_dates[0] if ev_dates else None
            _flat_date(row, primary or reg)
        row.update({
            "registration_date": reg, "instrumental_witnesses": ext["instrumental_witnesses"],
            "translation_tr": ext["translation_tr"], "translation_en": ext["translation_en"], "record_summary_en": ext["summary_en"],
            "extraction_status": res["status"], "extraction_model_version": res["model"], "extraction_effort": res.get("effort"),
            "extraction_prompt_version": res["prompt_version"], "extraction_timestamp": ts,
            "validation_issues": rec_level_issues + ev_issues,
            "validation_status": status_from(rec_level_issues + ev_issues),
            "record_ambiguity_flags": ext["record_ambiguity_flags"], "missing_information": ext["missing_information"],
        })
        rows.append(row)
    return rows


# the model's modern_country, in Turkish, English or as an ISO code: one English name per country (Türkiye is
# the country's English name); several countries ('Türkiye/Yunanistan/...'), guesses ('?') and 'null' -> None
COUNTRY = {
    "tr": "Türkiye", "turkey": "Türkiye", "türkiye": "Türkiye", "gr": "Greece", "yunanistan": "Greece", "greece": "Greece",
    "bulgaristan": "Bulgaria", "bulgaria": "Bulgaria", "arnavutluk": "Albania", "albania": "Albania",
    "bosna-hersek": "Bosnia and Herzegovina", "bosnia and herzegovina": "Bosnia and Herzegovina",
    "birleşik krallık": "United Kingdom", "cy": "Cyprus", "kıbrıs": "Cyprus", "cyprus": "Cyprus", "dz": "Algeria",
    "cezayir": "Algeria", "egypt": "Egypt", "mısır": "Egypt", "filistin": "Palestine", "palestine": "Palestine",
    "fransa": "France", "georgia": "Georgia", "gürcistan": "Georgia", "germany": "Germany", "hungary": "Hungary",
    "iq": "Iraq", "irak": "Iraq", "iraq": "Iraq", "israel": "Israel", "italy": "Italy", "italya": "Italy", "İtalya": "Italy",
    "kosovo": "Kosovo", "kosova": "Kosovo", "kuzey makedonya": "North Macedonia", "north macedonia": "North Macedonia",
    "lebanon": "Lebanon", "lübnan": "Lebanon", "libya": "Libya", "malta": "Malta", "moldova": "Moldova",
    "romania": "Romania", "romanya": "Romania", "russia": "Russia", "rusya": "Russia", "saudi arabia": "Saudi Arabia",
    "suudi arabistan": "Saudi Arabia", "serbia": "Serbia", "sırbistan": "Serbia", "syria": "Syria", "suriye": "Syria",
    "tunus": "Tunisia", "tunisia": "Tunisia", "ukraine": "Ukraine", "iran": "Iran", "İran": "Iran", "pk": "Pakistan",
}


def normalize_country(c: str | None) -> str | None:
    if not c:
        return None
    k = c.strip().replace("İ", "i").lower() if not c.strip().startswith("İ") else c.strip()
    if "?" in k or "/" in k or "," in k:
        return None
    return COUNTRY.get(k) or COUNTRY.get(k.lower())


def _place_row(pl: dict, places: dict, gaz: Gazetteer | None, court: str | None = None, text: str = "") -> dict:
    parent = places.get(pl.get("parent_place_id") or "", {}).get("name_original")
    g = gaz.lookup(pl, parent, court) if gaz else None
    if g and in_istanbul(g["lat"], g["lon"]) and in_other_city(text, pl["name_original"], pl["place_type"]):
        g = None
    return {
        "place_id": pl["place_id"], "name_original": pl["name_original"], "place_type": pl["place_type"], "parent_name": parent,
        "modern_name": pl.get("modern_name") or (g or {}).get("modern_name"), "modern_country": normalize_country(pl.get("modern_country") or (g or {}).get("country")),
        "latitude": (g or {}).get("lat"), "longitude": (g or {}).get("lon"),
        "geographic_precision": (g or {}).get("precision") or ("unlocated"),
        "geocoding_source": (g or {}).get("source"), "evidence": pl.get("evidence"),
    }


def _flat_place(row: dict, ev_places: list[dict]):
    by_type = {}
    for p in ev_places:
        by_type.setdefault(p["place_type"], p)
    prim = ev_places[0] if ev_places else None
    row["historical_location_name"] = prim["name_original"] if prim else None
    row["modern_location_name"] = prim["modern_name"] if prim else None
    row["neighborhood"] = (by_type.get("mahalle") or {}).get("name_original")
    row["village"] = (by_type.get("village") or {}).get("name_original")
    row["district"] = (by_type.get("kaza") or by_type.get("nahiye") or {}).get("name_original")
    row["city"] = (by_type.get("city") or by_type.get("town") or {}).get("name_original")
    row["modern_country"] = prim["modern_country"] if prim else None
    located = next((p for p in ev_places if p["latitude"] is not None), None)
    row["latitude"] = located["latitude"] if located else None
    row["longitude"] = located["longitude"] if located else None
    row["geographic_precision"] = located["geographic_precision"] if located else ("unlocated" if ev_places else None)
    row["geocoding_source"] = located["geocoding_source"] if located else None
    row["located_place_name"] = located["name_original"] if located else None


def _flat_date(row: dict, d: dict | None):
    if not d:
        row["date_precision"] = "none"
        return
    row.update({
        "date_original_expression": d["expression"], "date_type": d["date_type"], "hijri_year": d["hijri_year"],
        "hijri_month": d["hijri_month"], "hijri_day": d["hijri_day"], "gregorian_date_start": d["gregorian_start"],
        "gregorian_date_end": d["gregorian_end"], "western_civil_date_start": d["western_civil_start"],
        "western_civil_date_end": d["western_civil_end"], "date_precision": d["precision"],
        "date_conversion_method": d["conversion_method"], "date_uncertainty_days": d["uncertainty_days"],
    })


def append_to(base: pa.Table, new: pa.Table) -> pa.Table:
    """`base` with the registers of `new` added after it. A register that is already in `base` is replaced, so the step can be
    repeated. For machines that hold the released file but not the cached extractions behind it."""
    if base.schema.names != new.schema.names:
        raise ValueError("the released file has other columns; rebuild it from the extractions")
    base = base.cast(new.schema)  # Parquet has no timestamps in seconds: they come back as milliseconds
    vols = pa.array(sorted(set(new["volume_id"].to_pylist())))
    return pa.concat_tables([base.filter(pc.invert(pc.is_in(base["volume_id"], value_set=vols))), new])


def build_parquet(records: list[dict], volumes: dict[str, dict], ext_dirs: list[Path], out: Path, cfg: dict,
                  base: Path | None = None) -> dict:
    gaz = Gazetteer.load()
    dups: dict[str, list[str]] = {}
    dfile = ext_dirs[0].parent.parent / "corpus" / "duplicates.json"
    if dfile.exists():
        for pr in json.loads(dfile.read_text()):
            dups.setdefault(pr["a"], []).append(pr["b"])
            dups.setdefault(pr["b"], []).append(pr["a"])
    rows = []
    for rec in records:
        f = next((f for d in ext_dirs if (f := d / f"{rec['record_id']}.json").exists()), None)
        res = json.loads(f.read_text(encoding="utf-8")) if f else None
        rows.extend(build_rows(rec, volumes[rec["volume_id"]], res, gaz, f.parent.name if f else ext_dirs[0].name, dups))
    cols = {name: [r.get(name) for r in rows] for name in SCHEMA.names}
    table = pa.table(cols, schema=SCHEMA)
    if base:
        table = append_to(pq.read_table(base), table)
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, out, compression="zstd", row_group_size=20000)
    return {"rows": table.num_rows, "records": len(records), "out": str(out), "bytes": out.stat().st_size}
