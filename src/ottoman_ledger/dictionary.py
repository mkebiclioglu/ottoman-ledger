"""Generate docs/data_dictionary.md from the Arrow schema so the two can never drift."""

from __future__ import annotations

from pathlib import Path

from .build import SCHEMA

DESC = {
    "event_id": "Unique row id: `<source_record_id>-e<n>`; `-e0` marks a record with no extracted event.",
    "source_record_id": "Court record id `<volume_id>-<record number, 5 digits>`; shared by all events of one record.",
    "event_index": "1-based position of the event within the record (0 = placeholder row).",
    "n_events_in_record": "Number of events extracted from the record.",
    "volume_id": "Published volume / register code, e.g. `usk001` (Üsküdar Mahkemesi, register 1).",
    "volume_number": "Register (sicil) number of the court.",
    "court_code": "Three-letter court code.", "court_name": "Court name as in the publication.",
    "court_location": "Seat of the court (modern district). Not the location of the event.",
    "record_number": "Editors' record number as printed.", "record_sequence_in_volume": "Order of appearance in the published text.",
    "printed_page_start": "Printed page of the publication where the record starts.", "printed_page_end": "Printed page where it ends.",
    "pdf_page_start": "1-based PDF page where the record starts.", "pdf_page_end": "1-based PDF page where it ends.",
    "folio_reference": "Manuscript folio reference as printed, e.g. `2a-1` (folio 2 recto, record 1); may carry a language note.",
    "folios": "Manuscript folios covered by the record (start folio plus inline [12b] markers).",
    "manuscript_reference": "Citation of the original register in the İstanbul Müftülüğü Şer‘iyye Sicilleri Arşivi.",
    "source_filename": "PDF file name.", "source_url": "Publication page for the volume.", "source_sha256": "SHA-256 of the PDF used.",
    "publication_series": "Publication series of the volume.",
    "subject_heading": "Editor-written subject heading (modern Turkish) above the record.",
    "index_heading": "The same heading as given in the volume's subject index (KONU BAŞLIKLARI); null if not matched.",
    "record_language_note": "Editors' note in the folio reference, e.g. `Arapça` = record written in Arabic, text is the editors' rendering.",
    "record_cancelled_in_manuscript": "True when the editors mark the record as crossed out (<< >>).",
    "record_flags": "Segmentation flags: dup_number, heading_differs_from_index, folio_ref_differs_from_index, not_in_index, empty_text, cancelled_in_manuscript.",
    "possible_duplicate_record_ids": "Records of the same register with near-identical text (MinHash, Jaccard >= 0.8), or written out again in other words (idf-weighted word-stem overlap >= 0.85, or >= 0.75 when the closing lines match), plus pairs confirmed by hand. About a third of the reworded matches are closely related records rather than copies (the same order sent to several districts, consecutive deeds of one party). Flagged, not removed.",
    "document_type": "Diplomatic type of the record (hüccet, i‘lâm, ferman_or_hüküm, buyruldu, tereke_inventory, narh_price_list, ...).",
    "source_language": "ottoman_turkish | arabic_translated_by_editors | mixed | other.",
    "supporting_passage": "Verbatim quote from the transcription that supports this event.",
    "registration_date": "Date the record was written in the register (struct; see date fields below).",
    "event_dates": "Dates attached to this event (struct list): expression, date_type, Hijri y/m/d, day range, precision, converted ranges, parser/model agreement.",
    "date_original_expression": "Verbatim date passage used for the flat date columns (first event date, else registration date).",
    "date_type": "registration | document_issued | event | term_start | term_end | death | payment_due | other.",
    "hijri_year": "Hijri year as stated (never filled from the volume range unless `year_inferred_from_volume`).",
    "hijri_month": "Hijri month 1-12 (1 = Muharrem).", "hijri_day": "Hijri day; null for evâil/evâsıt/evâhir or month-only dates.",
    "gregorian_date_start": "Proleptic Gregorian start of the date range.", "gregorian_date_end": "Proleptic Gregorian end of the date range.",
    "western_civil_date_start": "Historians' convention: Julian before 1582-10-15, Gregorian after (ISO string).",
    "western_civil_date_end": "End of the range in the same convention.",
    "date_precision": "day | decade | month | year | unresolved | none.",
    "date_conversion_method": "Tabular Islamic calendar (civil epoch), equivalent to Unat's TTK tables.",
    "date_uncertainty_days": "Additional +/- days for lunar-sighting deviation (2 for day precision).",
    "volume_hijri_start": "Nominal Hijri start year of the volume (title page).", "volume_hijri_end": "Nominal Hijri end year.",
    "volume_gregorian_start": "Nominal Western start year.", "volume_gregorian_end": "Nominal Western end year.",
    "places": "All places attached to the event (struct list) with type, parent, modern name, coordinates and geocoding source.",
    "historical_location_name": "First place of the event as written.", "modern_location_name": "Modern name when identified.",
    "neighborhood": "Mahalle of the event, as written.", "village": "Village (karye), as written.",
    "district": "Kaza / nahiye, as written.", "city": "City or town, as written.", "modern_country": "Modern country when identified.",
    "latitude": "WGS84 latitude of the first geocoded event place (modern centroid).", "longitude": "WGS84 longitude.",
    "geographic_precision": "neighborhood_modern_centroid | village_modern_centroid | town | district | city | region | country | unlocated.",
    "located_place_name": "The place (as written) that latitude/longitude belong to; differs from historical_location_name when the first place is not geocoded.",
    "geocoding_source": "e.g. `wikidata:Q123 (unique_istanbul_match; automatic, unreviewed)`; null when unlocated.",
    "primary_category": "Main thematic category (real_estate, finance_credit_debt, inheritance_wealth, slavery_manumission, ... other).",
    "secondary_categories": "Further applicable categories.", "subcategory": "Free-text snake_case subcategory.",
    "event_type": "Free-text snake_case act; `unextracted` / `no_event_extracted` for placeholder rows.",
    "event_status": "Epistemic status: completed_transaction, acknowledgement, allegation, denial, testimony, legal_declaration, judicial_finding, court_order, imperial_or_official_order, petition, inspection_report, settlement, appointment, registration, subsequent_event, planned_or_conditional, reported_past_event, other.",
    "claim_or_evidence_type": "How the fact is supported in court: acknowledgement_ikrar, witness_testimony_beyyine, oath_yemin, refusal_of_oath_nukul, documentary, inspection_kesf, official_report, notoriety_or_common_knowledge, none_stated, not_applicable.",
    "event_description_en": "One- or two-sentence English description.", "event_description_tr": "Modern Turkish description.",
    "depends_on_event_id": "Event this one rests on (e.g. a judicial finding on an allegation).",
    "event_attributes": "Event-specific key/value facts without a dedicated column.",
    "participants": "Persons in the event (struct list): role, names, titles, occupations, explicit gender/religion/status with evidence, origin, residence, relations. name_original is quoted from the source; a person the record mentions without a name is described in square brackets, e.g. '[kadı]'.",
    "instrumental_witnesses": "Names in the attestation list (şuhûdü'l-hâl) of the record.",
    "amounts": "Monetary amounts of this event (struct list): value, verbatim text, currency as written and normalized, kind, purpose, frequency, payment status, payer/payee, equivalence link.",
    "assets": "Assets of this event (struct list): type, descriptions, quantity, original unit, characteristics, ownership status, owner, location, value link.",
    "source_transcription": "Complete Latin-script transcription of the record as published.",
    "translation_tr": "Modern Turkish translation (machine).", "translation_en": "English translation (machine).",
    "record_summary_en": "Short English summary of the whole record (machine).",
    "editor_footnotes": "Editors' footnotes attached to the record.",
    "extraction_status": "ok | failed | not_processed.", "extraction_model": "Pipeline model configuration name.",
    "extraction_model_version": "Model id returned by the API.", "extraction_effort": "Reasoning effort setting.",
    "extraction_prompt_version": "Prompt + schema version hash.", "extraction_timestamp": "When the extraction finished (UTC).",
    "pipeline_version": "Pipeline + PDF extractor version.",
    "validation_status": "auto_checks_passed | auto_checks_passed_with_warnings | auto_checks_failed | not_validated. Automatic checks only.",
    "validation_issues": "Issues found by deterministic checks (level, code, path, detail). 'amount_value_hand_checked' (info) marks an amount read by hand against the source and found right although its number words do not parse to the value.",
    "ambiguity_flags": "Model-reported doubts about this event.", "record_ambiguity_flags": "Model-reported doubts about the record.",
    "missing_information": "Information the model reports as absent (date torn, price not stated, ...).",
    "model_confidence": "The model's self-reported confidence. NOT a measure of accuracy.",
    "human_review_status": "not_reviewed | reviewed (gold annotation exists).",
}


