"""Human annotation workflow.

1. `export_packets` writes one JSON packet per sampled record (source text, metadata, model
   extraction as a pre-fill) to annotation/packets/, plus an index.
2. Annotators open annotation/tool/index.html (static, offline), load a packet, correct or
   confirm every item, add anything missing, and save `<record_id>.gold.json` into annotation/gold/.
   Gold files use the same schema as the model extraction (schema.RecordExtraction) plus
   annotator metadata.
3. `score` compares a model's extractions with the gold files and reports precision / recall / F1
   for entities and events, exact-match accuracy for dates, currencies and amounts, and
   completeness (share of gold items the model found).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .crossmodel import prf
from .validate import fold


def export_packets(records: list[dict], volumes: dict, ext_dir: Path, out_dir: Path) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    index = []
    for rec in records:
        f = ext_dir / f"{rec['record_id']}.json"
        pre = json.loads(f.read_text(encoding="utf-8")).get("extraction") if f.exists() else None
        v = volumes[rec["volume_id"]]
        packet = {
            "record_id": rec["record_id"], "court": v["court_name"], "register": v["register_number"],
            "volume_range": [v.get("hijri_start"), v.get("hijri_end"), v.get("gregorian_start"), v.get("gregorian_end")],
            "folio": rec["ref"], "heading": rec["heading"], "language_note": rec.get("language_note"),
            "text": rec["text"], "editor_notes": rec.get("editor_notes") or [],
            "deterministic_registration_date": rec.get("registration_date_deterministic"),
            "prefill_model": ext_dir.name if pre else None, "prefill": pre,
        }
        (out_dir / f"{rec['record_id']}.json").write_text(json.dumps(packet, ensure_ascii=False, indent=1), encoding="utf-8")
        index.append({"record_id": rec["record_id"], "court": v["court_name"], "century": (v.get("gregorian_start") or 0) // 100 + 1,
                      "n_chars": rec["n_chars"], "has_prefill": pre is not None})
    (out_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=0), encoding="utf-8")
    return f"wrote {len(index)} packets to {out_dir}"


def _date_map(ext: dict) -> dict:
    return {fold(d["expression"]): (d.get("hijri_year"), d.get("hijri_month"), d.get("hijri_day")) for d in ext.get("dates", [])}


def _amounts(ext: dict) -> list[tuple]:
    return [(fold(a.get("value_text", "")), round(a["value"], 2), a["currency_normalized"]) for e in ext.get("events", []) for a in e.get("amounts", [])]


def score(gold_dir: Path, ext_dir: Path) -> dict:
    golds = sorted(gold_dir.glob("*.gold.json"))
    if not golds:
        return {"status": "no gold annotations yet", "gold_dir": str(gold_dir)}
    agg: dict[str, list] = {}
    date_ok = date_n = cur_ok = cur_n = amt_ok = amt_n = 0
    missing_ext = 0
    for g in golds:
        gold = json.loads(g.read_text(encoding="utf-8"))
        rid = gold["record_id"]
        gx = gold["extraction"]
        f = ext_dir / f"{rid}.json"
        mx = json.loads(f.read_text()).get("extraction") if f.exists() else None
        if mx is None:
            missing_ext += 1
            mx = {"persons": [], "places": [], "events": [], "dates": [], "instrumental_witnesses": []}
        sets = {
            "persons": (Counter(fold(p["name_original"]) for p in gx["persons"]), Counter(fold(p["name_original"]) for p in mx["persons"])),
            "places": (Counter(fold(p["name_original"]) for p in gx["places"]), Counter(fold(p["name_original"]) for p in mx["places"])),
            "events_category_status": (Counter((e["category"], e["status"]) for e in gx["events"]), Counter((e["category"], e["status"]) for e in mx["events"])),
            "events_category": (Counter(e["category"] for e in gx["events"]), Counter(e["category"] for e in mx["events"])),
            "amounts": (Counter((v, c) for _, v, c in _amounts(gx)), Counter((v, c) for _, v, c in _amounts(mx))),
            "witnesses": (Counter(map(fold, gx.get("instrumental_witnesses", []))), Counter(map(fold, mx.get("instrumental_witnesses", [])))),
        }
        for k, (gc, mc) in sets.items():
            agg.setdefault(k, []).append(prf(gc, mc))
        gd, md = _date_map(gx), _date_map(mx)
        for expr, ymd in gd.items():
            date_n += 1
            date_ok += md.get(expr) == ymd
        ga = {(t, v): c for t, v, c in _amounts(gx)}
        ma = {(t, v): c for t, v, c in _amounts(mx)}
        mvals = {t: v for t, v, _ in _amounts(mx)}
        for (t, v), c in ga.items():
            amt_n += 1
            amt_ok += mvals.get(t) == v
            if (t, v) in ma:
                cur_n += 1
                cur_ok += ma[(t, v)] == c
    out = {"n_gold_records": len(golds), "records_without_model_output": missing_ext}
    for k, rows in agg.items():
        tp = sum(r["tp"] for r in rows); ng = sum(r["n_ref"] for r in rows); nm = sum(r["n_other"] for r in rows)
        p = tp / nm if nm else 0.0
        r = tp / ng if ng else 0.0
        out[k] = {"precision": round(p, 3), "recall_completeness": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0,
                  "n_gold": ng, "n_model": nm}
    out["date_exact_match"] = {"accuracy": round(date_ok / date_n, 3) if date_n else None, "n": date_n}
    out["amount_value_exact_match"] = {"accuracy": round(amt_ok / amt_n, 3) if amt_n else None, "n": amt_n}
    out["currency_exact_match_on_matched_amounts"] = {"accuracy": round(cur_ok / cur_n, 3) if cur_n else None, "n": cur_n}
    return out
