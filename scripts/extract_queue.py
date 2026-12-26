"""Extract registers one at a time (never two processes over the same records) until a spend cap.

usage: extract_queue.py --cap 19 [--queue FILE] VOL[,VOL] VOL ...   (FILE: whitespace-separated)

Spend is summed from manifest.jsonl entries written after the queue started (the OpenRouter balance
lags). Before each register the estimate (records + characters) is scaled by actual/estimated spend so
far; a register that would cross the cap is not started. Prints 'DONE <vol> $<cost>' per register.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

from ottoman_ledger.cli import load_config, load_records, paths

ROOT = Path(__file__).resolve().parents[1]


def spent_since(manifest: Path, t0: str) -> float:
    total = 0.0
    with open(manifest, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["ts"] >= t0:
                total += r.get("cost_usd") or 0
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, required=True)
    ap.add_argument("--model", default="hy4-flash")
    ap.add_argument("--concurrency", type=int)
    ap.add_argument("--queue", help="file of whitespace-separated volume groups, run after the positional ones")
    ap.add_argument("vols", nargs="*")
    a = ap.parse_args()
    vols = [v for v in a.vols for v in v.split()] + (Path(a.queue).read_text().split() if a.queue else [])
    p = paths(load_config())
    ext = Path(p["ext"]) / a.model
    done = {f.stem for f in ext.glob("*.json")}
    recs = load_records(p)

    def estimate(group: str) -> float:  # Hy4 Flash, spot tier: ksm019 (860 records) and 100 others, 2026-12-26; not yet extracted
        ids = set(group.split(","))
        rs = [r for r in recs if r["volume_id"] in ids and r["record_id"] not in done]
        return 0.58 * sum(r["n_chars"] for r in rs) / 1e6

    t0 = dt.datetime.now(dt.timezone.utc).isoformat()
    est_sum = 0.0
    for g in vols:
        spent = spent_since(ext / "manifest.jsonl", t0)
        scale = spent / est_sum if est_sum > 0.5 else 1.0
        e = estimate(g) * scale * 1.1  # 10% margin over the observed rate
        if spent + e > a.cap:
            print(f"STOP before {g}: spent ${spent:.2f} + est ${e:.2f} > cap ${a.cap}", flush=True)
            break
        print(f"START {g} est ${e:.2f} (spent ${spent:.2f}, scale {scale:.2f})", flush=True)
        before = spent
        rc = subprocess.call([sys.executable, "-m", "ottoman_ledger.cli", "extract", "--model", a.model,
                              "--sample", f"volume:{g}", "--budget", f"{a.cap - spent:.2f}"]
                             + (["--concurrency", str(a.concurrency)] if a.concurrency else []), cwd=ROOT)
        est_sum += estimate(g)
        spent = spent_since(ext / "manifest.jsonl", t0)
        print(f"DONE {g} rc={rc} ${spent - before:.2f} total ${spent:.2f}", flush=True)
    print("QUEUE FINISHED", flush=True)


if __name__ == "__main__":
    main()