def render() -> str:
    lines = ["# Data dictionary", "", "Generated from `ottoman_ledger.build.SCHEMA`. One row = one atomic event; rows of one court record share `source_record_id`.", "",
             "| column | type | description |", "|---|---|---|"]
    for f in SCHEMA:
        t = str(f.type).replace("|", "\\|")
        if len(t) > 60:
            t = t.split("<")[0] + "<struct ...>" if "struct" in t else t[:60]
        lines.append(f"| `{f.name}` | {t} | {DESC.get(f.name, '')} |")
    lines += ["", "## Nested struct fields", ""]
    for f in SCHEMA:
        typ = f.type.value_type if pa_is_list(f.type) else f.type
        if hasattr(typ, "num_fields") and typ.num_fields:
            lines.append(f"**{f.name}**: " + ", ".join(f"`{typ.field(i).name}` ({typ.field(i).type})" if not hasattr(typ.field(i).type, 'value_type') else f"`{typ.field(i).name}` (list)" for i in range(typ.num_fields)))
            lines.append("")
    return "\n".join(lines) + "\n"


def pa_is_list(t) -> bool:
    import pyarrow as pa

    return pa.types.is_list(t)


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[2] / "docs" / "data_dictionary.md"
    out.write_text(render(), encoding="utf-8")
    print(out)
