"""Records labelled through the Message Batches API, with a hard spending limit.

    export ANTHROPIC_KEY_FILE=...                                          # a file that holds the key; it is never printed or logged
    .venv/bin/python scripts/label_api.py send claude-sonnet-5-6 ist148 --usd 5    # at most 5 dollars in this wave
    .venv/bin/python scripts/label_api.py collect [--wait]                 # fetches what is ready, checks it, stores what is right in form
    .venv/bin/python scripts/label_api.py status                           # money spent and reserved, records stored
    .venv/bin/python scripts/label_api.py reconcile                        # after a crash while sending
    .venv/bin/python scripts/label_api.py again ist148                     # checks and stores the answers once more, free of charge
    .venv/bin/python scripts/label_api.py resume                           # after a HOLD was looked into

The work is that of label.py: the same questions, answer format and checks. What keeps the cost down and bounded:

* Batches API only (half price). The one exception is a cache write of the instructions before a wave (max_tokens 0, about two cents).
* The instructions are the same bytes in every request and cached for an hour; the records come after them.
* work/api/ledger.jsonl reserves the WORST case of a wave (all input at the cache-write price, every request running to max_tokens) before
  it is sent. Settled cost + open reservations can never exceed BUDGET. At settlement the reservation is replaced by the cost of the real usage.
* A batch is created without automatic retries: a repeated request could pay twice. A crash leaves the reservation in place until `reconcile`.
* A record is sent again only if its answer could not be stored, at most TRIES times in all, with the reason.
* `collect` saves the raw answers before anything else, and stops further sending (work/api/HOLD) if answers are cut off or refused, if too
  few can be stored, if the cache is not read, or if a wave cost more than was reserved.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import label  # noqa: E402

BUDGET = float(os.environ.get("LABEL_BUDGET", 80))  # dollars, all waves and pilots in work/api/ledger.jsonl together
TRIES = 2
PART = 11000  # characters of source in one request
ROOT = Path("work/api")
# Dollars per million tokens at the standard price: input, output, cache read, cache write for one hour (27 December 2026)
PRICES = {"claude-opus-5-6": (4, 20, 0.20, 8), "claude-sonnet-5-6": (2, 10, 0.10, 4), "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.20)}
CHARS_PER_TOKEN = 1.25  # questions have 1.56 on average; lower is the careful side

INTRO = """You label court records of the Ottoman period for a research dataset. The user message is a batch in the form described below.
Reply with the answer blocks only, one for every record of the batch and in the same order: no introduction, no comments, no code fence.
An ev: line always has 9 fields, that is 8 bars, also when who and sums are empty. Check before the end that every record has its block.
The passage of an act is the clause that states it, not a whole speech: from its first word to its last word at most about 60 words.
Names stay as the record spells them in both translations, with b., bt. and v.: Âişe bt. el-Hâc Hasan, not Ayşe daughter of Hacı Hasan.
Tables in a record have bars (|) of their own: leave them out of the first and last three words, a bar only separates the fields.
The status of an act is one of the words listed below, exactly as written: a report by experts or officials is inspection_report, an order is
court_order or imperial_or_official_order, a finding of the judge is judicial_finding, and what fits none of them is other.
Roles must fit the act: who farmed out, bought, stood surety, owed or claimed. A person whose part in the act is unclear is left out.

