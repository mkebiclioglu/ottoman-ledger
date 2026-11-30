"""Cross-model extraction agreement. The first directory is the reference model.

Agreement is NOT accuracy: it shows where models disagree and therefore where human review is
most needed. Accuracy comes only from the human-annotated gold set (annotate.py).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .validate import fold


def _load(d: Path, rid: str) -> dict | None:
    f = d / f"{rid}.json"
    if not f.exists():
        return None
    x = json.loads(f.read_text(encoding="utf-8"))
    return x.get("extraction") if x.get("status") == "ok" else None


def prf(ref: Counter, other: Counter) -> dict:
    tp = sum((ref & other).values())
    p = tp / sum(other.values()) if other else (1.0 if not ref else 0.0)
    r = tp / sum(ref.values()) if ref else (1.0 if not other else 0.0)
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "n_ref": sum(ref.values()), "n_other": sum(other.values()), "p": p, "r": r, "f1": f}


def keysets(ext: dict) -> dict[str, Counter]:
    ev = ext.get("events", [])
    regs = [d for d in ext.get("dates", []) if d["date_type"] == "registration"]
    return {
        "persons": Counter(fold(p["name_original"]) for p in ext.get("persons", [])),
        "places": Counter(fold(p["name_original"]) for p in ext.get("places", [])),
        "event_category": Counter(e["category"] for e in ev),
        "event_category_status": Counter((e["category"], e["status"]) for e in ev),
        "amounts_value_currency": Counter((round(a["value"], 2), a["currency_normalized"]) for e in ev for a in e.get("amounts", [])),
        "amount_values": Counter(round(a["value"], 2) for e in ev for a in e.get("amounts", [])),
        "registration_date_ymd": Counter((d.get("hijri_year"), d.get("hijri_month"), d.get("hijri_day")) for d in regs[:1]),
        "witnesses": Counter(fold(w) for w in ext.get("instrumental_witnesses", [])),
    }


def micro(results: list[dict]) -> dict:
    out = {}
    for k in results[0] if results else []:
        tp = sum(r[k]["tp"] for r in results)
        nr = sum(r[k]["n_ref"] for r in results)
        no = sum(r[k]["n_other"] for r in results)
        p = tp / no if no else 0.0
        rr = tp / nr if nr else 0.0
        out[k] = {"agreement_precision": round(p, 3), "agreement_recall": round(rr, 3),
                  "agreement_f1": round(2 * p * rr / (p + rr), 3) if p + rr else 0.0, "n_ref": nr, "n_other": no}
    return out


def compare(records: list[dict], dirs: list[Path]) -> dict:
    ref_dir, others = dirs[0], dirs[1:]
    summary, per_record = {"reference": ref_dir.name}, []
    for od in others:
        rows, doc_agree, n_both, ev_counts = [], 0, 0, []
        for rec in records:
            a, b = _load(ref_dir, rec["record_id"]), _load(od, rec["record_id"])
            if a is None or b is None:
                continue
            n_both += 1
            ka, kb = keysets(a), keysets(b)
            r = {k: prf(ka[k], kb[k]) for k in ka}
            rows.append(r)
            doc_agree += a["document_type"] == b["document_type"]
            ev_counts.append((len(a["events"]), len(b["events"])))
            per_record.append({"record_id": rec["record_id"], "other": od.name,
                               "f1": {k: round(v["f1"], 3) for k, v in r.items()},
                               "doc_type": [a["document_type"], b["document_type"]], "n_events": [len(a["events"]), len(b["events"])]})
        summary[od.name] = {
            "records_compared": n_both,
            "document_type_agreement": round(doc_agree / n_both, 3) if n_both else None,
            "mean_events_ref": round(sum(x for x, _ in ev_counts) / n_both, 2) if n_both else None,
            "mean_events_other": round(sum(y for _, y in ev_counts) / n_both, 2) if n_both else None,
            "micro": micro(rows),
        }
    return {"summary": summary, "per_record": per_record}
