"""Hand corrections across released registers (no API calls). Idempotent.

1. Non-Latin tokens that Hy4 Flash let slip into English/Turkish fields (Chinese, Japanese, Korean
   words such as '代理' for 'agent'); each replaced by hand with the intended word, checked against
   the transcription where the meaning was not obvious.
2. Misreadings found by reading records against the source (bab151-00397, ist147-00110, mah003-00126,
   evk673-00058).
3. Istanbul's Ottoman names (Der-aliyye, Dersa'âdet, Âsitâne ...) as city places: case and possessive
   endings the model copied from the text are removed so the name is the dictionary form and geocodes.

Every change is logged in record_ambiguity_flags as 'curation: ...'.
Run after curate_auto.py / curate_generic.py, then geocode and build.
"""
import json
import re
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "work" / "extractions" / "hy4-flash"

# (record, old text, new text): replaced in every string field of the extraction
TEXT = [
    ("ada001-00065", "kendi nefsi作为 asâleten", "kendi nefsinden asâleten"),
    ("ana001-00013", "The语 phrase", "The phrase"),
    ("ana001-00056", "within the连续 sequence", "within the continuous sequence"),
    ("ana001-00062", "submitted report柔软:", "submitted report:"),
    ("ana001-00076", "ref'inden后在 müteveffâ babanın", "ref'inden sonra, müteveffâ babasının"),
    ("ana001-00119", "as最初的 holders", "as the original holders"),
    ("bab151-00054", "和中", "ibrâ-i âmm-ı râfi‘u’l-hısâm ile ibrâ ve ıskāt eylediğimde"),
    ("bab151-00071", "the代理人 of", "the agent of"),
    ("bab151-00108", "all附属 and", "all dependencies and"),
    ("bab151-00167", "by代理 (as agent)", "by proxy (as agent)"),
    ("bab151-00180", "the 선택? [chosen] testamentary", "the chosen (muhtâr) testamentary"),
    ("bab151-00214", "tevliyet给我 ahz", "tevliyet sıfatıyla ahz"),
    ("bab151-00233", "Simaven’i内径rdirip", "Simaven’i ayartıp"),
    ("bab151-00338", "Hüseyin'in上述 borçlardan", "Hüseyin'in söz konusu borçlardan"),
    ("bab151-00397", "in the事件", "in the incident"),
    ("evk673-00034", "A代理 claims", "An agent claims"),
    ("evk673-00039", "by her代理 in guardianship", "by her agent in guardianship"),
    ("evk673-00053", "as his代理 in", "as his agent in"),
    ("evk673-00069", "in his手的 under", "in his hands under"),
    ("evk673-00069", "single-piece代理 deed", "single-piece proxy deed"),
    ("evk673-00069", "general absolute代理 in", "general absolute agent in"),
    ("evk673-00106", "gayib olan上述 kadınların", "gayib olan söz konusu kadınların"),
    ("evk673-00106", "the内容 limited", "the purport limited"),
    ("evk673-00118", "authorized代理 number", "authorized proxy number"),
    ("evk673-00118", "hayatında规定 üzere", "hayatında intikal yoluyla"),
    ("evk673-00150", "some健康管理 terms", "some terms"),
    ("evk673-00150", "administrator and享有 full control", "administrator and has full control"),
    ("evk673-00154", "among the附属 foundations", "among the annexed foundations"),
    ("evk673-00157", "copying or转录 inconsistency", "copying or transcription inconsistency"),
    ("evk673-00162", ",把自己的 velâyet sıfatıyla", ", velâyet sıfatıyla"),
    ("evk673-00171", "by way of代理 (as agent)", "by way of proxy (as agent)"),
    ("evk673-00202", "换算 basis:", "Conversion basis:"),
    ("evk673-00219", "guruşun目前的 bedel-i", "guruşun şimdiki bedel-i"),
    ("evk673-00220", "by双层 lease (icâreteyn)", "by double-rent lease (icâreteyn)"),
    ("evk673-00235", "icâreteyn考古 tasarrufu", "icâreteyn yoluyla tasarrufu"),
    ("evk673-00235", "the minor女孩 Hadice", "the minor girl Hadice"),
    ("eyp082-00063", "the连续的 reference", "the continuous reference"),
    ("eyp082-00073", "all its附属 and", "all its dependencies and"),
    ("eyp082-00079", "No独立的 registration", "No independent registration"),
    ("eyp082-00088", "its other附属 and", "its other dependencies and"),
    ("eyp082-00155", "İsmihân's声明", "İsmihân's statement"),
    ("eyp082-00185", "The份额/specific share", "The specific share"),
    ("eyp082-00186", "thread商人/spinner", "thread merchant/spinner"),
    ("eyp082-00199", "一些 da‘vâ allegations", "Some da‘vâ allegations"),
    ("glt007-00114", "descriptive特征", "descriptive feature"),
    ("glt007-00150", "his代理 (legal agent)", "his legal agent"),
    ("glt007-00169", "the外部 editorial heading", "the external editorial heading"),
    ("glt007-00187", "gözettikten之后 şahitlerin", "gözettikten sonra şahitlerin"),
    ("glt007-00221", "unrestricted代理 (vekil-i mutlak)", "unrestricted agency (vekil-i mutlak)"),
    ("ist147-00013", "appears asインストールed in", "appears as stated in"),
    ("ist147-00027", "ve同样 şekilde", "ve aynı şekilde"),
    ("ist147-00030", "her biri这样 taahhüt", "her biri bu şekilde taahhüt"),
    ("ist147-00064", "deputies of the fine秤 and honey customs offices",
     "deputies of the flour (dakīk) and honey (asel) kapans (public weighing-houses)"),
    ("ist147-00107", "is复杂 in the wording", "is complex in the wording"),
    ("ist147-00120", "the用户提供 text", "the source text"),
    ("ist147-00128", "ikindi之后 on birinci saatte", "ikindiden sonra saat on birde"),
    ("mah003-00013", "The编辑 heading", "The editor's heading"),
    ("mah003-00033", "eşi讨论了 ? — bu metinde “firâşından hâsıl” yani eşinden doğmuş; ve sadriye",
     "firâşından (nikâhından) doğmuş olup sadriye"),
    ("mah003-00044", "on dok十九 gün", "on dokuz gün"),
    ("mah003-00047", "after确定 of heirs", "after determination of heirs"),
    ("mah003-00115", "A代理人 Ḥüseyin", "An agent, Ḥüseyin"),
    ("mah003-00126", "it is recorded as月 9 only if interpreted as Rebî‘ülevvel from the date wording, which is uncertain",
     "'Ra' is the standard abbreviation of Rebî‘ülevvel (month 3)"),
    ("mah003-00127", "geçen,同样 kimliği", "geçen, aynı şekilde kimliği"),
    ("mah003-00130", "claim by代理 on behalf", "claim by proxy on behalf"),
    ("mah003-00136", "haksız ve归入 olmayan biçimde", "fuzûlî ve haksız biçimde"),
    ("mah003-00136", "Only相对 timing", "Only relative timing"),
    ("usk056-00029", "öldüğü için (天?) nakit", "öldüğü için nakit"),
    ("usk056-00050", "Sicil写出 şekli", "Sicilin yazılış şekli"),
    ("usk056-00215", ",或不 yazıldı", ", yazıldı"),
    ("usk056-00249", "Soruから sonra", "Sorudan sonra"),
    ("usk056-00297", "Merhumu支付 bârgir bedelinden", "Merhumda bârgir bedelinden"),
    ("usk056-00411", "The amount范围 of", "The amount of"),
    # bab151-00397: 'cerîdede mastûrü'l-esâmî on beş nefer Müslimîn ile' is the inspection party
    # (the usual keşf formula), not fifteen further victims
    ("bab151-00397", "and upon going to Molla Abdullah b. Sefer, who had been killed with fifteen Muslims whose names are "
     "written in the register, and looking at his limbs",
     "and, together with fifteen Muslims whose names are written in the list, upon going to the murdered Molla Abdullah "
     "b. Sefer and looking at his limbs"),
    ("bab151-00397", "cerîdede isimleri yazılı on beş Müslüman ile öldürülen Molla Abdullah b. Sefer’in üzerine varılmış",
     "öldürülen Molla Abdullah b. Sefer’in üzerine cerîdede isimleri yazılı on beş Müslüman ile birlikte varılmış"),
    ("bab151-00397", "inspected the body of Molla Abdullah b. Sefer, killed with fifteen named Muslims in a house in Soğan Ağa neighbourhood",
     "inspected, together with fifteen Muslims named in the list, the body of Molla Abdullah b. Sefer, who had been "
     "killed in a house in Soğan Ağa neighbourhood"),
    ("bab151-00397", "Molla Abdullah b. Sefer is described as killed with fifteen Muslims whose names are written in the register.",
     "Molla Abdullah b. Sefer is described as murdered; the inspection was made together with fifteen Muslims whose "
     "names are written in the list."),
    ("bab151-00397", "Molla Abdullah b. Sefer'in, cerîdede isimleri yazılı on beş Müslüman ile birlikte öldürüldüğü bildirilir.",
     "Molla Abdullah b. Sefer'in öldürüldüğü bildirilir; keşif, cerîdede isimleri yazılı on beş Müslüman ile birlikte yapılmıştır."),
    ("bab151-00397", "Names of the fifteen Muslims are said to be written in the register",
     "Names of the fifteen Muslims who accompanied the inspection are said to be written in the list"),
    # ist147-00110: mevtû'a = a slave woman taken as concubine, not 'dead'
    ("ist147-00110", "a dead female slave from among the Chian captives",
     "a slave concubine (câriye-i mevtû’a) from among the Chian captives"),
    ("ist147-00110", "a Muslim female slave of her deceased owner",
     "his Muslim slave concubine (câriye-i müslime-i memlûke-i mevtû’a)"),
]
TEXT_NOTES = {
    "bab151-00397": "the fifteen listed Muslims are the inspection party, not further victims "
                    "('cerîdede mastûrü'l-esâmî on beş nefer Müslimîn ile ... üzerine varılıp'); "
                    "translations, summary, event e4 corrected",
    "ist147-00110": "câriye-i mevtû'a translated as 'slave concubine', not 'dead female slave'",
    "mah003-00126": "registration month 'Ra' = Rebî‘ülevvel (3), model value 9 corrected",
}

