"""Records read and labelled by Claude in batches, without a paid API and without a local model.

    .venv/bin/python scripts/label.py make ist025          # work/label/ist025/b001.txt ...: the records not done yet
    .venv/bin/python scripts/label.py take ist025 b001     # reads b001.out.txt, checks it, stores what is right in form
    .venv/bin/python scripts/label.py status               # how far each register is

Rules read persons, sums, dates and witnesses, as for the local model (local.py, rules.py); the reader writes the translations, the
summary and the acts in the line format of docs/labelling_guide.md. Stored as extractions of 'claude-opus-5-6'. Everything can be stopped
and resumed: a record is done when its extraction is stored.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ottoman_ledger.cli import load_config, load_volumes, paths  # noqa: E402
from ottoman_ledger.local import DOCS, KINDS, LOCAL_VERSION, PLACE_TYPES, assemble, body, faults, passage  # noqa: E402
from ottoman_ledger.rules import names, sums  # noqa: E402
from ottoman_ledger.schema import Category, EventStatus  # noqa: E402
from ottoman_ledger.validate import status_from, validate  # noqa: E402

MODEL = "claude-opus-5-6"
READERS = (MODEL, "claude-sonnet-5-6", "claude-haiku-5-5")  # a record is done when one of them has stored it (scripts/label_api.py)
BATCH = 22000  # characters of source in one batch
STATUS, CATEGORY = {s.value for s in EventStatus}, {c.value for c in Category}


@cache
def corpus(volume: str) -> dict[str, dict]:
    out = {}
    with open(paths(load_config())["corpus"] / "records.jsonl", encoding="utf-8") as f:
        for line in f:
            if f'"record_id": "{volume}-' in line:
                r = json.loads(line)
                out[r["record_id"]] = r
    return out


@cache
def extractions() -> Path:
    return paths(load_config())["ext"]


def done(i: str) -> bool:
    return any((extractions() / m / f"{i}.json").exists() for m in READERS)


def request(r: dict) -> str:
    t = r["text"]
    p = "; ".join(f"{i}={n}" for i, n in enumerate(names(t))) or "none"
    s = "; ".join(f"{i}={x['value_text']} ({x['value']:g})" for i, x in enumerate(sums(t))) or "none"
    return f"@@ {r['record_id']}\nHEADING: {r['heading']}\nRECORD: {body(t)}\nPEOPLE: {p}\nSUMS: {s}"


def make(volume: str) -> None:
    out = Path("work/label") / volume
    out.mkdir(parents=True, exist_ok=True)
    todo = [r for r in corpus(volume).values() if not done(r["record_id"])]
    waiting = {i for f in out.glob("b*.txt") if ".out" not in f.name for i in re.findall(r"^@@ (\S+)", f.read_text(encoding="utf-8"), re.M)}
    todo = [r for r in todo if r["record_id"] not in waiting]
    k, part, size = len([f for f in out.glob("b*.txt") if ".out" not in f.name]), [], 0
    for r in [*todo, None]:
        if part and (r is None or size + r["n_chars"] > BATCH):
            k += 1
            (out / f"b{k:03d}.txt").write_text("\n\n".join(map(request, part)) + "\n", encoding="utf-8")
            part, size = [], 0
        if r:
            part.append(r)
            size += r["n_chars"]
    print(volume, "records to do", len(todo), "batches", k)


def pairs(s: str, sep: str) -> list[tuple[str, str]]:
    return [tuple(x.strip() for x in p.rsplit(sep, 1)) for p in s.split(";") if sep in p]


REFS = re.compile(r"(?:\d+\s*:\s*[\w /-]+(?:,\s*|$))*")  # 0:seller, 1:buyer


def nine(c: list[str]) -> list[str]:
    """An ev line with the wrong number of bars, if it can be read in one way only: tables in the source have bars of their own, which get
    into the first and last words; or the empty sums at the end were left off."""
    if len(c) == 8 and c[5] and c[6] and c[7] and REFS.fullmatch(c[7]):
        return [*c, ""]
    if len(c) > 9 and REFS.fullmatch(c[-2]) and REFS.fullmatch(c[-1]):
        mid = c[5:-2]
        cuts = [(abs(len(a.split()) - len(b.split())), -k, a, b) for k in range(1, len(mid))
                if (a := " ".join(x for x in mid[:k] if x)) and (b := " ".join(x for x in mid[k:] if x))]
        if cuts:
            return [*c[:5], *min(cuts)[2:], *c[-2:]]
    return c


def read_answer(block: str) -> dict:
    """One answer in the line format -> the compact form that `assemble` takes. ValueError says what is wrong with it."""
    a, key = {"events": [], "more": [], "places": []}, None
    for line in block.splitlines():
        m = re.match(r"(en|tr|doc|sum|more|places|ev):\s*(.*)$", line)
        if not m:
            if key in ("en", "tr") and line.strip():
                a[key] += "\n" + line.strip()
            continue
        key, v = m[1], m[2].strip()
        if key in ("en", "tr", "doc"):
            a[key] = v
        elif key == "sum":
            a["summary"] = v
        elif key == "more":
            a["more"] = [x.strip() for x in v.split(";") if x.strip()]
        elif key == "places":
            a["places"] = [{"name": n, "type": t} for n, t in pairs(v, "=")]
        else:
            c = [x.strip() for x in v.split("|")]
            c = c if len(c) == 9 else nine(c)
            if len(c) == 9 and not c[7] and c[8] and not any(k in c[8] for k in KINDS):
                c[7], c[8] = c[8], ""  # the people written in the place of the sums
            if len(c) != 9:
                raise ValueError(f"an ev line has {len(c)} fields instead of 9: {v[:70]}")
            a["events"].append({"type": c[0], "status": c[1], "category": c[2], "en": c[3], "tr": c[4], "from": c[5], "to": c[6],
                                "who": [{"p": int(p), "role": r} for p, r in (x.split(":", 1) for x in c[7].split(",") if ":" in x)],
                                "sums": [{"n": int(n), "kind": k.strip() if k.strip() in KINDS else "other"} for n, k in (x.split(":", 1) for x in c[8].split(",") if ":" in x)]})
    wrong = [k for k in ("en", "tr", "doc", "summary") if not a.get(k)] + ([] if a["events"] else ["ev"])
    if wrong:
        raise ValueError("missing: " + ", ".join(wrong))
    bad = [f"doc {a['doc']}"] * (a["doc"] not in DOCS) + [f"place type {p['type']}" for p in a["places"] if p["type"] not in PLACE_TYPES]
    for e in a["events"]:
        bad += [f"status {e['status']}"] * (e["status"] not in STATUS) + [f"category {e['category']}"] * (e["category"] not in CATEGORY)
    if bad:
        raise ValueError("not in the lists: " + ", ".join(bad))
    return a


def answers(text: str) -> dict[str, str]:
    """The blocks of an answer file by record id."""
    given = dict(b.split("\n", 1) for b in re.split(r"^@@ |@@ (?=[a-z]{3}\d{3}-\d{5}\n)", text, flags=re.M)[1:] if "\n" in b)
    return {k.strip(): v for k, v in given.items()}


def store(r: dict, vol: dict, block: str, out: Path, model: str = MODEL, extra: dict | None = None) -> tuple[bool, str]:
    """Checks one answer and stores it in `out`. -> stored or not, and what the reader should look at."""
    i = r["record_id"]
    try:
        a = read_answer(block)
        lost = [f"{e['from']} ... {e['to']}" for e in a["events"] if not passage(r["text"], e["from"], e["to"])]
        long = [f"{e['from']} ... {e['to']}" for e in a["events"]
                if len(passage(r["text"], e["from"], e["to"], 10**6)) > max(700, len(passage(r["text"], e["from"], e["to"])))]
        half = [f"{e['from']} ... {e['to']}" for e in a["events"] if f"{e['from']} ... {e['to']}" not in lost and not passage(r["text"], e["from"], e["to"], 10**6, whole=True)]
        n = len(names(r["text"])) + len(a["more"])
        far = [str(w["p"]) for e in a["events"] for w in e["who"] if not 0 <= w["p"] < n]
        x = assemble(a, r, vol)
    except Exception as e:  # noqa: BLE001 - told to the reader, who corrects the answer
        return False, str(e)[:300]
    for e in x["events"]:
        e["model_confidence"] = 0.95  # as in hand_records.py
    f, (issues, _) = faults(r, a["tr"], a["en"]), validate(x, r, vol)
    res = {"record_id": i, "text_sha256_16": r["text_sha256_16"], "prompt_version": "label-1+" + LOCAL_VERSION, "model_name": model, "model": model,
           "effort": None, "split_mode": False, "call_mode": "batch", "constrained": False, "status": "ok", "errors": [], "schema_repairs": [],
           "usage": {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "calls": 0, "seconds": 0}, "faults": f, "extraction": x,
           "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(), **(extra or {})}
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{i}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    say = [f"{k}: {', '.join(v)}" for k, v in f.items()] + [f"passage not found: {q}" for q in lost]
    say += [f"only one end of the passage is in the record (or the last words stand before the first): {q}" for q in half]
    say += [f"passage over 700 characters, was cut: {q}" for q in long] + [f"no person number {q}" for q in far]
    say += [x_ for x_ in x["record_ambiguity_flags"] if "left out a person" in x_]
    if status_from(issues) == "auto_checks_failed":
        say += [f"{k['code']}: {k['detail'][:120]}" for k in issues if k["level"] == "error"]
    return True, "; ".join(say)


def take(volume: str, batch: str) -> None:
    p, d = paths(load_config()), Path("work/label") / volume
    asked = re.findall(r"^@@ (\S+)", (d / f"{batch}.txt").read_text(encoding="utf-8"), re.M)
    given, stored = answers((d / f"{batch}.out.txt").read_text(encoding="utf-8")), 0
    for i in asked:
        ok, say = store(corpus(volume)[i], load_volumes(p)[volume], given[i], p["ext"] / MODEL) if i in given else (False, "no answer")
        stored += ok
        if say:
            print(i, "stored, look at:" if ok else "NOT STORED:", say[:600])
    print(f"{volume} {batch}: {stored} of {len(asked)} stored")


def retake(volume: str) -> None:
    """Every answered batch again, after a change of the rules."""
    names_ = [f.name.split(".")[0] for f in sorted((Path("work/label") / volume).glob("b*.out.txt"))]
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(take, [volume] * len(names_), names_))


def status() -> None:
    for d in sorted(Path("work/label").iterdir()):
        ids = {i for f in d.glob("b*.txt") if ".out" not in f.name for i in re.findall(r"^@@ (\S+)", f.read_text(encoding="utf-8"), re.M)}
        print(d.name, sum(map(done, ids)), "of", len(ids))


if __name__ == "__main__":
    {"make": make, "take": take, "retake": retake, "status": status}[sys.argv[1]](*sys.argv[2:])