"""


def system_text() -> str:
    """docs/labelling_guide.md without what only concerns readers who work with files."""
    g = Path("docs/labelling_guide.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    head, rest = g.split("## Storing\n", 1)
    rules = rest.split("## Rules for a batch reader\n", 1)[1]
    drop = ("* One batch at a time", "  it gets long)", "* Change no other file", "* Final report")
    rules = "\n".join(x for x in rules.split("\n") if not x.startswith(drop))
    head = head.replace("One block per record, in the file `<batch>.out.txt`, every item", "One block per record, every item")
    head = head.replace("For whoever reads a batch made by `scripts/label.py`. The batch file has", "The batch has")
    return INTRO + head.split("\n", 2)[2].strip() + "\n\n## Rules\n" + rules.rstrip() + "\n"


# ---- money ----

def cost(model: str, u: dict, batch: bool = True) -> float:
    """Dollars for the `usage` of one answer."""
    i, o, read, write = PRICES[model]
    made = u.get("cache_creation_input_tokens") or 0
    usd = (u["input_tokens"] * i + u["output_tokens"] * o + (u.get("cache_read_input_tokens") or 0) * read + made * write) / 1e6
    return usd / 2 if batch else usd


def worst(model: str, chars: int, most: int) -> float:
    """The most that one batched request can cost."""
    i, o, _, write = PRICES[model]
    return (chars / CHARS_PER_TOKEN * max(i, write) + most * o) / 1e6 / 2


def ledger() -> dict[str, dict]:
    """The last state of every wave."""
    out: dict[str, dict] = {}
    f = ROOT / "ledger.jsonl"
    for line in f.read_text(encoding="utf-8").splitlines() if f.exists() else []:
        e = json.loads(line)
        out.setdefault(e["key"], {}).update(e)
    return out


def write(key: str, state: str, **more) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    with open(ROOT / "ledger.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"key": key, "state": state, "at": dt.datetime.now(dt.timezone.utc).isoformat(), **more}, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def committed(entries: dict[str, dict]) -> tuple[float, float]:
    """Dollars spent, dollars reserved for waves that are not settled."""
    spent = sum(e["usd"] for e in entries.values() if e["state"] == "settled")
    return spent, sum(e["reserved"] for e in entries.values() if e["state"] in ("intent", "sent"))


@contextlib.contextmanager
def only_one():
    """Two runs at once could each see the same free budget."""
    ROOT.mkdir(parents=True, exist_ok=True)
    f = ROOT / "LOCK"
    try:
        os.close(os.open(f, os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        sys.exit(f"another run is working ({f}); delete the file if there is none")
    try:
        yield
    finally:
        f.unlink()


def hold(why: list[str]) -> None:
    with open(ROOT / "HOLD", "a", encoding="utf-8") as f:
        f.write("\n".join(why) + "\n")
    print("HOLD, nothing more is sent:", "; ".join(why))


def client(retries: int = 4):
    import anthropic

    key = re.search(r"sk-ant-[\w-]+", Path(os.environ["ANTHROPIC_KEY_FILE"]).read_text(encoding="utf-8"))
    return anthropic.Anthropic(api_key=key[0], max_retries=retries, timeout=120)


# ---- sending ----

def job(key: str) -> dict:
    return json.loads((ROOT / "jobs" / f"{key}.json").read_text(encoding="utf-8"))


def tries() -> tuple[Counter, dict[str, str], set[str]]:
    """How often each record was sent (pilots apart), why its last answer was not stored, and the records under way."""
    n, why, away = Counter(), {}, set()
    for key, e in ledger().items():
        if e["state"] == "void" or not (ROOT / "jobs" / f"{key}.json").exists() or (j := job(key))["pilot"]:
            continue
        ids = [i for part in j["requests"].values() for i in part]
        n.update(ids)
        if e["state"] != "settled":
            away |= set(ids)
        why |= e.get("failed", {})
    return n, why, away


def parts(records: list[dict]) -> list[list[dict]]:
    out, size = [], 0
    for r in records:
        if not out or size + r["n_chars"] > PART:
            out, size = [*out, []], 0
        out[-1].append(r)
        size += r["n_chars"]
    return out


def room(question: str, effort: str) -> int:
    """max_tokens: answers have 1.6 times the tokens of the question on average; double that, and space to think."""
    return min(128000, int(len(question) / 1.56 * 3.2) + {"low": 6000, "medium": 12000}.get(effort, 24000))


def send(model: str, volume: str, usd: float, effort: str, only: list[str], pilot: bool) -> None:
    if (ROOT / "HOLD").exists():
        sys.exit("HOLD: " + (ROOT / "HOLD").read_text(encoding="utf-8") + "look into it, then `resume`")
    n, why, away = tries()
    recs = [r for i, r in label.corpus(volume).items() if (not only or i in only) and i not in away and (pilot or (not label.done(i) and n[i] < TRIES))]
    system, reqs, ids, reserve = system_text(), [], {}, 0.0
    spent, open_ = committed(ledger())
    warm = len(system) / CHARS_PER_TOKEN * PRICES[model][3] / 1e6
    free = min(usd, BUDGET - spent - open_) - warm
    for part in parts(recs):
        q = "\n\n".join(label.request(r) + (f"\nNOTE: an earlier answer to this record was rejected: {why[r['record_id']]}" if r["record_id"] in why else "")
                        for r in part)
        most = room(q, effort)
        w = worst(model, len(system) + len(q), most)
        if reserve + w > free:
            break
        reserve += w
        cid = f"p{len(reqs):04d}"
        ids[cid] = [r["record_id"] for r in part]
        reqs.append({"custom_id": cid, "params": {
            "model": model, "max_tokens": most, "output_config": {"effort": effort},
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
            "messages": [{"role": "user", "content": q}]}})
    if not reqs:
        print(f"nothing sent: {len(recs)} records to do, {free:.2f} dollars free for this wave")
        return
    c = client()
    key = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    u = c.messages.create(**{**reqs[0]["params"], "max_tokens": 0, "messages": [{"role": "user", "content": "warm"}]}).usage.model_dump()
    write(f"{key}-warm", "settled", usd=cost(model, u, batch=False), model=model)
    if not (u.get("cache_creation_input_tokens") or u.get("cache_read_input_tokens")):
        sys.exit("the instructions were not cached: nothing sent")
    (ROOT / "jobs").mkdir(exist_ok=True)
    (ROOT / "jobs" / f"{key}.json").write_text(json.dumps(
        {"model": model, "volume": volume, "effort": effort, "pilot": pilot, "system_sha": hashlib.sha256(system.encode()).hexdigest()[:16], "requests": ids}), encoding="utf-8")
    write(key, "intent", reserved=reserve, model=model, volume=volume, n=len(reqs))
    b = client(0).messages.batches.create(requests=reqs)  # no retries: see above
    write(key, "sent", batch=b.id)
    print(f"{key} {volume} {model}: {sum(map(len, ids.values()))} of {len(recs)} records in {len(reqs)} requests, at most {reserve:.2f} dollars; "
          f"settled {spent:.2f}, reserved {open_ + reserve:.2f} of {BUDGET:.0f}")


def reconcile() -> None:
    """A wave whose sending was interrupted: was the batch created or not?"""
    entries = ledger()
    known = {e.get("batch") for e in entries.values()}
    there = [b for b in client().messages.batches.list(limit=100) if b.id not in known]
    for key, e in entries.items():
        if e["state"] != "intent":
            continue
        fit = [b for b in there if b.created_at >= dt.datetime.fromisoformat(e["at"]) - dt.timedelta(minutes=2)
               and sum(b.request_counts.model_dump().values()) == e["n"]]
        if len(fit) > 1:
            print(key, "fits several batches, the reservation stays:", [b.id for b in fit])
        elif fit:
            write(key, "sent", batch=fit[0].id)
        else:
            write(key, "void")
        print(key, "->", ledger()[key]["state"])


# ---- collecting ----

def alarms(e: dict, usd: float, results: int, stops: Counter, asked: int, stored: int, read: int) -> list[str]:
    out = []
    if usd > e["reserved"]:
        out.append(f"cost {usd:.2f}, reserved were {e['reserved']:.2f}")
    if results >= 5:
        bad = results - stops["end_turn"]
        out += [f"{bad} of {results} answers not finished: {dict(stops)}"] * (bad > 0.1 * results)
        out += ["the cache was never read"] * (read == 0)
    if asked >= 20 and stored < 0.8 * asked:
        out.append(f"only {stored} of {asked} records could be stored")
    return out


def keep(j: dict, lines: list[dict]) -> dict:
    """Checks and stores the answers of a wave. No money moves here: it can be repeated after a change of the rules."""
    p = label.paths(label.load_config())
    out = ROOT / "pilot" / f"{j['model']}-{j['effort']}" if j["pilot"] else p["ext"] / j["model"]
    vol, recs = label.load_volumes(p)[j["volume"]], label.corpus(j["volume"])
    usd, stops, sums, failed, look, stored, asked, todo = 0.0, Counter(), Counter(), {}, [], 0, 0, []
    for x in lines:
        ids, res = j["requests"][x["custom_id"]], x["result"]
        asked += len(ids)
        if res["type"] != "succeeded":
            stops[res["type"]] += 1
            failed |= {i: "" for i in ids}
            continue
        m = res["message"]
        u = m["usage"]
        one = cost(j["model"], u)
        usd += one
        stops[m["stop_reason"]] += 1
        sums.update({k: u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")})
        given = label.answers("".join(b["text"] for b in m["content"] if b["type"] == "text"))
        if m["stop_reason"] != "end_turn" and given:
            given.popitem()  # cut off in the middle
        failed |= {i: "no answer" for i in ids if i not in given}
        todo += [(recs[i], vol, given[i], out, j["model"], {
            "prompt_version": "label-api-1+" + label.LOCAL_VERSION, "model": m["model"], "effort": j["effort"],
            "usage": {"input_tokens": u["input_tokens"] // len(ids), "output_tokens": u["output_tokens"] // len(ids), "cost_usd": round(one / len(ids), 6),
                      "calls": 1, "seconds": 0}}) for i in ids if i in given]
    with ProcessPoolExecutor(4) as pool:
        for t, (ok, say) in zip(todo, pool.map(label.store, *zip(*todo), chunksize=4) if todo else ()):
            stored += ok
            if not ok:
                failed[t[0]["record_id"]] = say
            elif say:
                look.append(f"{t[0]['record_id']} {say}")
    return {"usd": usd, "stops": stops, "usage": sums, "failed": failed, "look": look, "stored": stored, "asked": asked}


def settle(key: str, e: dict, lines: list[dict]) -> None:
    j = job(key)
    usd = sum(cost(j["model"], x["result"]["message"]["usage"]) for x in lines if x["result"]["type"] == "succeeded")
    write(key, "settled", usd=usd)  # first of all: whatever goes wrong below, the money is accounted for
    k = keep(j, lines)
    sums, stops = k["usage"], k["stops"]
    write(key, "settled", usd=usd, stored=k["stored"], asked=k["asked"], failed=k["failed"], usage=dict(sums))
    (ROOT / "look").mkdir(exist_ok=True)
    (ROOT / "look" / f"{key}.txt").write_text("\n".join(k["look"]) + "\n", encoding="utf-8")
    hits = sum(1 for x in lines if x["result"]["type"] == "succeeded" and x["result"]["message"]["usage"].get("cache_read_input_tokens"))
    print(f"{key} {j['volume']} {j['model']} {j['effort']}: {k['stored']} of {k['asked']} stored, {len(k['look'])} to look at, {usd:.3f} dollars "
          f"({usd / max(k['stored'], 1):.4f} a record), {sums['output_tokens']} tokens out, {sums['input_tokens']} in; "
          f"{hits} of {len(lines)} requests read the instructions from the cache; {dict(stops)}")
    for i, s in k["failed"].items():
        print("  NOT STORED", i, s[:200])
    if why := alarms(e, usd, len(lines), stops, k["asked"], k["stored"], sums["cache_read_input_tokens"]):
        hold([f"{key}: {w}" for w in why])


def again(volume: str) -> None:
    """Every answer already paid for once more through the checks, after a change of the rules."""
    for key, e in ledger().items():
        if e["state"] == "settled" and e.get("volume") == volume and not job(key)["pilot"]:
            k = keep(job(key), [json.loads(x) for x in (ROOT / "results" / f"{key}.jsonl").read_text(encoding="utf-8").splitlines()])
            print(key, volume, k["stored"], "of", k["asked"], "stored")


def collect(wait: bool) -> None:
    while True:
        todo = {k: e for k, e in ledger().items() if e["state"] == "sent"}
        for key, e in todo.items():
            raw = ROOT / "results" / f"{key}.jsonl"
            if not raw.exists():
                b = client().messages.batches.retrieve(e["batch"])
                if b.processing_status != "ended":
                    print(key, b.processing_status, b.request_counts.model_dump(), flush=True) if not wait else None
                    continue
                raw.parent.mkdir(exist_ok=True)
                with open(raw.with_suffix(".part"), "w", encoding="utf-8") as f:
                    for x in client().messages.batches.results(e["batch"]):
                        f.write(x.model_dump_json() + "\n")
                raw.with_suffix(".part").replace(raw)
            settle(key, e, [json.loads(x) for x in raw.read_text(encoding="utf-8").splitlines()])
        if not wait or not any(e["state"] == "sent" for e in ledger().values()):
            return
        time.sleep(60)


def status() -> None:
    entries = ledger()
    spent, open_ = committed(entries)
    print(f"settled {spent:.2f}, reserved {open_:.2f}, free {BUDGET - spent - open_:.2f} of {BUDGET:.0f} dollars")
    for k, e in entries.items():
        if "volume" in e:
            print(k, e["state"], e["volume"], e["model"], f"{e.get('stored', '-')}/{e.get('asked', '-')}", f"{e.get('usd', e['reserved']):.3f}")
    if (ROOT / "HOLD").exists():
        print("HOLD:", (ROOT / "HOLD").read_text(encoding="utf-8"))


def main() -> None:
    a = argparse.ArgumentParser()
    s = a.add_subparsers(dest="do", required=True)
    x = s.add_parser("send")
    x.add_argument("model", choices=PRICES)
    x.add_argument("volume")
    x.add_argument("--usd", type=float, required=True)
    x.add_argument("--effort", default="low", choices=["low", "medium", "high"])
    x.add_argument("--only", default="", help="record ids, comma separated")
    x.add_argument("--pilot", action="store_true", help="stores under work/api/pilot, not among the extractions")
    s.add_parser("collect").add_argument("--wait", action="store_true")
    s.add_parser("again").add_argument("volume")
    for k in ("status", "reconcile", "resume"):
        s.add_parser(k)
    a = a.parse_args()
    if a.do == "status":
        return status()
    with only_one():
        if a.do == "send":
            send(a.model, a.volume, a.usd, a.effort, [i for i in a.only.split(",") if i], a.pilot)
        elif a.do == "collect":
            collect(a.wait)
        elif a.do == "again":
            again(a.volume)
        elif a.do == "reconcile":
            reconcile()
        else:
            (ROOT / "HOLD").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