# (record, old flag prefix): model flags that only described the stray token, now fixed
DROP_FLAGS = [
    ("ada001-00065", "The transcription appears to contain a stray non-Ottoman phrase"),
    ("bab151-00214", "A token '"),
    ("evk673-00106", "The English translation field includes the non-English word"),
    ("mah003-00044", "The transcription has 'on dok"),
]

# (record, event id, old key, new key)
ATTR_KEYS = [
    ("ana001-00161", None, "credibility描述", "credibility_description"),
    ("evk673-00109", None, "代理_number", "proxy_number"),
    ("eyp082-00211", None, "petition为什么说", "petition_statement"),
    ("mah003-00103", None, "settlement_m工匠", "settlement_mutual_consent"),
    ("bab151-00397", "e4", "additional_victims", "inspection_party"),
    ("bab151-00397", "e4", "additional_victims_names", "inspection_party_names"),
]

CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
ISTANBUL = re.compile(r"^(?:der[-‘']?al+iy+e|dersa[‘']?[âa]det|[âa]sit[âa]ne(?:-i (?:aliyye|sa[‘']?[âa]det))?|[İIi]sl[âa]mbol)", re.I)
# endings the model copied from the running text (case + 1st-person possessive of imperial orders)
ENDING = re.compile(r"(?:’|')?(?:imden|imde|ime|im|mden|meden|me|m)?(?:’|')?(?:ye|yi|de|den|da|dan|e|a)?$")
CANON = {"deralliye": "Der-aliyye"}


