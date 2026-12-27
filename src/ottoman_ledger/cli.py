"""Command line entry point.

  ottoman-ledger corpus                 # PDFs -> work/corpus (deterministic)
  ottoman-ledger sample                 # pilot + annotation samples
  ottoman-ledger extract --model NAME [--sample pilot|annotation|all] [--limit N]
  ottoman-ledger extract-local --sample volume:ist025 --released ottoman_ledger.parquet   # Ollama, no API key
  ottoman-ledger build --model NAME [--sample pilot] [--out FILE]
  ottoman-ledger compare --models A,B,C [--sample pilot]
  ottoman-ledger report [--sample pilot]
  ottoman-ledger annotate-export / annotate-score
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import tomllib
from pathlib import Path

from .llm import ModelSpec

ROOT = Path(__file__).resolve().parents[2]


def load_config() -> dict:
    return tomllib.loads((ROOT / "config" / "pipeline.toml").read_text(encoding="utf-8"))


def model_spec(cfg: dict, name: str) -> ModelSpec:
    m = dict(cfg["models"][name])
    return ModelSpec(name=name, **m)


def paths(cfg: dict) -> dict:
    src = Path(os.environ.get("OTTOMAN_LEDGER_SOURCES", cfg["paths"]["source_dir"])).expanduser()
    work = ROOT / cfg["paths"]["work_dir"]
    return {"src": src, "work": work, "cache": ROOT / cfg["paths"]["cache_dir"], "corpus": work / "corpus",
            "ext": work / "extractions", "out": work / "out"}


def load_records(p: dict) -> list[dict]:
    with open(p["corpus"] / "records.jsonl", encoding="utf-8") as f:
        return [json.loads(l) for l in f]


def load_volumes(p: dict) -> dict[str, dict]:
    with open(p["corpus"] / "volumes.jsonl", encoding="utf-8") as f:
        return {v["volume_id"]: v for v in map(json.loads, f)}


def select(p: dict, records: list[dict], sample: str) -> list[dict]:
    if sample == "all":
        return records
    if sample.startswith("volume:"):
        vids = set(sample.split(":", 1)[1].split(","))
        return [r for r in records if r["volume_id"] in vids]
    ids = json.loads((p["corpus"] / f"sample_{sample}.json").read_text())
    by = {r["record_id"]: r for r in records}
    return [by[i] for i in ids]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ottoman-ledger")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("corpus")
    sub.add_parser("sample")
    e = sub.add_parser("extract")
    e.add_argument("--model", required=True)
    e.add_argument("--sample", default="pilot")
    e.add_argument("--limit", type=int)
    e.add_argument("--concurrency", type=int)
    e.add_argument("--budget", type=float, help="stop starting new records at this spend in USD (default: budget_usd in the config)")
    lo = sub.add_parser("extract-local", help="small model on this computer through Ollama; no API key")
    lo.add_argument("--model", default="gemma4-e4b-local")
    lo.add_argument("--sample", required=True)
    lo.add_argument("--released", required=True, help="the released Parquet file, for worked examples")
    lo.add_argument("--hours", type=float, help="stop after this many hours; run again to go on")
    lo.add_argument("--limit", type=int)
    bs = sub.add_parser("batch-submit")
    bs.add_argument("--model", required=True)
    bs.add_argument("--sample", default="pilot")
    bc = sub.add_parser("batch-collect")
    bc.add_argument("--model", required=True)
    bc.add_argument("--sample", default="pilot")
    sub.add_parser("dedupe")
    g = sub.add_parser("geocode")
    g.add_argument("--model", required=True)
    g.add_argument("--sample", default="pilot")
    b = sub.add_parser("build")
    b.add_argument("--model", required=True, help="comma-separated: each record comes from the first model that has it")
    b.add_argument("--sample", default="pilot")
    b.add_argument("--out")
    b.add_argument("--append-to", metavar="PARQUET", help="add the selected registers to this released file")
    c = sub.add_parser("compare")
    c.add_argument("--models", required=True)
    c.add_argument("--sample", default="pilot")
    r = sub.add_parser("report")
    r.add_argument("--sample", default="pilot")
    r.add_argument("--model")
    sub.add_parser("annotate-export")
    s = sub.add_parser("annotate-score")
    s.add_argument("--model", required=True)
    s.add_argument("--gold", default=None)
    args = ap.parse_args(argv)
    cfg = load_config()
    p = paths(cfg)

    if args.cmd == "corpus":
        from .corpus import build_corpus

        s = build_corpus(p["src"], p["corpus"], p["cache"])
        print(json.dumps({k: v for k, v in s.items() if k != "per_volume"}, indent=1))
    elif args.cmd == "sample":
        from .sample import annotation_sample, pilot_sample

        recs, vols = load_records(p), load_volumes(p)
        pilot = pilot_sample(recs, vols)
        ann = annotation_sample(recs, vols, {r["record_id"] for r in pilot}, n_total=520)
        (p["corpus"] / "sample_pilot.json").write_text(json.dumps([r["record_id"] for r in pilot], indent=0))
        (p["corpus"] / "sample_annotation.json").write_text(json.dumps([r["record_id"] for r in ann], indent=0))
        print(f"pilot={len(pilot)} annotation={len(ann)}")
    elif args.cmd == "extract":
        from .extract import run_all

        recs = select(p, load_records(p), args.sample)
        if args.limit:
            recs = recs[: args.limit]
        spec = model_spec(cfg, args.model)
        res = asyncio.run(run_all(spec, recs, load_volumes(p), p["ext"], args.concurrency or cfg["extraction"]["concurrency"],
                                  budget_usd=args.budget if args.budget is not None else cfg["extraction"].get("budget_usd")))
        ok = sum(1 for x in res if x["status"] == "ok")
        cost = sum(x["usage"]["cost_usd"] for x in res if x.get("usage"))
        skipped = sum(1 for x in res if x["status"] == "skipped_budget")
        print(f"{spec.name}: ok={ok}/{len(res)} skipped_budget={skipped} cost_this_set=${cost:.2f}")
    elif args.cmd == "extract-local":
        from .local import EXAMPLES, LocalExtractor, Memory, run_queue

        m = cfg["local_models"][args.model]
        everything = load_records(p)
        recs = select(p, everything, args.sample)[: args.limit]
        made = EXAMPLES.read_text(encoding="utf-8")
        everything = [r for r in everything if f'"{r["record_id"]}"' in made]  # the run lasts days: keep only what it needs in memory
        ex = LocalExtractor(args.model, m["model"], Memory(Path(args.released), m["examples"], records=everything), p["ext"], m["num_ctx"])
        print(json.dumps(run_queue(ex, recs, load_volumes(p), args.hours)))
    elif args.cmd == "batch-submit":
        from .batch import submit

        print(json.dumps(submit(model_spec(cfg, args.model), select(p, load_records(p), args.sample), load_volumes(p), p["ext"])))
    elif args.cmd == "batch-collect":
        from .batch import collect

        print(json.dumps(collect(model_spec(cfg, args.model), select(p, load_records(p), args.sample), load_volumes(p), p["ext"])))
    elif args.cmd == "dedupe":
        from .dedupe import run

        print(json.dumps(run(p["corpus"])))
    elif args.cmd == "geocode":
        from .geocode import Gazetteer

        recs = select(p, load_records(p), args.sample)
        places = []
        for r in recs:
            f = next((f for m in args.model.split(",") if (f := p["ext"] / m / f"{r['record_id']}.json").exists()), None)
            if f:
                x = json.loads(f.read_text())
                if x.get("extraction"):
                    places += [dict(pl, _court=r["volume_id"][:3]) for pl in x["extraction"]["places"]]
        print(json.dumps(Gazetteer.load().populate(places)))
    elif args.cmd == "build":
        from .build import build_parquet

        out = Path(args.out) if args.out else p["out"] / f"ottoman_ledger_{args.sample}_{args.model}.parquet"
        info = build_parquet(select(p, load_records(p), args.sample), load_volumes(p),
                             [p["ext"] / m for m in args.model.split(",")], out, cfg,
                             Path(args.append_to) if args.append_to else None)
        print(json.dumps(info, indent=1))
    elif args.cmd == "compare":
        from .crossmodel import compare

        recs = select(p, load_records(p), args.sample)
        res = compare(recs, [p["ext"] / m for m in args.models.split(",")])
        (p["out"]).mkdir(parents=True, exist_ok=True)
        (p["out"] / f"crossmodel_{args.sample}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        print(json.dumps(res["summary"], indent=1))
    elif args.cmd == "report":
        from .report import pilot_report

        print(pilot_report(p, cfg, args.sample, args.model or cfg["extraction"]["primary_model"]))
    elif args.cmd == "annotate-export":
        from .annotate import export_packets

        recs = select(p, load_records(p), "annotation")
        print(export_packets(recs, load_volumes(p), p["ext"] / cfg["extraction"]["primary_model"], ROOT / "annotation" / "packets"))
    elif args.cmd == "annotate-score":
        from .annotate import score

        gold = Path(args.gold) if args.gold else ROOT / "annotation" / "gold"
        print(json.dumps(score(gold, p["ext"] / args.model), indent=1))


if __name__ == "__main__":
    main()
