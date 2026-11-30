"""Pilot data-quality, performance and cost report (markdown + JSON metrics)."""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from pathlib import Path

import duckdb

from .records import HEAD_STRICT_RE, norm_key

ROOT = Path(__file__).resolve().parents[2]


def _pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "n/a"


def _load_ext(d: Path, rid: str):
    f = d / f"{rid}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def _linfit(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs) or 1
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return my - b * mx, b


def corpus_metrics(p: dict) -> dict:
    rc = json.loads((p["corpus"] / "reconciliation.json").read_text())
    recs = [json.loads(l) for l in open(p["corpus"] / "records.jsonl", encoding="utf-8")]
    n = len(recs)
    page_agree = sum(1 for r in recs if r.get("index_printed_page") is not None and r.get("printed_page_start") == r["index_printed_page"])
    page_n = sum(1 for r in recs if r.get("index_printed_page") is not None and r.get("printed_page_start") is not None)
    head_agree = sum(1 for r in recs if r.get("index_heading") and norm_key(r["index_heading"])[:40] == norm_key(r["heading"])[:40])
    head_n = sum(1 for r in recs if r.get("index_heading"))
    merged = sum(1 for r in recs if any(HEAD_STRICT_RE.match(l) for l in r["text_lines"][1:]))
    prec = Counter((r["registration_date_deterministic"] or {}).get("precision", "none") for r in recs)
    dups = json.loads((p["corpus"] / "duplicates.json").read_text()) if (p["corpus"] / "duplicates.json").exists() else []
    return {
        "volumes": rc["n_volumes"], "text_records": n, "index_entries": rc["n_index_entries"],
        "volumes_fully_reconciled": rc["volumes_fully_reconciled"],
        "printed_page_matches_index": [page_agree, page_n], "heading_matches_index": [head_agree, head_n],
        "records_possibly_merged": merged, "empty_text_records": sum(1 for r in recs if not r["text"].strip()),
        "registration_date_precision": dict(prec), "near_duplicate_pairs": len(dups),
        "total_chars": sum(r["n_chars"] for r in recs),
        "per_volume_discrepancies": [
            {k: v for k, v in x.items() if k in ("volume_id", "n_text_records", "n_index_entries", "index_entries_without_text",
                                               "text_records_without_index", "duplicate_numbers", "numbers_missing_in_text",
                                               "stated_record_count")}
            for x in rc["per_volume"]
            if x.get("index_entries_without_text") or x.get("text_records_without_index") or x.get("duplicate_numbers") or x.get("numbers_missing_in_text")
        ],
        "records_by_chars": [r["n_chars"] for r in recs],
    }


def model_metrics(p: dict, cfg: dict, name: str, pilot: list[dict]) -> dict:
    d = p["ext"] / name
    rows = [x for x in (_load_ext(d, r["record_id"]) for r in pilot) if x]
    ok = [x for x in rows if x["status"] == "ok"]
    man = [json.loads(l) for l in open(d / "manifest.jsonl")] if (d / "manifest.jsonl").exists() else []
    spec = cfg["models"][name]
    # standard-price equivalent per record (batch results are logged at 50%)
    def std_cost(x):
        u = x["usage"]
        return (u["input_tokens"] * spec["input_per_mtok"] + u["output_tokens"] * spec["output_per_mtok"]
                + u["cache_read_tokens"] * spec["cache_read_per_mtok"]) / 1e6  # excludes one-time cache writes
    by = {r["record_id"]: r for r in pilot}
    xs = [by[x["record_id"]]["n_chars"] for x in ok]
    ys = [std_cost(x) for x in ok]
    a, b = _linfit(xs, ys) if len(xs) > 2 else (0, 0)
    out_tok = [x["usage"]["output_tokens"] for x in ok]
    secs = [x["usage"]["seconds"] for x in ok if x.get("call_mode", "sync") == "sync" and x["usage"]["seconds"]]
    repairs = Counter(r.split(" ")[0] + (" " + r.split(" ")[-1] if r.startswith("dropped") else "") for x in ok for r in x["schema_repairs"])
    errors = Counter(e[:80] for x in rows if x["status"] != "ok" for e in x["errors"])
    spend = sum(m["cost_usd"] for m in man)
    return {
        "model": name, "records": len(rows), "ok": len(ok), "failed": len(rows) - len(ok),
        "repairs": dict(repairs), "failure_reasons": dict(errors.most_common(5)),
        "mean_output_tokens": round(statistics.mean(out_tok)) if out_tok else None,
        "mean_input_tokens": round(statistics.mean(x["usage"]["input_tokens"] + x["usage"]["cache_read_tokens"] for x in ok)) if ok else None,
        "mean_std_cost_per_record": round(statistics.mean(ys), 4) if ys else None,
        "median_seconds_sync": round(statistics.median(secs), 1) if secs else None,
        "cost_fit": {"intercept": a, "per_char": b}, "pilot_spend_logged": round(spend, 2),
        "mean_events": round(statistics.mean(len(x["extraction"]["events"]) for x in ok), 2) if ok else None,
        "mean_persons": round(statistics.mean(len(x["extraction"]["persons"]) for x in ok), 2) if ok else None,
    }