def canonical_istanbul(name: str) -> str | None:
    m = ISTANBUL.match(name.strip())
    if not m:
        return None
    rest = name.strip()[m.end():]
    if rest and not ENDING.fullmatch(rest):
        return None  # longer phrase (a market, a street): leave as written
    base = m.group(0)
    key = re.sub(r"[^a-z]", "", base.lower().replace("‘", ""))
    return CANON.get(key, base)


def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, str):
                yield o, k
            else:
                yield from walk(v)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            if isinstance(v, str):
                yield o, i
            else:
                yield from walk(v)


def note(x, msg):
    tag = "curation: " + msg
    if tag not in x["record_ambiguity_flags"]:
        x["record_ambiguity_flags"].append(tag)


def load(rid):
    f = D / f"{rid}.json"
    return f, json.loads(f.read_text())


def save(f, d):
    d.setdefault("schema_repairs", [])
    if "manual_curation" not in d["schema_repairs"]:
        d["schema_repairs"].append("manual_curation")
    f.write_text(json.dumps(d, ensure_ascii=False))


def main():
    changed, missing = {}, []
    by_rec = {}
    for rid, old, new in TEXT:
        by_rec.setdefault(rid, []).append((old, new))
    for rid, pairs in by_rec.items():
        f, d = load(rid)
        x = d["extraction"]
        hits = 0
        for old, new in pairs:
            n = 0
            for obj, k in list(walk(x)):
                if old in obj[k]:
                    obj[k] = obj[k].replace(old, new)
                    n += 1
            if n == 0 and not any(new in obj[k] for obj, k in walk(x)):
                missing.append((rid, old))
            hits += n
        if hits:
            if rid in TEXT_NOTES:
                note(x, TEXT_NOTES[rid])
            if any(CJK.search(old) for old, _ in pairs):
                note(x, "stray non-Latin word(s) from the model replaced by hand")
            changed[rid] = changed.get(rid, 0) + hits
            save(f, d)
    for rid, prefix in DROP_FLAGS:
        f, d = load(rid)
        x = d["extraction"]
        flags = x["record_ambiguity_flags"]
        keep = [s for s in flags if not s.startswith(prefix)]
        if len(keep) != len(flags):
            x["record_ambiguity_flags"] = keep
            note(x, "removed model flag about a stray token that has been corrected")
            save(f, d)
            changed[rid] = changed.get(rid, 0) + 1
    for rid, eid, old, new in ATTR_KEYS:
        f, d = load(rid)
        x = d["extraction"]
        n = 0
        for e in x["events"]:
            if eid and e["event_id"] != eid:
                continue
            for a in e.get("attributes", []):
                if a["key"] == old:
                    a["key"] = new
                    n += 1
        if n:
            note(x, f"attribute key renamed to '{new}'" + ("" if CJK.search(old) else f" (was '{old}')"))
            save(f, d)
            changed[rid] = changed.get(rid, 0) + n
    # single-field fixes
    f, d = load("mah003-00126")
    for dt in d["extraction"]["dates"]:
        if dt["expression"] == "Fî 29 Ra sene [12]74" and dt["hijri_month"] == 9:
            dt["hijri_month"] = 3
            dt["note"] = "Registration date; 'Ra' is the standard abbreviation of Rebî‘ülevvel."
            note(d["extraction"], TEXT_NOTES["mah003-00126"])
            save(f, d)
            changed["mah003-00126"] = changed.get("mah003-00126", 0) + 1
    f, d = load("evk673-00058")
    e1 = d["extraction"]["events"][0]
    if e1["category"] == "religious_conversion":
        e1["category"] = "civil_justice"
        e1["secondary_categories"] = ["inheritance_wealth"]
        note(d["extraction"], "e1 category religious_conversion -> civil_justice (a claim of legal majority, no conversion)")
        save(f, d)
        changed["evk673-00058"] = changed.get("evk673-00058", 0) + 1
    # Istanbul names
    vols = ("glt007", "usk056", "eyp082", "bab151", "ada001", "ist147", "ana001", "mah003", "evk673")
    renamed = {}
    for f in sorted(D.glob("*.json")):
        if not f.name.startswith(vols):
            continue
        d = json.loads(f.read_text())
        x = d.get("extraction")
        if not x:
            continue
        msgs = []
        for p in x.get("places", []):
            if p["place_type"] != "city":
                continue
            canon = canonical_istanbul(p["name_original"])
            if not canon:
                continue
            if canon != p["name_original"]:
                msgs.append(f"{p['place_id']} '{p['name_original']}' -> '{canon}'")
                renamed[p["name_original"]] = canon
                p["name_original"] = canon
            if not p.get("modern_name") or p["modern_name"] == "Istanbul":
                p["modern_name"], p["modern_country"] = "İstanbul", "Türkiye"
                msgs.append(f"{p['place_id']} modern name set to İstanbul")
        if msgs:
            note(x, "Istanbul place name(s) normalised: " + "; ".join(msgs))
            save(f, d)
            changed[f.stem] = changed.get(f.stem, 0) + len(msgs)
    print(f"records changed: {len(changed)}")
    for k, v in sorted(renamed.items()):
        print(f"  {k} -> {v}")
    if missing:
        print("NOT FOUND (check):", missing)


if __name__ == "__main__":
    main()
