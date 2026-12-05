"""Stage 2: LLM translation + structured extraction, restartable and idempotent.

Each (model, record) result is cached at work/extractions/<model_name>/<record_id>.json and is
reused when the record text hash and prompt version are unchanged. Every API attempt is appended
to work/extractions/<model_name>/manifest.jsonl with token usage, cost and status.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import re
from pathlib import Path

import yaml
from pydantic import ValidationError

from .llm import Client, ModelSpec, parse_json_text, with_retries
from .schema import PROMPT_SCHEMA_VERSION, RecordExtraction, api_json_schema

ROOT = Path(__file__).resolve().parents[2]
PROMPT_FILE = ROOT / "prompts" / "extract_v1.md"
TERMS_FILE = ROOT / "data" / "terminology.yaml"
SPLIT_THRESHOLD_CHARS = 8000
CHUNK_CHARS = 5000


def glossary_text() -> str:
    terms = yaml.safe_load(open(TERMS_FILE, encoding="utf-8"))["terms"]
    lines = []
    for t in terms:
        v = ", ".join(t.get("variants", [])[:4])
        lines.append(f"- {t['term']}" + (f" ({v})" if v else "") + f": {t['en']} / {t['tr']}" + (" [keep]" if t.get("keep") else "")
                     + (f" - {t['note']}" if t.get("note") else ""))
    return "\n".join(lines)


def system_prompt() -> str:
    return (PROMPT_FILE.read_text(encoding="utf-8").replace("{glossary}", glossary_text())
            + "\n\n# Required JSON schema (JSON Schema draft 2020-12)\n\n"
            + json.dumps(api_json_schema(), ensure_ascii=False, separators=(",", ":")))


def prompt_version() -> str:
    import hashlib

    return PROMPT_SCHEMA_VERSION + "+" + hashlib.sha256(system_prompt().encode()).hexdigest()[:8]


def user_message(rec: dict, vol: dict, split: bool) -> str:
    rng = f"H. {vol.get('hijri_start')}-{vol.get('hijri_end')} / {vol.get('gregorian_start')}-{vol.get('gregorian_end')}"
    lines = [
        f"Court: {vol['court_name']}, register no. {vol['register_number']} ({rng}; volume range for context only - never use it to fill a date)",
        f"Record {rec['num']} [{rec['ref']}]" + (" - CROSSED OUT in the manuscript" if rec.get("cancelled") else ""),
        f"Editor heading (modern Turkish, written by the editors): {rec['heading']}",
    ]
    if rec.get("language_note"):
        lines.append(f"Editor note on language: {rec['language_note']} (written in Arabic; text below is the editors' rendering)")
    if rec.get("editor_notes"):
        lines.append("Editor footnotes: " + " | ".join(rec["editor_notes"]))
    if split:
        lines.append("\nThis record is long: set translation_tr and translation_en to the empty string \"\" "
                     "(they are produced separately). Do everything else in full.")
    lines.append("\nTRANSCRIPTION:\n" + rec["text"])
    return "\n".join(lines)


# --------------------------------------------------------------------------- repair
def lenient_clean(obj, model_cls=RecordExtraction, path="") -> tuple[object, list[str]]:
    """Drop keys that are not in the schema (recording them) so a single stray key does not
    discard an otherwise valid extraction."""
    notes: list[str] = []

    def walk(o, cls, p):
        if cls is None:
            return o
        if isinstance(o, dict):
            fields = cls.model_fields
            out = {}
            for k, v in o.items():
                if k not in fields:
                    notes.append(f"dropped unknown key {p}.{k}")
                    continue
                out[k] = walk(v, _sub_model(fields[k].annotation), f"{p}.{k}")
            return out
        if isinstance(o, list):
            return [walk(x, cls, p + "[]") for x in o]
        return o

    return walk(obj, model_cls, path), notes


def _sub_model(ann):
    import typing

    from pydantic import BaseModel

    args = typing.get_args(ann)
    cands = [ann, *args]
    for a in cands:
        if isinstance(a, type) and issubclass(a, BaseModel):
            return a
        for b in typing.get_args(a):
            if isinstance(b, type) and issubclass(b, BaseModel):
                return b
    return None


REPAIR_INSTRUCTION = ("Your previous JSON did not validate against the schema. Errors:\n{errors}\n\n"
                      "Return the corrected complete JSON object only. Do not change content that was valid.")


def chunk_text(text: str, size: int = CHUNK_CHARS) -> list[str]:
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.;:])\s+", text):
        if len(cur) + len(sent) > size and cur:
            parts.append(cur)
            cur = sent
        else:
            cur = (cur + " " + sent).strip()
    if cur:
        parts.append(cur)
    return parts


TRANSLATE_SYSTEM = (
    "You translate passages of Ottoman Turkish court records (Latin transcription) into modern Turkish and English. "
    "Translate faithfully and completely, sentence by sentence, without summarising or adding explanations. Keep "
    "personal and place names as transcribed; keep technical terms (hüccet, ikrâr, mülk, vakıf, akçe, guruş, ...) "
    "with a brief gloss in parentheses at first use. Keep editorial marks (…), ?, ( ), << >>. "
    'Return JSON only: {"tr": "...", "en": "..."}'
)


# --------------------------------------------------------------------------- runner
class Extractor:
    def __init__(self, spec: ModelSpec, out_dir: Path, concurrency: int = 4, budget_usd: float | None = None):
        self.spec = spec
        self.budget = budget_usd
        self.spent = 0.0
        self.budget_hit = False
        self.client = Client(spec)
        self.dir = out_dir / spec.name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.sem = asyncio.Semaphore(concurrency)
        self.system = system_prompt()
        self.pversion = prompt_version()
        self.schema = api_json_schema() if spec.use_json_schema else None
        self.manifest = open(self.dir / "manifest.jsonl", "a", encoding="utf-8")

    def cached(self, rec: dict) -> dict | None:
        f = self.dir / f"{rec['record_id']}.json"
        if not f.exists():
            return None
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("text_sha256_16") == rec["text_sha256_16"] and d.get("prompt_version") == self.pversion and d.get("status") == "ok":
            return d
        return None

    def log(self, rec_id: str, kind: str, r, status: str, err: str | None = None):
        self.manifest.write(json.dumps({
            "ts": dt.datetime.now(dt.timezone.utc).isoformat(), "record_id": rec_id, "kind": kind, "model": self.spec.model,
            "status": status, "input_tokens": r.input_tokens if r else 0, "output_tokens": r.output_tokens if r else 0,
            "cache_read_tokens": r.cache_read_tokens if r else 0, "cache_write_tokens": r.cache_write_tokens if r else 0,
            "cost_usd": round(r.cost_usd, 6) if r else 0, "seconds": round(r.seconds, 2) if r else 0,
            "stop_reason": r.stop_reason if r else None, "request_id": r.request_id if r else None,
            "provider": r.extra.get("provider") if r else None, "error": err,
        }, ensure_ascii=False) + "\n")
        self.manifest.flush()

    async def run_one(self, rec: dict, vol: dict) -> dict:
        hit = self.cached(rec)
        if hit:
            return hit
        async with self.sem:
            if self.budget is not None and self.spent >= self.budget:
                self.budget_hit = True
                return {"record_id": rec["record_id"], "status": "skipped_budget", "usage": self.new_usage(), "errors": []}
            res = await self._run(rec, vol)
            self.spent += res["usage"]["cost_usd"]
            return res

    async def _call(self, rec_id: str, kind: str, system: str, user: str):
        r = await with_retries(lambda: self.client.complete(system, user, self.schema))
        return r

    async def _run(self, rec: dict, vol: dict) -> dict:
        split = rec["n_chars"] > SPLIT_THRESHOLD_CHARS
        user = user_message(rec, vol, split)
        try:
            r = await self._call(rec["record_id"], "extract", self.system, user)
            self.log(rec["record_id"], "extract", r, r.stop_reason or "")
        except Exception as e:  # noqa: BLE001
            self.log(rec["record_id"], "extract", None, "error", str(e)[:500])
            return self.finish(rec, split, None, [f"api_error: {type(e).__name__}: {e}"], [], self.new_usage(), None)
        return await self.post_process(rec, vol, r, mode="sync")

    @staticmethod
    def new_usage() -> dict:
        return {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "cost_usd": 0.0,
                "seconds": 0.0, "calls": 0}

    @staticmethod
    def add_usage(usage: dict, r) -> None:
        for k in ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens"):
            usage[k] += getattr(r, k)
        usage["cost_usd"] += r.cost_usd
        usage["seconds"] += r.seconds
        usage["calls"] += 1
        prov = (r.extra or {}).get("provider")
        if prov and prov not in usage.setdefault("providers", []):
            usage["providers"].append(prov)

    async def post_process(self, rec: dict, vol: dict, r, mode: str) -> dict:
        """Validate the first response, repair once if needed, add split-mode translations, write the cache file.
        Shared by the synchronous path and the Batch API path."""
        split = rec["n_chars"] > SPLIT_THRESHOLD_CHARS
        user = user_message(rec, vol, split)
        usage = self.new_usage()
        self.add_usage(usage, r)
        raw, errors = r.text, []
        if r.stop_reason == "max_tokens":
            errors.append("truncated: max_tokens reached")
        if r.stop_reason == "refusal":
            errors.append("refusal")
        parsed, errors2, repairs = self._validate(raw)
        errors += errors2
        try:
            if errors2 and r.stop_reason != "refusal":
                msg = REPAIR_INSTRUCTION.format(errors="\n".join(errors2[:20]))
                r2 = await with_retries(lambda: self.client.complete(
                    self.system, user + "\n\n--- PREVIOUS OUTPUT ---\n" + raw[:200000] + "\n\n" + msg, self.schema))
                self.add_usage(usage, r2)
                self.log(rec["record_id"], "repair", r2, r2.stop_reason or "")
                p2, e2, rep2 = self._validate(r2.text)
                if not e2:
                    parsed, raw, errors, repairs = p2, r2.text, [], repairs + rep2 + ["llm_repair"]
                else:
                    errors = e2
            if parsed is not None and split:
                tr, en = [], []
                for i, ch in enumerate(chunk_text(rec["text"])):
                    rt = await with_retries(lambda ch=ch: self.client.complete(TRANSLATE_SYSTEM, ch, None))
                    self.add_usage(usage, rt)
                    self.log(rec["record_id"], f"translate_{i}", rt, rt.stop_reason or "")
                    try:
                        tj = parse_json_text(rt.text)
                        tr.append(tj.get("tr", "")); en.append(tj.get("en", ""))
                    except Exception as e:  # noqa: BLE001
                        errors.append(f"translation chunk {i} unparseable: {e}")
                        tr.append("[translation failed]"); en.append("[translation failed]")
                parsed["translation_tr"] = "\n".join(tr)
                parsed["translation_en"] = "\n".join(en)
        except Exception as e:  # noqa: BLE001
            errors.append(f"api_error: {type(e).__name__}: {e}")
        return self.finish(rec, split, parsed, errors, repairs, usage, raw, mode=mode, model_version=r.model)

    def finish(self, rec, split, parsed, errors, repairs, usage, raw, mode="sync", model_version=None) -> dict:
        result = {"record_id": rec["record_id"], "text_sha256_16": rec["text_sha256_16"], "prompt_version": self.pversion,
                  "model_name": self.spec.name, "model": model_version or self.spec.model, "effort": self.spec.effort,
                  "split_mode": split, "call_mode": mode,
                  "status": "ok" if parsed is not None and not errors else "failed",
                  "errors": errors, "schema_repairs": repairs, "usage": usage, "raw_output": raw if parsed is None else None,
                  "extraction": parsed, "finished_at": dt.datetime.now(dt.timezone.utc).isoformat()}
        tmp = self.dir / f"{rec['record_id']}.json.tmp"
        tmp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.dir / f"{rec['record_id']}.json")
        return result

    def _validate(self, raw: str):
        try:
            obj = parse_json_text(raw)
        except Exception as e:  # noqa: BLE001
            return None, [f"json_parse_error: {e}"], []
        try:
            return RecordExtraction.model_validate(obj).model_dump(mode="json"), [], []
        except ValidationError:
            cleaned, notes = lenient_clean(obj)
            try:
                return RecordExtraction.model_validate(cleaned).model_dump(mode="json"), [], notes
            except ValidationError as e:
                return None, [f"{'.'.join(map(str, er['loc']))}: {er['msg']}" for er in e.errors()][:30], notes


async def run_all(spec: ModelSpec, records: list[dict], volumes: dict[str, dict], out_dir: Path, concurrency: int = 4,
                  progress: bool = True, budget_usd: float | None = None) -> list[dict]:
    ex = Extractor(spec, out_dir, concurrency, budget_usd)
    done = 0
    results = []

    async def one(rec):
        nonlocal done
        res = await ex.run_one(rec, volumes[rec["volume_id"]])
        done += 1
        if progress and (done % 100 == 0 or done == len(records)):
            print(f"[{spec.name}] {done}/{len(records)} spent=${ex.spent:.2f}" + (" BUDGET STOP" if ex.budget_hit else ""), flush=True)
        return res

    # warm the prompt cache with one uncached record before fanning out, so that concurrent
    # first requests do not each pay the cache-write price
    pending = [r for r in records if ex.cached(r) is None]
    first = await one(pending[0]) if pending else None
    rest = [r for r in records if not (pending and r is pending[0])]
    results = ([first] if first else []) + list(await asyncio.gather(*(one(r) for r in rest)))
    ex.manifest.close()
    return results
