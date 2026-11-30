"""Recover the two ist147 records that failed extraction.

- ist147-00079: one event used a status outside the schema; set it by hand from the saved
  output (no API call) and log it as curation.
- ist147-00019: the extraction parsed, but one translation chunk ran away (max_tokens). Only
  that chunk is retranslated, in smaller pieces; the rest of the record is kept.
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger.cli import load_config, model_spec  # noqa: E402
from ottoman_ledger.extract import TRANSLATE_SYSTEM, Extractor, chunk_text  # noqa: E402
from ottoman_ledger.llm import parse_json_text  # noqa: E402

D = ROOT / "work" / "extractions" / "hy4-flash"


def records():
    out = {}
    for line in open(ROOT / "work" / "corpus" / "records.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["record_id"] in ("ist147-00019", "ist147-00079"):
            out[r["record_id"]] = r
    return out


def fix_00079(ex: Extractor):
    f = D / "ist147-00079.json"
    d = json.loads(f.read_text())
    if d["status"] == "ok":
        return
    obj = parse_json_text(d["raw_output"])
    ev = obj["events"][16]
    ev["status"] = "reported_past_event"
    obj.setdefault("record_ambiguity_flags", []).append(
        "curation: event 17 status 'documentary' (not in schema) set to 'reported_past_event' "
        "(an earlier i'lam read out in court)")
    parsed, errors, repairs = ex._validate(json.dumps(obj, ensure_ascii=False))
    assert not errors, errors
    d.update(status="ok", errors=[], extraction=parsed, raw_output=None,
             schema_repairs=d.get("schema_repairs", []) + repairs + ["manual_curation"])
    f.write_text(json.dumps(d, ensure_ascii=False))
    print("00079 fixed")


async def fix_00019(ex: Extractor, rec: dict):
    f = D / "ist147-00019.json"
    d = json.loads(f.read_text())
    if d["status"] == "ok":
        return
    chunks = chunk_text(rec["text"])
    pieces = chunk_text(chunks[0], size=len(chunks[0]) // 3 + 1)
    tr, en = [], []
    for p in pieces:
        for attempt in range(3):
            r = await ex.client.complete(TRANSLATE_SYSTEM, p, None)
            ex.log(rec["record_id"], "translate_fix", r, r.stop_reason or "")
            if r.stop_reason == "max_tokens":
                continue
            try:
                tj = parse_json_text(r.text)
                tr.append(tj.get("tr", "")); en.append(tj.get("en", ""))
                break
            except Exception:  # noqa: BLE001
                continue
        else:
            raise SystemExit("chunk translation failed again")
    x = d["extraction"]
    old_tr, old_en = x["translation_tr"].split("\n"), x["translation_en"].split("\n")
    assert old_tr[0] == "[translation failed]" and old_en[0] == "[translation failed]"
    x["translation_tr"] = "\n".join([" ".join(tr)] + old_tr[1:])
    x["translation_en"] = "\n".join([" ".join(en)] + old_en[1:])
    d.update(status="ok", errors=[], schema_repairs=d.get("schema_repairs", []) + ["chunk_retranslated"])
    f.write_text(json.dumps(d, ensure_ascii=False))
    print("00019 fixed:", len(pieces), "pieces")


async def main():
    ex = Extractor(model_spec(load_config(), "hy4-flash"), ROOT / "work" / "extractions", 1)
    recs = records()
    fix_00079(ex)
    await fix_00019(ex, recs["ist147-00019"])


if __name__ == "__main__":
    asyncio.run(main())
