"""Correct the opening formula of 19th-century official letters: 'ma‘rûz-ı bende-i dîrîneleridir ki' is the submission of a longtime
('dîrîne') servant; the model often made it a 'long petition' or a 'long-lived servant'. Only where the source has the formula. No API calls.
Idempotent; logged in record_ambiguity_flags. Usage: python scripts/curate_formulas.py <volume_id> ...
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
D = ROOT / "work" / "extractions" / os.environ.get("LEDGER_MODEL", "hy4-flash")

SRC = re.compile(r"ma[‘’ʻ]?r[ûu]z-[ıi] bende-i d[îi]r[îi]ne", re.I)
W = (r"(?:uzun|süredir|zamandır|zamandan|beri|ömürlü|süreli|süre|zamanlı|hizmet|eden|etmiş|kemikleşmiş|köklü|öz)")
S = r"(?:kul|bende|köle|hizmetk[âa]r)\w*"
A = r"(?:arz\w*|ma[‘’']?r[ûu]z\w*|sunuş\w*)"
TR = [re.compile(p, re.I) for p in (
    rf"(?:\bbenim )?(?:\b{W} )+{S}(?: {W})*(?: {A})(?: (?:şudur|budur))?(?: ki)?",
    rf"\b{S}(?: {W})+(?: {A})(?: (?:şudur|budur|ettiği husus şudur|ettiği husustur))?(?: ki)?",
    rf"\b(?:arz-ı |ma[‘’']?r[ûu]z-ı )?bende-i d[îi]r[îi]ne\w*(?: {A})?(?: ki)?",
    rf"\bKullarının d[îi]r[îi]ne\w*(?: {A})?(?: ki)?")]
LONG = r"(?:humble and long-standing|long-standing|longstanding|long-lived|long-serving|lengthy|long)"
N = r"(?:petitions?|submissions?|arz|arzuhal|presentations?|representations?|report|respects)"
EN = [(re.compile(rf"\b{LONG}((?: arz)?(?: \(petition\))? {N}(?: \([^)]*\))? of [Yy]our )(?:humble |long-standing |devoted )?(servant|slave)(s?)\b"),
       lambda m: f"{m[1].lstrip()}longtime servant{m[3]}"),
      (re.compile(rf"\b{LONG} (?:servant|slave)(s?)\b"), lambda m: f"longtime servant{m[1]}")]


def turkish(m: re.Match) -> str:
    new = "eski kulunuzun arzıdır" + (" ki" if m[0].endswith(" ki") else "")
    return new[0].upper() + new[1:] if m[0][0].isupper() else new


def fix(src: str, tr: str, en: str) -> tuple[str, str]:
    n = len(SRC.findall(src))
    if not n:
        return tr, en
    if "eski kulunuzun arzıdır" not in tr.lower():
        tr = next((t for rx in TR if (t := rx.sub(turkish, tr, count=n)) != tr), tr)
    if "longtime servant" not in en:
        en = next((t for rx, new in EN if (t := rx.sub(new, en, count=n)) != en), en)
    return tr, en


def main(vols):
    from ottoman_ledger.cli import load_config, load_records, paths

    k = 0
    for rec in load_records(paths(load_config())):
        f = D / f"{rec['record_id']}.json"
        if rec["volume_id"] not in vols or not SRC.search(rec["text"]) or not f.exists():
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        x = d.get("extraction")
        if not x:
            continue
        tr, en = fix(rec["text"], x["translation_tr"], x["translation_en"])
        if (tr, en) != (x["translation_tr"], x["translation_en"]):
            x["translation_tr"], x["translation_en"] = tr, en
            x["record_ambiguity_flags"].append("curation: opening formula 'bende-i dîrîne' (longtime servant) corrected in the translation")
            f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            k += 1
    print(k, "records with the opening formula corrected")


if __name__ == "__main__":
    main(set(sys.argv[1:]))
