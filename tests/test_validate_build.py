import datetime as dt

import pyarrow as pa

from ottoman_ledger.build import SCHEMA, build_rows
from ottoman_ledger.schema import RecordExtraction
from ottoman_ledger.validate import fold, supported, turkish_word_amounts, turkish_words_to_int, validate

TEXT = ("Kartal kasabasında sâkin Pehlivan Mustafa b. Ömer meclis-i şer‘de Çömlekçi es-Seyyid Ali b. Ömer mahzarında "
        "dört bin dört yüz kırk sekiz çubuk bağımı beher çubuğu onar akçeden cem‘an kırk dört bin dört yüz seksen akçeye "
        "bey‘ u teslîm eyledim dedikde mâ-vaka‘a bi’t-taleb ketb olundu. Fi 14 Muharrem sene [1]178. "
        "Şuhûdü’l-hâl: Ahmed Efendi b. Hasan, Nalband Veli b. Mehmed.")
REC = {"record_id": "ada001-00009", "volume_id": "ada001", "num": 9, "seq": 9, "ref": "2a-1", "heading": "Pehlivan Mustafa’nın bağını sattığı",
       "text": TEXT, "editor_notes": [], "n_chars": len(TEXT), "pdf_page_start": 37, "pdf_page_end": 37, "printed_page_start": 38,
       "printed_page_end": 38, "folios": ["2a"], "flags": [], "source_filename": "ada001.pdf", "source_url": "https://kadisicilleri.org/?blm=yayin&nerede=ada001",
       "source_sha256": "x", "index_heading": None, "language_note": None, "cancelled": False, "registration_date_deterministic": None}
VOL = {"volume_id": "ada001", "court_code": "ada", "court_name": "Adalar Mahkemesi", "register_number": 1, "series": "s",
       "hijri_start": 1178, "hijri_end": 1184, "gregorian_start": 1764, "gregorian_end": 1771}


def extraction(**over):
    e = {
        "document_type": "hüccet", "source_language": "ottoman_turkish",
        "translation_tr": "Kartal kasabasında oturan Pehlivan Mustafa b. Ömer ... toplam 44480 akçeye sattı. 14 Muharrem 1178.",
        "translation_en": "Pehlivan Mustafa b. Ömer, resident of Kartal, sold ... for 44,480 akçe in total. 14 Muharrem 1178.",
        "summary_en": "Vineyard sale.",
        "persons": [
            {"person_id": "h1", "name_original": "Pehlivan Mustafa b. Ömer", "name_normalized": "Pehlivan Mustafa bin Ömer",
             "gender_explicit": "male", "gender_evidence": "Mustafa b. Ömer", "residence_place_id": "p1", "evidence": "Kartal kasabasında sâkin Pehlivan Mustafa b. Ömer"},
            {"person_id": "h2", "name_original": "Çömlekçi es-Seyyid Ali b. Ömer", "name_normalized": "Çömlekçi Seyyid Ali bin Ömer",
             "religion_or_status_explicit": ["seyyid"], "status_evidence": "es-Seyyid Ali b. Ömer", "evidence": "Çömlekçi es-Seyyid Ali b. Ömer"},
        ],
        "instrumental_witnesses": ["Ahmed Efendi b. Hasan", "Nalband Veli b. Mehmed"],
        "places": [{"place_id": "p1", "name_original": "Kartal", "place_type": "town", "evidence": "Kartal kasabasında"}],
        "dates": [{"date_id": "d1", "expression": "Fi 14 Muharrem sene [1]178", "date_type": "registration", "calendar": "hijri",
                   "hijri_year": 1178, "hijri_month": 1, "hijri_day": 14}],
        "events": [{
            "event_id": "e1", "category": "real_estate", "subcategory": "vineyard_sale", "event_type": "sale",
            "status": "acknowledgement", "evidence_type": "acknowledgement_ikrar", "description_en": "Sale of a vineyard.",
            "description_tr": "Bağ satışı.", "participants": [{"person_id": "h1", "role": "seller"}, {"person_id": "h2", "role": "buyer"}],
            "place_ids": ["p1"], "date_ids": ["d1"],
            "amounts": [{"value": 44480, "value_text": "kırk dört bin dört yüz seksen akçeye", "currency_original": "akçe",
                         "currency_normalized": "akce", "amount_kind": "price", "evidence": "cem‘an kırk dört bin dört yüz seksen akçeye"}],
            "assets": [{"asset_type": "vineyard", "description": "vineyard of 4,448 vine stocks", "description_original": "dört bin dört yüz kırk sekiz çubuk bağımı",
                        "quantity": 4448, "unit_original": "çubuk", "evidence": "dört bin dört yüz kırk sekiz çubuk bağımı"}],
            "evidence": "cem‘an kırk dört bin dört yüz seksen akçeye bey‘ u teslîm eyledim", "model_confidence": 0.9,
        }],
    }
    e.update(over)
    return RecordExtraction.model_validate(e).model_dump(mode="json")


