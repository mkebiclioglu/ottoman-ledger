"""Stores the hand-made worked examples of data/local_examples.jsonl as extractions of 'claude-opus-5-6', so that extraction_model tells
them apart from the records of the local model. `extract-local` leaves these records out.

    .venv/bin/python scripts/local_examples.py     # writes work/extractions/claude-opus-5-6/*.json
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ottoman_ledger.cli import load_config, load_records, load_volumes, paths  # noqa: E402
from ottoman_ledger.local import EXAMPLES, LOCAL_VERSION, assemble, faults  # noqa: E402

MODEL = "claude-opus-5-6"

if __name__ == "__main__":
    p = paths(load_config())
    made = {m["record_id"]: m["answer"] for m in map(json.loads, EXAMPLES.read_text(encoding="utf-8").splitlines())}
    volumes, out = load_volumes(p), p["ext"] / MODEL
    out.mkdir(parents=True, exist_ok=True)
    for r in load_records(p):
        if r["record_id"] not in made:
            continue
        a = made[r["record_id"]]
        x = assemble(a, r, volumes[r["volume_id"]])
        for e in x["events"]:
            e["model_confidence"] = 0.95  # as in hand_records.py
        res = {"record_id": r["record_id"], "text_sha256_16": r["text_sha256_16"], "prompt_version": LOCAL_VERSION, "model_name": MODEL,
               "model": MODEL, "effort": None, "split_mode": False, "call_mode": "hand", "constrained": False, "status": "ok", "errors": [],
               "schema_repairs": [], "usage": {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "calls": 0, "seconds": 0},
               "faults": faults(r, a["tr"], a["en"]), "extraction": x, "finished_at": dt.datetime.now(dt.timezone.utc).isoformat()}
        (out / f"{r['record_id']}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        print(r["record_id"], res["faults"] or "ok")
