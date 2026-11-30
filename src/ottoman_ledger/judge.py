"""Translation quality evaluation with a different model as judge (LLM-as-judge).

The judge sees the transcription and one translation, and returns adequacy / fluency /
terminology scores (1-5) plus a list of concrete errors. Scores are model opinions, reported
separately from human-measured accuracy; judge and translator are always different models.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from .llm import Client, ModelSpec, parse_json_text, with_retries

JUDGE_SYSTEM = """You are an expert in Ottoman Turkish (Arabic-script documents transcribed into Latin letters), Ottoman legal terminology, modern Turkish and English. You evaluate a translation of an Ottoman court record against its transcription.

Score 1-5 (5 best):
- adequacy: every statement of the source is rendered, nothing added, meaning correct (names, numbers, legal acts, who did what to whom)
- fluency: natural, grammatical target language
- terminology: legal/financial/administrative terms rendered correctly; untranslatable terms kept with a short gloss rather than a misleading modern equivalent

List concrete problems with type in {omission, addition, mistranslation, number_error, name_error, terminology, epistemic_status} - epistemic_status = an allegation or order rendered as an established fact, or vice versa. Quote the source passage for each problem.

Return JSON only: {"adequacy": int, "fluency": int, "terminology": int, "problems": [{"type": str, "source": str, "translation": str, "comment": str}], "overall_comment": str}"""


async def judge_one(client: Client, source: str, translation: str, lang: str) -> dict:
    user = f"TARGET LANGUAGE: {lang}\n\nTRANSCRIPTION:\n{source}\n\nTRANSLATION:\n{translation}"
    r = await with_retries(lambda: client.complete(JUDGE_SYSTEM, user, None))
    try:
        d = parse_json_text(r.text)
    except Exception as e:  # noqa: BLE001
        d = {"error": f"unparseable judge output: {e}"}
    d["_usage"] = {"input_tokens": r.input_tokens, "output_tokens": r.output_tokens, "cost_usd": r.cost_usd,
                   "cache_read_tokens": r.cache_read_tokens, "cache_write_tokens": r.cache_write_tokens}
    return d


async def judge_set(judge_spec: ModelSpec, records: list[dict], ext_dir: Path, out_file: Path, concurrency: int = 6) -> list[dict]:
    client = Client(judge_spec)
    sem = asyncio.Semaphore(concurrency)
    done = json.loads(out_file.read_text()) if out_file.exists() else {}

    async def one(rec):
        key = rec["record_id"]
        if key in done:
            return
        f = ext_dir / f"{key}.json"
        if not f.exists():
            return
        x = json.loads(f.read_text(encoding="utf-8"))
        if x.get("status") != "ok":
            return
        async with sem:
            res = {}
            for lang, fld in (("English", "translation_en"), ("modern Turkish", "translation_tr")):
                res[fld] = await judge_one(client, rec["text"], x["extraction"][fld], lang)
            done[key] = res

    await asyncio.gather(*(one(r) for r in records))
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(done, ensure_ascii=False, indent=1))
    return done


def summarize(judged: dict) -> dict:
    out = {}
    for fld in ("translation_en", "translation_tr"):
        vals = [v[fld] for v in judged.values() if fld in v and "adequacy" in v[fld]]
        if not vals:
            continue
        probs = [p for v in vals for p in v.get("problems", [])]
        from collections import Counter

        out[fld] = {
            "n": len(vals),
            "adequacy_mean": round(sum(v["adequacy"] for v in vals) / len(vals), 2),
            "fluency_mean": round(sum(v["fluency"] for v in vals) / len(vals), 2),
            "terminology_mean": round(sum(v["terminology"] for v in vals) / len(vals), 2),
            "share_adequacy_ge4": round(sum(v["adequacy"] >= 4 for v in vals) / len(vals), 3),
            "problems_per_record": round(len(probs) / len(vals), 2),
            "problem_types": dict(Counter(p.get("type") for p in probs).most_common()),
            "judge_cost_usd": round(sum(v["_usage"]["cost_usd"] for v in vals), 2),
        }
    return out