def test_number_words():
    assert turkish_words_to_int("kırk dört bin dört yüz seksen akçeye") == 44480
    assert turkish_words_to_int("onar akçeden") == 10


def test_supported_handles_elision_and_diacritics():
    sf = fold(TEXT)
    assert supported("Pehlivan Mustafa b. Ömer ... Çömlekçi es-Seyyid Ali", sf)
    assert not supported("Hasan Ağa b. Abdullah", sf)


def test_clean_extraction_passes():
    issues, derived = validate(extraction(), REC, VOL)
    assert [i for i in issues if i["level"] == "error"] == []
    assert derived["dates"]["d1"]["gregorian_start"] == "1764-07-14"


def test_unsupported_claims_are_errors():
    bad = extraction()
    bad["persons"][0]["religion_or_status_explicit"] = ["muslim"]
    bad["persons"][0]["status_evidence"] = "müslim"
    bad["events"][0]["amounts"][0]["value"] = 44400
    bad["dates"][0]["hijri_day"] = 15
    codes = {i["code"] for i in validate(bad, REC, VOL)[0]}
    assert "status_without_source_evidence" in codes
    assert "amount_value_mismatch" in codes
    assert "date_component_model_vs_parser" in codes


def test_rows_conform_to_schema_and_never_drop_records():
    res = {"status": "ok", "extraction": extraction(), "model": "claude-opus-5-5", "effort": "medium", "prompt_version": "t",
           "finished_at": dt.datetime(2026, 11, 29, tzinfo=dt.timezone.utc).isoformat(), "errors": []}
    rows = build_rows(REC, VOL, res, None, "opus")
    failed = build_rows(REC, VOL, {"status": "failed", "errors": ["x"]}, None, "opus")
    missing = build_rows(REC, VOL, None, None, "opus")
    table = pa.Table.from_pylist(rows + failed + missing, schema=SCHEMA)
    assert table.num_rows == 3
    assert rows[0]["amounts"][0]["value"] == 44480 and rows[0]["gregorian_date_start"] == dt.date(1764, 7, 14)
    assert failed[0]["event_type"] == "unextracted" and missing[0]["extraction_status"] == "not_processed"


def test_ottoman_lira_is_not_akce():
    x = extraction()
    a = x["events"][0]["amounts"][0]
    a["currency_original"] = "lira-yı Osmânî"
    a["currency_normalized"] = "other"
    codes = {i["code"] for i in validate(x, REC, VOL)[0]}
    assert "currency_normalization_inconsistent" not in codes
    a["currency_original"] = "akçe-i Osmânî"
    codes = {i["code"] for i in validate(x, REC, VOL)[0]}
    assert "currency_normalization_inconsistent" in codes


def test_number_words_with_endings_typos_and_folios():
    from ottoman_ledger.validate import turkish_words_to_int as T, turkish_word_amounts as A
    assert T("üç bin [29a] üç yüz guruş") == 3300
    assert T("meblağ-ı merkūmun dört yüzünü") == 400
    assert T("elliş beş guruş") == 55
    assert T("seksen altına") == 80
    assert 18.75 in A("on sekiz guruş üç rub‘ guruşdan")


def test_yuk_of_shares_is_not_money():
    x = extraction()
    a = x["events"][0]["amounts"][0]
    a.update(value=4976640, value_text="kırk dokuz yük yetmiş altı bin altı yüz kırk sehm",
             currency_original="sehm", currency_normalized="other")
    codes = {i["code"] for i in validate(x, REC, VOL)[0]}
    assert "currency_normalization_inconsistent" not in codes


