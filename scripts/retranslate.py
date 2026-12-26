"""Re-translate records whose translation is incomplete (one API call per chunk).

Used when a hand check finds that the model translated only part of a record (for example only a
marginal note), or that the lenient JSON parser dropped part of a translation because the model
left quoted speech unescaped. Only translation_tr / translation_en are replaced; the structured
extraction is kept. Each chunk is retried until both translations are at least half the length of
the source chunk and contain no stray non-Latin script. Logged as 'curation: ...'.

Usage: python scripts/retranslate.py <record_id> ...   Skips records already re-translated.
"""
import asyncio
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger.cli import load_config, model_spec  # noqa: E402
from ottoman_ledger.extract import TRANSLATE_SYSTEM, Extractor, chunk_text  # noqa: E402
from ottoman_ledger.llm import parse_json_text  # noqa: E402

D = ROOT / "work" / "extractions" / os.environ.get("LEDGER_MODEL", "hy4-flash")
CHUNK = 2500
FOREIGN = re.compile(r"[Ѐ-ӿ؀-ۿ฀-๿぀-ヿ㐀-鿿가-힯]")


def good(src: str, tr: str, en: str) -> bool:
    return all(len(t) >= 0.5 * len(src) and not FOREIGN.search(t) for t in (tr, en))


async def retranslate(ex: Extractor, rec: dict) -> bool:
    f = D / f"{rec['record_id']}.json"
    d = json.loads(f.read_text())
    if "retranslated" in d.get("schema_repairs", []):
        return False
    tr, en = [], []
    for ch in chunk_text(rec["text"], size=CHUNK):
        for _ in range(4):
            r = await ex.client.complete(TRANSLATE_SYSTEM, ch, None)
            ex.log(rec["record_id"], "retranslate", r, r.stop_reason or "")
            if r.stop_reason == "max_tokens":
                continue
            try:
                tj = parse_json_text(r.text)
            except Exception:  # noqa: BLE001
                continue
            if good(ch, tj.get("tr", ""), tj.get("en", "")):
                tr.append(tj["tr"]); en.append(tj["en"])
                break
        else:
            print(rec["record_id"], "FAILED; left unchanged")
            return False
    x = d["extraction"]
    x["translation_tr"], x["translation_en"] = "\n".join(tr), "\n".join(en)
    x.setdefault("record_ambiguity_flags", []).append(
        "curation: translations were incomplete (found by hand check) and were re-translated in full")
    d["schema_repairs"] = d.get("schema_repairs", []) + ["retranslated"]
    f.write_text(json.dumps(d, ensure_ascii=False))
    print(rec["record_id"], f"re-translated: {len(rec['text'])} chars -> tr {len(x['translation_tr'])}, en {len(x['translation_en'])}")
    return True


async def main(ids):
    recs = {}
    for line in open(ROOT / "work" / "corpus" / "records.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["record_id"] in ids:
            recs[r["record_id"]] = r
    ex = Extractor(model_spec(load_config(), D.name), ROOT / "work" / "extractions", 1)
    for rid in sorted(recs):
        await retranslate(ex, recs[rid])


if __name__ == "__main__":
    asyncio.run(main(set(sys.argv[1:])))
