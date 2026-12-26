"""Correct Hijri years the model misread and then repeated in its translations and descriptions (no API calls). Idempotent.

The date columns are computed from the quoted date expression and are not affected; this is about the running text. A year is
replaced only if the parser reads another year in the same expression, that year lies in the register's range, and the wrong
one is neither another date of the record, nor written in the source, nor the value of an amount.
A translation can also misread a year the date field has right ('aşer ve mi’e ve elf' = 1110 given as 1109). It is corrected
if all dates of the record are of one year, that year is nowhere in the translation, and the one other year named there is not in
the source; not after H. 1255, when a financial (Rumi) year often stands beside the Hijri one.
Each change is logged in record_ambiguity_flags as 'curation: ...'. Usage: python scripts/curate_years.py <volume_id> ...
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from curate_manual import YEAR_SKIP_KEYS, YEAR_UNIT, walk  # noqa: E402
from ottoman_ledger.dates import parse_expression  # noqa: E402
from ottoman_ledger.translations import strange_figures  # noqa: E402

D = ROOT / "work" / "extractions" / os.environ.get("LEDGER_MODEL", "hy4-flash")


# the passage names both years, or is garbled: read by hand, left as it is
LEAVE = {"evm001-00138", "evm001-00254", "evm001-00257", "ist024-00217", "usk002-00188", "usk017-00406",
         "eyp138-00090", "eyp049-00057", "rsm056-00076", "rsm056-00164"}


def fix(x: dict, rec: dict, vol: dict) -> list[str]:
    if rec["record_id"] in LEAVE:
        return []
    lo, hi = vol["hijri_start"], vol["hijri_end"]
    read = [(d["hijri_year"], parse_expression(d["expression"], (lo, hi)).year) for d in x["dates"]]
    right = {b for _, b in read if b}
    amounts = {a["value"] for e in x["events"] for a in e["amounts"]}
    notes = []
    for wrong, year in dict.fromkeys(read):
        if not wrong or not year or wrong == year or wrong < 900 or not lo - 1 <= year <= hi + 1:
            continue
        if wrong in right or wrong in amounts or re.search(rf"\b{wrong}\b", rec["text"]):
            continue
        rx, n = re.compile(rf"(?<![\d.,]){wrong}(?![\d]|[.,]\d)"), 0
        for obj, k in list(walk(x)):
            if k in YEAR_SKIP_KEYS or obj[k].startswith("curation"):
                continue
            new = rx.sub(lambda m: m.group(0) if YEAR_UNIT.match(m.string, m.end()) else str(year), obj[k])
            if new != obj[k]:
                obj[k] = new
                n += 1
        if n:
            notes.append(f"Hijri year in the model's text corrected to the year written in the source: {wrong} -> {year}")
    if len(right) == 1 and hi <= 1255 and all(b for _, b in read):
        year = next(iter(right))
        for lang in ("tr", "en"):
            text = x[f"translation_{lang}"] or ""
            odd = [int(v) for v in strange_figures(rec["text"], text, amounts | right) if 900 < v < 1400 and v != 1000]
            if len(odd) != 1 or not lo - 1 <= year <= hi + 1 or re.search(rf"(?<!\d){year}(?!\d)", text):
                continue
            rx = re.compile(rf"(?<![\d.,]){odd[0]}(?![\d]|[.,]\d)")
            new = rx.sub(lambda m: m.group(0) if YEAR_UNIT.match(m.string, m.end()) else str(year), text)
            if new != text:
                x[f"translation_{lang}"] = new
                notes.append(f"Hijri year misread in the {'Turkish' if lang == 'tr' else 'English'} translation corrected: {odd[0]} -> {year}")
    return notes


def main(vols):
    check = "--check" in vols
    from ottoman_ledger.cli import load_config, load_records, load_volumes, paths

    p = paths(load_config())
    V, n = load_volumes(p), 0
    for rec in load_records(p):
        f = D / f"{rec['record_id']}.json"
        if rec["volume_id"] not in vols or not f.exists():
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if not d.get("extraction"):
            continue
        notes = fix(d["extraction"], rec, V[rec["volume_id"]])
        if notes:
            n += 1
            d["extraction"].setdefault("record_ambiguity_flags", []).extend(f"curation: {t}" for t in notes)
            if not check:
                f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            print(rec["record_id"], "; ".join(notes))
    print(n, "records changed")


if __name__ == "__main__":
    main(set(sys.argv[1:]))