def test_capital_dotted_i_number_word():
    # "İki".lower() is "i̇ki" in Python; the number must still read as 200, not 100
    assert turkish_word_amounts("İki yüz akçesi bulundu") == {200.0}


def test_loads_counted_in_yuk():
    # 'yüz otuz yükü' = 130 loads of goods, not 13,000,000
    x = extraction()
    a = x["events"][0]["amounts"][0]
    a.update(value=130, value_text="yüz otuz yükü", currency_original=None, currency_normalized="none")
    rec = dict(REC, text=REC["text"] + " yüz otuz yükü altmışar üzre")
    codes = {i["code"] for i in validate(x, rec, VOL)[0]}
    assert "amount_value_mismatch" not in codes


def test_dative_after_possessive_number_word():
    from ottoman_ledger.validate import turkish_word_amounts
    assert turkish_word_amounts("bin beş yüzüne") == {1500.0}
    assert turkish_word_amounts("sekiz yüzüne") == {800.0}


def test_her_birine_is_not_the_number_one():
    from ottoman_ledger.validate import turkish_word_amounts
    assert turkish_word_amounts("yevmî her birine ikişer para") == {2.0}


def test_number_words_sweep_2026_12():
    from ottoman_ledger.validate import turkish_word_amounts as A, turkish_words_to_int as T, _ordinal_day
    assert T("cem‘an otuz sekiz kere yüz bin ve sekiz bin iki yüz sekiz akçesin") == 3808208  # kere yüz bin = x 100,000
    assert A("yüzde dört") == {4.0} and A("binde yirmi beş akçe") == {25.0}  # rates: the base is not a number
    assert {10.0, 11.0} <= A("senede ona on bir rıbh üzre")  # 10 for 11
    assert A("kırk elli guruş") == {40.0, 50.0}  # a range, not 90
    assert 0.25 in A("bir rub‘ guruş") and 22.5 in A("yirmi iki buçuk esedî guruşa")
    assert A("yüz kırq guruş") == {140.0} and A("beş yüz altmışlık") == {560.0}  # edition typo, -lık suffix
    assert _ordinal_day("fî evâili Şa‘bân fî yevmi’s-sâlis sene seb‘a") == 3


def test_hand_checked_amount_is_info_not_error():
    from ottoman_ledger.validate import HAND_CHECKED_AMOUNTS
    assert ("bab151-00190", "e1", 0, 1329.0) in HAND_CHECKED_AMOUNTS


def test_country_names_normalized():
    from ottoman_ledger.build import normalize_country as n
    assert n(" TR") == n("Turkey") == n("Türkiye") == "Türkiye"
    assert n("Yunanistan") == "Greece" and n("Suudi Arabistan") == "Saudi Arabia"
    assert n("Türkiye/Yunanistan/Bulgaristan") is None and n("null") is None and n("Türkiye?") is None


def test_append_to_released_file(tmp_path):
    """New registers are added to a released file; one that is already in it is replaced, not doubled."""
    import datetime as dt

    import pyarrow as pa
    import pyarrow.parquet as pq
    import pytest

    from ottoman_ledger.build import SCHEMA, append_to

    def table(*rows):
        rows = [dict(zip(("volume_id", "event_id", "extraction_timestamp"), (v, e, dt.datetime(2026, 12, 27, tzinfo=dt.timezone.utc)))) for v, e in rows]
        return pa.table({n: [r.get(n) for r in rows] for n in SCHEMA.names}, schema=SCHEMA)

    pq.write_table(table(("a001", "a1"), ("b001", "old")), tmp_path / "base.parquet")
    out = append_to(pq.read_table(tmp_path / "base.parquet"), table(("b001", "b1"), ("b001", "b2")))
    assert out.schema.equals(SCHEMA)
    assert out["event_id"].to_pylist() == ["a1", "b1", "b2"]
    with pytest.raises(ValueError):
        append_to(table(("a001", "a1")).drop_columns(["event_id"]), table(("b001", "b1")))
