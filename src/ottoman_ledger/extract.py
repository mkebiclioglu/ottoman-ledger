"""Stage 2: LLM translation + structured extraction, restartable and idempotent.

Each (model, record) result is cached at work/extractions/<model_name>/<record_id>.json and is
reused when the record text hash and prompt version are unchanged. Every API attempt is appended
to work/extractions/<model_name>/manifest.jsonl with token usage, cost and status.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

import yaml
from pydantic import ValidationError

from .llm import Client, ModelSpec, parse_json_text, with_retries
from .repair import PATCH_SYSTEM, apply_patch, patch_request, repair
from .schema import PROMPT_SCHEMA_VERSION, TRANSLATION_SCHEMA, RecordExtraction, api_json_schema, events_schema, facts_schema, latin_only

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


# The Latin-script grammar cannot allow the straight double quote, so a model about to open a quotation with one could only
# end the text there (10 of 860 records in ksm019). Not part of the prompt version: older records stay valid.
QUOTES_NOTE = "\n\nIn every text field, write quotation marks as \u201c \u201d (curly), never as the straight double quote."

EVENTS_REQUEST = (
    "Now write `events`: exactly {n} events, one for each act below, in this order and with these ids. Give each its own "
    "status, participants (person ids from your answer), place_ids, date_ids, amounts and assets. `evidence` is one "
    "continuous passage copied character for character from the transcription - the words that state THIS act, without "
    "\"...\". A sum of money or an asset belongs to one event only. Use depends_on_event_id to link an answer, proof, "
    "oath, finding or order to the event it rests on.\n{acts}")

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
        if spec.reminder:
            self.pversion += "+" + hashlib.sha256(spec.reminder.encode()).hexdigest()[:8]
        self.schema = api_json_schema() if spec.use_json_schema else None
        self.translation_schema = None
        if spec.constrained:
            self.schema, self.translation_schema = latin_only(api_json_schema()), latin_only(TRANSLATION_SCHEMA)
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

    def cap(self, rec: dict) -> int:
        s = self.spec
        return s.max_tokens if s.cap_base is None else min(s.max_tokens, int(s.cap_base + s.cap_per_char * rec["n_chars"]))

    async def _call(self, rec: dict, user: str, max_tokens: int | None = None):
        if self.spec.two_step:
            return await self._facts_then_events(rec["record_id"], user)
        return await with_retries(lambda: self.client.complete(self.system, user, self.schema, max_tokens=max_tokens or self.cap(rec)))

    async def _facts_then_events(self, rec_id: str, user: str):
        """Two calls merged into one answer: the facts with a list of acts, then exactly one event per act."""
        r1 = await with_retries(lambda: self.client.complete(self.system, user, facts_schema(self.schema)))
        self.log(rec_id, "facts", r1, r1.stop_reason or "")
        if r1.stop_reason != "end_turn":
            return r1
        facts = json.loads(r1.text)
        acts = facts.pop("acts_in_order")
        ask = EVENTS_REQUEST.format(n=len(acts), acts="\n".join(f"e{i}: {a}" for i, a in enumerate(acts, 1)))
        r2 = await with_retries(lambda: self.client.complete(
            self.system, ask, events_schema(self.schema, len(acts)),
            [{"role": "user", "content": user}, {"role": "assistant", "content": r1.text}]))
        for k in ("input_tokens", "output_tokens", "cache_read_tokens", "seconds", "cost_usd"):
            setattr(r2, k, getattr(r2, k) + getattr(r1, k))
        if r2.stop_reason == "end_turn":
            r2.text = json.dumps({**facts, **json.loads(r2.text)}, ensure_ascii=False)
        return r2

    async def _run(self, rec: dict, vol: dict) -> dict:
        split = rec["n_chars"] > SPLIT_THRESHOLD_CHARS
        user = self.message(rec, vol, split)
        try:
            r = await self._call(rec, user)
            self.log(rec["record_id"], "extract", r, r.stop_reason or "")
        except Exception as e:  # noqa: BLE001
            self.log(rec["record_id"], "extract", None, "error", str(e)[:500])
            return self.finish(rec, split, None, [f"api_error: {type(e).__name__}: {e}"], [], self.new_usage(), None)
        return await self.post_process(rec, vol, r, mode="sync")

    def message(self, rec: dict, vol: dict, split: bool) -> str:
        note = QUOTES_NOTE if self.spec.constrained and not self.spec.two_step else ""
        return user_message(rec, vol, split) + note + (f"\n\n{self.spec.reminder.strip()}" if self.spec.reminder else "")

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
        """Validate the first response, repair it if needed, add split-mode translations, write the cache file.
        Shared by the synchronous path and the Batch API path.

        The answer is almost the whole cost of a record, so it is asked for again only when it is unusable (cut off, or not
        JSON). Faulty fields are asked for on their own, and what is still wrong is settled by the rules in `repair`."""
        split = rec["n_chars"] > SPLIT_THRESHOLD_CHARS
        user = self.message(rec, vol, split)
        usage = self.new_usage()
        self.add_usage(usage, r)
        raw, errors = r.text, []
        if r.stop_reason == "max_tokens":
            errors.append("truncated: max_tokens reached")
        if r.stop_reason == "refusal":
            errors.append("refusal")
        parsed, errors2, repairs = self._validate(raw)
        try:
            if parsed is None and r.stop_reason != "refusal" and not self.spec.two_step:
                obj = self._object(raw) if r.stop_reason != "max_tokens" else None
                if obj is None:
                    r2 = await self._call(rec, user, self.spec.max_tokens)
                    self.add_usage(usage, r2)
                    self.log(rec["record_id"], "again", r2, r2.stop_reason or "")
                    raw, errors, repairs = r2.text, ["truncated: max_tokens reached"] if r2.stop_reason == "max_tokens" else [], ["asked_again"]
                    parsed, errors2, notes = self._validate(raw)
                    repairs += notes
                    obj = self._object(raw) if parsed is None else None
                if obj is not None:
                    parsed, notes = await self._repair_fields(rec, obj, usage)
                    repairs += notes
                    if parsed is not None:
                        errors2 = []
            errors += errors2
            if parsed is not None and split:
                tr, en = [], []
                for i, ch in enumerate(chunk_text(rec["text"])):
                    rt = await with_retries(lambda ch=ch: self.client.complete(TRANSLATE_SYSTEM, ch, self.translation_schema))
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

    @staticmethod
    def _object(raw: str) -> dict | None:
        try:
            obj = lenient_clean(parse_json_text(raw))[0]
        except Exception:  # noqa: BLE001
            return None
        return obj if isinstance(obj, dict) else None

    async def _repair_fields(self, rec: dict, obj: dict, usage: dict) -> tuple[dict | None, list[str]]:
        """Ask for the faulty fields only, then apply the deterministic rules to what is still wrong."""
        done: list[str] = []
        try:
            ask = patch_request(obj, rec["text"])
            if ask:
                p = await with_retries(lambda: self.client.complete(PATCH_SYSTEM, ask, None, max_tokens=4000))
                self.add_usage(usage, p)
                self.log(rec["record_id"], "patch", p, p.stop_reason or "")
                obj, done = apply_patch(obj, parse_json_text(p.text))
        except Exception as e:  # noqa: BLE001 - a failed patch leaves the fields to the rules below
            self.log(rec["record_id"], "patch", None, "error", str(e)[:300])
        try:
            parsed, notes = repair(obj)
        except Exception as e:  # noqa: BLE001
            return None, [f"repair failed: {type(e).__name__}: {e}"]
        if parsed is not None:
            parsed["record_ambiguity_flags"] += [f"curation (schema repair): {n}" for n in notes]
        return parsed, ([f"field_patch: {', '.join(done)}"] if done else []) + (["deterministic_schema_repair"] if notes else [])

    def finish(self, rec, split, parsed, errors, repairs, usage, raw, mode="sync", model_version=None) -> dict:
        result = {"record_id": rec["record_id"], "text_sha256_16": rec["text_sha256_16"], "prompt_version": self.pversion,
                  "model_name": self.spec.name, "model": model_version or self.spec.model, "effort": self.spec.effort,
                  "split_mode": split, "call_mode": mode, "constrained": self.spec.constrained,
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

    # warm the prompt cache with one record (the shortest: all others wait for it) before fanning out, so that
    # concurrent first requests do not each pay the full price of the system prompt
    warm = min((r for r in records if ex.cached(r) is None), key=lambda r: r["n_chars"], default=None)
    first = await one(warm) if warm else None
    rest = [r for r in records if r is not warm]
    results = ([first] if first else []) + list(await asyncio.gather(*(one(r) for r in rest)))
    ex.manifest.close()
    return results
