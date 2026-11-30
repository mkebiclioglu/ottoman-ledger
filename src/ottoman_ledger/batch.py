"""Batch API path (50% of standard token prices; stacks with prompt caching).

  submit  -> one Message Batch with every record not yet cached as ok; the batch id and the
             custom_id -> record_id map are stored in work/extractions/<model>/batches/<id>.json
  collect -> polls until the batch has ended, then runs every result through the same
             validation / repair / split-translation path as the synchronous runner.
Repairs and split-mode translation chunks are small and run synchronously at standard price.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import time
from pathlib import Path

import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

from .extract import SPLIT_THRESHOLD_CHARS, Extractor, user_message
from .llm import CallResult, ModelSpec, cost_of

BATCH_DISCOUNT = 0.5


def submit(spec: ModelSpec, records: list[dict], volumes: dict, out_dir: Path) -> dict:
    ex = Extractor(spec, out_dir)
    todo = [r for r in records if ex.cached(r) is None]
    if not todo:
        return {"submitted": 0}
    client = anthropic.Anthropic()
    reqs, idmap = [], {}
    for i, rec in enumerate(todo):
        cid = f"r{i:06d}"
        idmap[cid] = {"record_id": rec["record_id"], "text_sha256_16": rec["text_sha256_16"]}
        params = dict(
            model=spec.model, max_tokens=spec.max_tokens,
            system=[{"type": "text", "text": ex.system, "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
            messages=[{"role": "user", "content": user_message(rec, volumes[rec["volume_id"]], rec["n_chars"] > SPLIT_THRESHOLD_CHARS)}],
        )
        if spec.effort:
            params["output_config"] = {"effort": spec.effort}
        reqs.append(Request(custom_id=cid, params=MessageCreateParamsNonStreaming(**params)))
    batch = client.messages.batches.create(requests=reqs)
    bdir = ex.dir / "batches"
    bdir.mkdir(exist_ok=True)
    meta = {"batch_id": batch.id, "created_at": dt.datetime.now(dt.timezone.utc).isoformat(), "model": spec.model,
            "prompt_version": ex.pversion, "n_requests": len(reqs), "idmap": idmap}
    (bdir / f"{batch.id}.json").write_text(json.dumps(meta, indent=1))
    return {"submitted": len(reqs), "batch_id": batch.id}


def pending_batches(spec: ModelSpec, out_dir: Path) -> list[Path]:
    bdir = out_dir / spec.name / "batches"
    return sorted(p for p in bdir.glob("*.json") if not json.loads(p.read_text()).get("collected_at")) if bdir.exists() else []


def collect(spec: ModelSpec, records: list[dict], volumes: dict, out_dir: Path, poll_seconds: int = 60) -> dict:
    client = anthropic.Anthropic()
    by_id = {r["record_id"]: r for r in records}
    ex = Extractor(spec, out_dir)
    stats = {"ok": 0, "failed": 0, "errored": 0}
    for bfile in pending_batches(spec, out_dir):
        meta = json.loads(bfile.read_text())
        while True:
            b = client.messages.batches.retrieve(meta["batch_id"])
            if b.processing_status == "ended":
                break
            print(f"[{spec.name}] batch {b.id}: {b.request_counts.processing} processing, "
                  f"{b.request_counts.succeeded} succeeded", flush=True)
            time.sleep(poll_seconds)

        async def handle_all():
            tasks = []
            for res in client.messages.batches.results(meta["batch_id"]):
                ent = meta["idmap"].get(res.custom_id)
                rid = ent["record_id"] if isinstance(ent, dict) else ent
                rec = by_id.get(rid)
                if rec is None:
                    continue
                if isinstance(ent, dict) and ent["text_sha256_16"] != rec["text_sha256_16"]:
                    # record text changed after submission: keep the result but mark it stale so it is re-run
                    rec = dict(rec, text_sha256_16=ent["text_sha256_16"])
                vol = volumes[rec["volume_id"]]
                if res.result.type != "succeeded":
                    stats["errored"] += 1
                    err = getattr(getattr(res.result, "error", None), "type", res.result.type)
                    ex.log(rid, "batch_extract", None, "error", str(err))
                    ex.finish(rec, rec["n_chars"] > SPLIT_THRESHOLD_CHARS, None, [f"batch_{res.result.type}: {err}"], [],
                              ex.new_usage(), None, mode="batch")
                    continue
                msg = res.result.message
                u = msg.usage
                r = CallResult(text="".join(bl.text for bl in msg.content if bl.type == "text"), model=msg.model,
                               input_tokens=u.input_tokens or 0, output_tokens=u.output_tokens or 0,
                               cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                               cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
                               stop_reason=msg.stop_reason)
                r.cost_usd = cost_of(spec, r) * BATCH_DISCOUNT
                ex.log(rid, "batch_extract", r, r.stop_reason or "")
                tasks.append(ex.post_process(rec, vol, r, mode="batch"))
            sem = asyncio.Semaphore(6)

            async def guarded(t):
                async with sem:
                    return await t

            return await asyncio.gather(*(guarded(t) for t in tasks))

        for out in asyncio.run(handle_all()):
            stats["ok" if out["status"] == "ok" else "failed"] += 1
        meta["collected_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        bfile.write_text(json.dumps(meta, indent=1))
    ex.manifest.close()
    return stats
