"""Deterministic amount corrections (no API calls).

When an amount's quoted text contains exactly one run of number words directly before a
currency word, that run is written in canonical Turkish order, the text has no digits, halves
or sub-units (para, kreuzer), and the model's value differs from the run, the value is set to
the written number - unless another amount in the record states the model's value in words (a back-reference such as 'meblağ-ı mezbûr' where the edition omits a word). The source wording is authoritative. Each change is logged in the record's
record_ambiguity_flags as 'curation (automatic): ...'.

Usage: python scripts/curate_auto.py ist147 glt007 ...   (volume ids). Idempotent.
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger.validate import (DISTRIBUTIVE, TR_TENS, TR_UNITS, _num_tokens, _runs, fold, supported,
                                     turkish_word_amounts)  # noqa: E402

D = ROOT / "work" / "extractions" / os.environ.get("LEDGER_MODEL", "hy4-flash")
CUR = re.compile(r"^(guruş|gurus|kuruş|kurus|akç|akça|forint|filori|flori|altın|altun|riyal|riyâl|esedi|zolota|dinar|dînâr|kese|kîse|sultani|şerifi|eşrefi)")
# sub-units, fractions (sülüs = third, rub' = quarter, ...), counted coins ("34 aded 200 akçelik"),
# possessive number words that give a rate ('yüz yirmisi bir guruş' = 120 akçe to the guruş),
# 'iki binin beş yüz akçe' (500 of 2,000) and 'on beş binden bini' (partitive), vague quantities (birkaç bin =
# several thousand) and idioms ("bir akçe ve bir habbe" = nothing at all)
SUB = re.compile(r"\b(para|pâre|pare|kırisiye|kreuzer|buçuk|bucuk|nısf|nıs|rub|sülüs|sulus|sümün|humus|habbe|"
                 r"aded|adet|tane|tânesi|tanesi|birkaç|kaç|nice|eksik|noksan|bir\s+akçe\s+ve)|\d|\b(?:bir|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|yirmi|otuz|kırk|elli|altmış|yetmiş|seksen|doksan|yüz|bin)(?:i|ı|u|ü|si|sı|su|sü)\b|\b(?:bin|yüz)(?:in|ın|ün|den|dan|ten|tan)\b|\byük\b|\w+lık\b|\w+lik\b|\w+luk\b|\w+lük\b")
U = {v: k for k, v in TR_UNITS.items()}
T = {v: k for k, v in TR_TENS.items()}


def canon(n: int) -> list[str]:
    """Canonical Turkish number words for n (as the editors write them)."""
    if n == 0:
        return []
    out = []
    if n >= 1000:
        th = n // 1000
        out += ([] if th == 1 else canon(th)) + ["bin"]
        n %= 1000
    if n >= 100:
        h = n // 100
        out += ([] if h == 1 else [U[h]]) + ["yüz"]
        n %= 100
    if n >= 10:
        out.append(T[n // 10 * 10]); n %= 10
    if n:
        out.append(U[n])
    return out


def para_proposal(vt: str, value: float):
    """'X guruş Y para' written by the model as X.Y (decimal) instead of X + Y/40."""
    toks = _num_tokens(vt)
    runs = _runs(toks)
    for (v1, e1), (v2, e2) in zip(runs, runs[1:]):
        if None in (v1, v2) or not (e1 < len(toks) and re.match(r"(guruş|gurus|kuruş|kurus)", toks[e1])):
            continue
        if not (e2 < len(toks) and re.match(r"(para|pâre|pare)", toks[e2])) or v2 >= 40:
            continue
        right = v1 + v2 / 40
        wrong = float(f"{v1}.{v2:02d}") if v2 < 100 else None
        if abs(value - right) > 1e-6 and wrong is not None and abs(value - wrong) < 1e-6:
            return right
    return None


def proposal(vt: str, value: float):
    if not vt:
        return None
    pp = para_proposal(vt, value)
    if pp is not None:
        return pp
    if SUB.search(vt.lower()):
        return None
    if re.search(r"\(\s*…?\s*\)|\(\.\.\.\)|\?", vt):
        return None  # a gap or doubt in the edition ('on sekiz bin (…) yüz'): the number is not known
    if any(w in DISTRIBUTIVE for w in re.findall(r"[a-zçğıöşüâîû]+", vt.lower())):
        return None  # "ikişer yüz" = two hundred each
    toks = _num_tokens(vt)
    runs = _runs(toks)
    cur_runs = [(v, end) for v, end in runs if v is not None and end < len(toks) and CUR.match(toks[end])]
    if len(cur_runs) != 1 or len([v for v, _ in runs if v is not None]) != 1:
        return None  # another number in the quote ('bin beş yüz râyic-i fi'l-vakt doksan akçe' = 1590)
    v, end = cur_runs[0]
    # tokens of the run, without 've'
    j = end - 1
    run = []
    while j >= 0 and (toks[j] in TR_UNITS or toks[j] in TR_TENS or toks[j] in ("yüz", "bin", "ve")):
        if toks[j] != "ve":
            run.insert(0, toks[j])
        j -= 1
    if run != canon(v) or abs(v - value) < 1e-6:
        return None
    if j >= 0 and len(toks[j]) >= 2 and any(w.startswith(toks[j]) and w != toks[j] for w in list(TR_UNITS) + list(TR_TENS)):
        return None  # a cut-off number word before the run ('yed bin üç yüz' = yedi bin, 7300)
    return float(v)


def main(vols):
    recs = {}
    for line in open(ROOT / "work" / "corpus" / "records.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["volume_id"] in vols:
            recs[r["record_id"]] = r
    n = 0
    for rid, rec in sorted(recs.items()):
        f = D / f"{rid}.json"
        if not f.exists():
            continue
        d = json.loads(f.read_text())
        x = d.get("extraction")
        if d.get("status") != "ok" or not x:
            continue
        sf = fold(rec["text"])
        changed = False
        # values that some amount in the record states in words; if the model's value is one of them
        # (given elsewhere in full), these words are likely a back-reference with an editorial
        # omission ('meblağ-ı mezbûr dokuz [yüz]'), so the value is left alone
        stated = set()
        for e in x.get("events", []):
            for a in e.get("amounts", []):
                if supported(a.get("value_text") or "", sf):
                    stated |= set(turkish_word_amounts(a.get("value_text") or ""))
        for e in x.get("events", []):
            for a in e.get("amounts", []):
                vt = a.get("value_text") or ""
                # the quote must appear verbatim: a near-match can hide a dropped word
                # ('on bin dokuz yüz' quoted for 'on bir bin dokuz yüz')
                if a.get("value") is None or not fold(vt) or fold(vt) not in sf:
                    continue
                if a["value"] in stated:
                    continue
                if a["value"] == 0:
                    continue  # a deliberate zero: 'bir akçe bâkī kalmadı' = not one akçe remained
                new = proposal(vt, a["value"])
                if new is None:
                    continue
                msg = f"curation (automatic): {e['event_id']} amount {a['value']} -> {new} as written ('{vt}')"
                a["value"] = new
                x.setdefault("record_ambiguity_flags", []).append(msg)
                changed = True
                n += 1
                print(rid, msg)
        if changed:
            if "auto_curation" not in d.setdefault("schema_repairs", []):
                d["schema_repairs"].append("auto_curation")
            f.write_text(json.dumps(d, ensure_ascii=False))
    print(f"{n} amounts corrected")


if __name__ == "__main__":
    main(set(sys.argv[1:]))