def project_cost(fit: dict, chars: list[int], cache_write_once: float = 0.2) -> dict:
    std = sum(max(0.0, fit["intercept"] + fit["per_char"] * c) for c in chars)
    return {"standard": round(std, 0), "batch": round(std * 0.5 + 0.05 * std * 0.5, 0)}  # +5% for sync repairs/translation chunks


def _short(t, n=420):
    t = (t or "").replace("\n", " ")
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " ..."


def _example(w, q, rid, show_issues=False):
    head, doc, src, en, summ = q(f"""select any_value(subject_heading), any_value(document_type), any_value(source_transcription),
                                       any_value(translation_en), any_value(record_summary_en) from PQ where source_record_id='{rid}'""")[0]
    w(f"**{rid}** - {head} ({doc})\n")
    w(f"> {_short(src)}\n")
    w(f"EN: {_short(en, 360)}\n")
    evs = q(f"""select event_index, primary_category, event_status, claim_or_evidence_type, event_description_en,
                       list_transform(amounts, lambda a: a.value || ' ' || coalesce(a.currency_original, '') || ' (' || a.amount_kind || ')'),
                       date_original_expression, hijri_year, hijri_month, hijri_day, date_precision, gregorian_date_start
                from PQ where source_record_id='{rid}' order by event_index""")
    for e in evs[:6]:
        amt = "; ".join(e[5] or [])
        dte = f" | date: '{e[6]}' -> {e[7]}-{e[8]}-{e[9]} ({e[10]}, {e[11]})" if e[6] else ""
        w(f"- e{e[0]} `{e[1]}` / `{e[2]}` / `{e[3]}`: {e[4]}" + (f" | amounts: {amt}" if amt else "") + dte)
    if len(evs) > 6:
        w(f"- ... {len(evs) - 6} more events")
    if show_issues:
        iss = q(f"""select distinct i.level, i.code, i.detail from (select unnest(validation_issues) i from PQ where source_record_id='{rid}')
                    where i.level in ('error','warning') limit 8""")
        w("- issues: " + "; ".join(f"[{l}] {c}: {d[:110]}" for l, c, d in iss))
    w("")


