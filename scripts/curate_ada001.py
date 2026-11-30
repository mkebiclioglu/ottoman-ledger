"""Hand corrections to Hy4 Flash extractions for ada001 (no API calls).

Each fix is checked against the transcription and logged in the record's
record_ambiguity_flags as 'curation: ...' so users can see what was changed.
Run after extraction, before build. Idempotent.
"""
import json
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "work" / "extractions" / "hy4-flash"


def note(ext, msg):
    tag = "curation: " + msg
    if tag not in ext["record_ambiguity_flags"]:
        ext["record_ambiguity_flags"].append(tag)


def fix(rid, fn):
    f = D / f"{rid}.json"
    d = json.loads(f.read_text())
    fn(d["extraction"])
    d.setdefault("schema_repairs", [])
    if "manual_curation" not in d["schema_repairs"]:
        d["schema_repairs"].append("manual_curation")
    f.write_text(json.dumps(d, ensure_ascii=False))


def place(ext, pid):
    return next(p for p in ext["places"] if p["place_id"] == pid)


def ev(ext, eid):
    return next(e for e in ext["events"] if e["event_id"] == eid)


def f023(x):
    place(x, "p2")["name_original"] = "Der-aliyye"
    note(x, "place p2 name corrected to 'Der-aliyye' (source: Der-aliyyeme)")


def f092(x):
    e = ev(x, "e8"); e["place_ids"] = [p for p in e["place_ids"] if p != "p8"]
    note(x, "removed dangling place reference p8 from e8")


def f106(x):
    for p in x["persons"]:
        if p.get("residence_place_id") and p["residence_place_id"] not in {q["place_id"] for q in x["places"]}:
            p["residence_place_id"] = None
    note(x, "removed dangling residence reference")


def f118(x):
    a = ev(x, "e6")["amounts"][0]
    a.update(value=53.5, value_text="elli üç buçuk guruş")
    b = ev(x, "e9")["amounts"][1]
    b.update(value=640.0, value_text="altı yüz kırk akçe")
    note(x, "e6 amount corrected to 53.5 guruş ('elli üç buçuk guruş'); e9 amount text typo fixed (640 akçe)")


def f129(x):
    e = ev(x, "e5"); e["amounts"] = []
    note(x, "removed 500-guruş amount repeated on release event e5 (price is recorded once, in e2)")


def f136(x):
    ev(x, "e1")["evidence"] = "kat‘ ve nakli tertîb olunan elli bin yedi yüz kırk aded ecnâs-ı kerestenin kat‘ ve nakline mübâşeret olundukda"
    note(x, "e1 evidence quote de-duplicated")


def f145(x):
    e1 = ev(x, "e1")
    e1["amounts"] = [
        {**e1["amounts"][0], "value": 9.0, "value_text": "Yük dokuz", "currency_original": "yük", "currency_normalized": "yuk",
         "equivalent_to_index": 1, "evidence": "Yük dokuz 10,000 guruş"},
        {**e1["amounts"][1], "value": 10000.0, "value_text": "10,000 guruş", "currency_original": "guruş", "currency_normalized": "kurus",
         "equivalent_to_index": 0, "evidence": "Yük dokuz 10,000 guruş"},
    ]
    ev(x, "e2")["amounts"] = []
    note(x, "treasure amount recorded once (9 yük = 10,000 guruş) instead of in two events")


def f148(x):
    a = ev(x, "e1")["amounts"][1]
    a.update(value=1009.0)
    note(x, "tımar value corrected to 1009 akçe ('bin dokuz akçe')")


def f150(x):
    for p in x["places"]:
        for suf in (" kazâları", " karyesi", " karyeleri"):
            if p["name_original"].endswith(suf):
                p["name_original"] = p["name_original"][: -len(suf)]
    note(x, "place names stripped of model-added suffixes (source lists 'Soğanlık ve Yakacık ve Yayalar ve Aydınlı ve Orhanlı karyeleri')")


def f156(x):
    place(x, "p2")["name_original"] = "Ergani"
    note(x, "place p2 name corrected to 'Ergani' (source: 'Ergani ve Keban ma‘denleri')")


def f079(x):
    p = next(p for p in x["persons"] if p["person_id"] == "h8")
    p["name_original"] = "Mariya bt. Yorgi"
    p["gender_evidence"] = "Mariya bt. Yorgi"
    note(x, "person h8 name and gender evidence set to verbatim 'Mariya bt. Yorgi'")


for rid, fn in [("ada001-00079", f079), ("ada001-00023", f023), ("ada001-00092", f092), ("ada001-00106", f106), ("ada001-00118", f118),
                ("ada001-00129", f129), ("ada001-00136", f136), ("ada001-00145", f145), ("ada001-00148", f148),
                ("ada001-00150", f150), ("ada001-00156", f156)]:
    fix(rid, fn)
print("curated 11 records")