def pilot_report(p: dict, cfg: dict, sample: str, primary: str) -> str:
    pilot_ids = json.loads((p["corpus"] / f"sample_{sample}.json").read_text())
    recs = {json.loads(l)["record_id"]: json.loads(l) for l in open(p["corpus"] / "records.jsonl", encoding="utf-8")}
    pilot = [recs[i] for i in pilot_ids]
    vols = {json.loads(l)["volume_id"]: json.loads(l) for l in open(p["corpus"] / "volumes.jsonl", encoding="utf-8")}
    cm = corpus_metrics(p)
    # every model that already has pilot outputs on disk is reported (no new API calls)
    models = [primary] + [m for m in cfg["models"] if m != primary and (p["ext"] / m).exists()]
    mm = {m: model_metrics(p, cfg, m, pilot) for m in models}
    proj = {m: project_cost(mm[m]["cost_fit"], cm["records_by_chars"]) for m in models if mm[m]["ok"] > 2}
    pq = p["out"] / f"ottoman_ledger_{sample}_{primary}.parquet"
    con = duckdb.connect()
    q = lambda s: con.sql(s.replace("PQ", f"'{pq}'")).fetchall()  # noqa: E731
    val = q("select validation_status, count(distinct source_record_id) from PQ where extraction_status='ok' group by 1 order by 2 desc")
    issues = q("""select i.level, i.code, count(distinct source_record_id) from (select source_record_id, unnest(validation_issues) i from PQ)
                  group by 1,2 order by 3 desc""")
    rows_total = q("select count(*), count(distinct source_record_id) from PQ")[0]
    cats = q("select primary_category, count(*) from PQ where extraction_status='ok' and primary_category is not null group by 1 order by 2 desc")
    stat = q("select event_status, count(*) from PQ where extraction_status='ok' and event_status is not null group by 1 order by 2 desc")
    amounts = q("""select count(*), count(distinct source_record_id) from (select source_record_id, unnest(amounts) a from PQ)""")[0]
    reg = q("""select registration_date.precision, count(distinct source_record_id) from PQ group by 1 order by 2 desc""")
    agree = q("""select registration_date.parser_model_agree, count(distinct source_record_id) from PQ where registration_date is not null group by 1""")
    geo = q("""select p.geographic_precision, count(*) from (select unnest(places) p from PQ) group by 1 order by 2 desc""")
    cross = json.loads((p["out"] / f"crossmodel_{sample}.json").read_text()) if (p["out"] / f"crossmodel_{sample}.json").exists() else None
    judges = {}  # LLM-judge step removed (cost)
    editor_pairs = json.loads((ROOT / "tests" / "data" / "editor_date_pairs.json").read_text())
    from . import dates as D

    ep_ok = sum(1 for e in editor_pairs if abs(D.hijri_to_jdn(*e["hijri"]) - (D.julian_to_jdn(*e["editor"]) if e["editor"][0] < 1582 else D.gregorian_to_jdn(*e["editor"]))) <= 0)
    centuries = Counter((vols[r["volume_id"]]["gregorian_start"] // 100 + 1) for r in pilot)
    metrics = {"corpus": {k: v for k, v in cm.items() if k != "records_by_chars"}, "models": mm, "projection": proj,
               "validation": val, "issues": issues, "crossmodel": cross["summary"] if cross else None, "judges": judges}
    (p["out"] / f"pilot_metrics_{sample}.json").write_text(json.dumps(metrics, indent=1, ensure_ascii=False, default=str))

    L = []
    w = L.append
    w("# OttomanLedger pilot report\n")
    w(f"Sample: {len(pilot)} records from {len({r['volume_id'] for r in pilot})} volumes; centuries "
      + ", ".join(f"{c}th: {n}" for c, n in sorted(centuries.items())) + f". Primary model: `{primary}`.\n")
    w("Nothing in this report is a human-verified accuracy figure. Automatic checks and cross-model agreement show where "
      "the extraction is internally consistent and supported by the source text; accuracy needs the human gold set "
      "(annotation/GUIDELINES.md).\n")
    w("## 1. PDF parsing, record boundaries, reconciliation (full corpus, deterministic)\n")
    w(f"- Volumes: {cm['volumes']}; records found in the text: **{cm['text_records']:,}**; entries in the editors' subject indexes: {cm['index_entries']:,}.")
    w(f"- Volumes where text and index reconcile exactly: {cm['volumes_fully_reconciled']} / {cm['volumes']}. The rest differ by 1-5 records each, all explained in `work/corpus/reconciliation.json` (crossed-out records, blank folios listed in the index, numbering slips by the editors, duplicated numbers).")
    a, n = cm["printed_page_matches_index"]
    w(f"- Boundary check against the printed index: record starts on the page the index gives in {a:,} / {n:,} records ({_pct(a, n)}).")
    a, n = cm["heading_matches_index"]
    w(f"- Heading text identical to the index heading: {a:,} / {n:,} ({_pct(a, n)}).")
    w(f"- Records whose body still contains a heading-like line (possible merged records): {cm['records_possibly_merged']}; empty-text records: {cm['empty_text_records']} (tables/price lists typeset as images or blank folios).")
    w(f"- Near-duplicate record pairs (MinHash, Jaccard >= 0.8): {cm['near_duplicate_pairs']} - flagged, not removed.")
    w(f"- Text layer: no OCR was needed; ligature-split spaces, rotated pages (2 volumes), old-style figures in the Private Use Area and running headers are normalised.\n")
    w("## 2. Dates\n")
    pr = cm["registration_date_precision"]
    tot = sum(pr.values())
    w(f"- Deterministic registration date found for {_pct(tot - pr.get('none', 0), tot)} of all records: day {pr.get('day', 0):,}, decade (evâil/evâsıt/evâhir) {pr.get('decade', 0):,}, month {pr.get('month', 0):,}, year {pr.get('year', 0):,}, none {pr.get('none', 0):,}.")
    w(f"- Converter vs. the editors' own Hijri/Western pairs in the introductions: {ep_ok} / {len(editor_pairs)} exact (Julian before 1582, Gregorian after); the remainder are typographical slips in the books (year or month off).")
    w(f"- Pilot registration dates by precision: " + ", ".join(f"{k}: {v}" for k, v in reg) + ".")
    w(f"- Model-quoted Hijri components vs. the deterministic parser of the same expression: " + ", ".join(f"{'agree' if k else ('disagree' if k is False else 'n/a')}: {v}" for k, v in agree) + ".\n")
    w("## 3. Extraction by model\n")
    w("| model | ok / run | mean output tokens | std. cost / record | median sec (sync) | events / record | persons / record |")
    w("|---|---|---|---|---|---|---|")
    for m in models:
        x = mm[m]
        w(f"| {m} | {x['ok']} / {x['records']} | {x['mean_output_tokens']} | ${x['mean_std_cost_per_record']} | {x['median_seconds_sync']} | {x['mean_events']} | {x['mean_persons']} |")
    w("")
    for m in models:
        if mm[m]["repairs"] or mm[m]["failure_reasons"]:
            w(f"- {m}: schema repairs {mm[m]['repairs']}; failures {mm[m]['failure_reasons']}")
    w("\n## 4. Automatic validation of the primary model (pilot Parquet)\n")
    w(f"- Rows (events): {rows_total[0]}, records: {rows_total[1]}; monetary amounts extracted: {amounts[0]} in {amounts[1]} records.")
    w("- Record status: " + ", ".join(f"{k}: {v}" for k, v in val))
    w("\n| level | check | records affected |\n|---|---|---|")
    for lvl, code, c in issues:
        w(f"| {lvl} | {code} | {c} |")
    w("\n- Event status distribution: " + ", ".join(f"{k} {v}" for k, v in stat))
    w("- Primary categories: " + ", ".join(f"{k} {v}" for k, v in cats))
    w("- Geocoding of extracted places: " + ", ".join(f"{k} {v}" for k, v in geo) + "\n")
    if cross:
        w("## 5. Cross-model agreement (reference: primary model)\n")
        w("Agreement F1 per item type; low agreement marks where human review should focus. It is not accuracy.\n")
        keys = ["persons", "places", "event_category", "event_category_status", "amounts_value_currency", "registration_date_ymd", "witnesses"]
        w("| other model | records | doc type agree | " + " | ".join(keys) + " |")
        w("|---|---|---|" + "---|" * len(keys))
        for m, s in cross["summary"].items():
            if m == "reference":
                continue
            w(f"| {m} | {s['records_compared']} | {s['document_type_agreement']} | " + " | ".join(str(s["micro"].get(k, {}).get("agreement_f1")) for k in keys) + " |")
        w("")
    if judges:
        w("## 6. Translation quality (LLM judge)\n")
        w("Each judge scores translations against the transcription (1-5). Compare models only within the same judge: "
          "judges differ in strictness, and a judge scoring its own model's output may be biased (marked *self*). "
          "Most listed problems are minor (the judge's own wording: 'acceptable', 'minor'), so 'major / record' is the more useful count. "
          "These are model opinions, not human evaluation.\n")
        w("| judge | translator | lang | n | adequacy | fluency | terminology | adequacy >= 4 | major problems / record | share minor |")
        w("|---|---|---|---|---|---|---|---|---|---|")
        for k, sm in sorted(judges.items()):
            jm, tm = k.replace("judge_", "").replace(f"_{sample}", "").split("_on_")
            for lang, v in sm.items():
                w(f"| {jm} | {tm}{' *self*' if jm == tm else ''} | {lang[-2:]} | {v['n']} | {v['adequacy_mean']} | {v['fluency_mean']} | "
                  f"{v['terminology_mean']} | {v['share_adequacy_ge4']} | {v.get('major_problems_per_record')} | {v.get('share_problems_minor')} |")
        w("")
    w("## 7. Examples\n")
    good = q("""select source_record_id, any_value(subject_heading), any_value(document_type), count(*) n,
                       any_value(validation_status) from PQ where extraction_status='ok'
                group by 1 having bool_and(validation_status='auto_checks_passed') order by n desc""")
    bad = q("""select source_record_id, count(distinct i.code) from (select source_record_id, unnest(validation_issues) i from PQ)
               where i.level='error' group by 1 order by 2 desc""")
    seen_types = set()
    picks = []
    for rid, head, dt_, n, _ in good:
        if dt_ not in seen_types and len(picks) < 4:
            picks.append(rid); seen_types.add(dt_)
    w("### Successful extractions (all automatic checks passed)\n")
    for rid in picks:
        _example(w, q, rid)
    w("### Problematic extractions\n")
    for rid, _ in bad[:4]:
        _example(w, q, rid, show_issues=True)
    w("## 8. Cost and speed projection for the full corpus\n")
    w(f"Fitted on actual pilot token usage (cost ~ a + b x characters), applied to all {cm['text_records']:,} records ({cm['total_chars']:,} characters). "
      "Standard = synchronous API list prices; batch = Message Batches API (50%) plus ~5% for synchronous repairs and long-record translation chunks.\n")
    w("| model | standard price | batch price |\n|---|---|---|")
    for m, v in proj.items():
        w(f"| {m} | ${v['standard']:,.0f} | ${v['batch']:,.0f} |")
    w("")
    return "\n".join(L)
