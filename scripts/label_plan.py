"""Records labelled through the `claude` command line program, on the plan it is logged in to; no API key and no bill per token.

    .venv/bin/python scripts/label_plan.py claude-opus-5-6 bab003,ist010 --jobs 5 --week 80
    .venv/bin/python scripts/label_plan.py claude-opus-5-6 bab003 --limit 10        # the first ten requests only

Questions, instructions, answer format and checks are those of label_api.py. Every request is a fresh `claude -p` without tools, settings or
memory, so the instructions are the same bytes each time and come from the prompt cache. Raw answers are kept in work/plan/raw.

It can be stopped and started again: a record is done when its extraction is stored. A record whose answer could not be stored is asked
again with the reason, TRIES times in all. The run waits when the five-hour limit of the plan is reached, and ends when the week's use
reaches --week percent, so that something is left for other work.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import label  # noqa: E402
import label_api  # noqa: E402

ROOT = Path("work/plan")
TRIES = 3
SESSION = 92  # percent of the five-hour limit at which no new request is started
ENV = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")} | {"CLAUDE_CODE_MAX_OUTPUT_TOKENS": "64000"}
FLAGS = ["--tools", "", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence", "--output-format", "json"]
LOCK = threading.Lock()


def read_use(text: str) -> tuple[int, int] | None:
    """Percent of the five-hour limit and of the week used, from the text of /usage; None if it is not about a plan."""
    a, b = re.search(r"Current session: (\d+)% used", text), re.search(r"Current week \(all models\): (\d+)% used", text)
    return (int(a[1]), int(b[1])) if a and b and "subscription" in text else None


def use() -> tuple[int, int] | None:
    p = subprocess.run(["claude", "-p", "/usage", *FLAGS], capture_output=True, text=True, env=ENV, cwd=ROOT, timeout=90)
    try:
        return read_use(json.loads(p.stdout)["result"])
    except (ValueError, KeyError):
        return None


def ask(model: str, effort: str, question: str) -> dict:
    p = subprocess.run(["claude", "-p", "--model", model, "--effort", effort, "--system-prompt-file", "system.txt", *FLAGS],
                       input=question, capture_output=True, text=True, env=ENV, cwd=ROOT, timeout=1800)
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {"is_error": True, "result": (p.stdout + p.stderr)[-500:]}


def log(**x) -> None:
    with LOCK, open(ROOT / "log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **x}, ensure_ascii=False) + "\n")


def one(model: str, effort: str, part: list[dict], vol: dict, out: Path, why: dict[str, str]) -> tuple[dict, dict[str, str]]:
    """One request. -> the answer of the program, and the records that could not be stored with the reason."""
    q = "\n\n".join(label.request(r) + (f"\nNOTE: an earlier answer to this record was rejected: {why[r['record_id']]}" if why.get(r["record_id"]) else "")
                    for r in part)
    a, ids = ask(model, effort, q), [r["record_id"] for r in part]
    if a.get("is_error") or a.get("stop_reason") not in ("end_turn", "max_tokens"):
        return a, {}
    raw = ROOT / "raw" / f"{ids[0]}-{time.time_ns()}.json"
    raw.write_text(json.dumps({"model": model, "effort": effort, "ids": ids, "answer": a}, ensure_ascii=False), encoding="utf-8")
    given, u, failed, look = label.answers(a["result"]), a["usage"], {}, []
    if a["stop_reason"] == "max_tokens" and given:
        given.popitem()
    used = {"input_tokens": (u["input_tokens"] + u["cache_read_input_tokens"] + u["cache_creation_input_tokens"]) // len(ids),
            "output_tokens": u["output_tokens"] // len(ids), "cost_usd": 0.0, "calls": 1, "seconds": 0}
    with LOCK:
        for r in part:
            i = r["record_id"]
            ok, say = label.store(r, vol, given[i], out, model, {"prompt_version": "label-plan-1+" + label.LOCAL_VERSION, "effort": effort,
                                                                "usage": used}) if i in given else (False, "no answer")
            if not ok:
                failed[i] = say
            elif say:
                look.append(f"{i} {say}")
        with open(ROOT / "look.txt", "a", encoding="utf-8") as f:
            f.writelines(x + "\n" for x in look)
    log(ids=ids, out=u["output_tokens"], cached=u["cache_read_input_tokens"], list_price=a.get("total_cost_usd"), ms=a.get("duration_ms"), failed=failed, look=len(look))
    return a, failed


def run(model: str, volumes: list[str], effort: str, jobs: int, week: int, limit: int) -> None:
    (ROOT / "raw").mkdir(parents=True, exist_ok=True)
    (ROOT / "system.txt").write_text(label_api.system_text(), encoding="utf-8")
    p = label.paths(label.load_config())
    vols, out = label.load_volumes(p), p["ext"] / model
    why: dict[str, str] = {}
    left, checked, errors = limit or 10**9, 0.0, 0
    with ThreadPoolExecutor(jobs) as pool:
        for turn in range(TRIES):
            todo = [(v, part) for v in volumes for part in label_api.parts([r for i, r in label.corpus(v).items() if not label.done(i)])]
            todo = todo[:left]
            left -= len(todo)
            print(f"turn {turn + 1}: {len(todo)} requests, {sum(len(x) for _, x in todo)} records", flush=True)
            away: dict = {}
            while todo or away:
                while todo and len(away) < jobs:
                    if time.time() - checked > 240:
                        now = use()
                        checked = time.time()
                        print(time.strftime("%H:%M"), "session %, week %:", now, "requests left", len(todo) + len(away), flush=True)
                        if now is None:
                            raise SystemExit("the use of the plan cannot be read: stopped, so that nothing is billed elsewhere")
                        if now[1] >= week:
                            print(f"the week's limit of {week}% is reached", flush=True)
                            return
                        if now[0] >= SESSION:
                            time.sleep(600)
                            continue
                    v, part = todo.pop(0)
                    away[pool.submit(one, model, effort, part, vols[v], out, why)] = (v, part)
                for f in wait(away, return_when=FIRST_COMPLETED)[0]:
                    v, part = away.pop(f)
                    try:
                        a, failed = f.result()
                    except subprocess.TimeoutExpired:
                        a, failed = {"is_error": True, "result": "no answer in 30 minutes"}, {}
                    why |= failed
                    for i, s in failed.items():
                        print("NOT STORED", i, s[:160], flush=True)
                    if a.get("is_error") or a.get("stop_reason") not in ("end_turn", "max_tokens"):
                        errors += 1
                        print(time.strftime("%H:%M"), "error", a.get("stop_reason"), str(a.get("result"))[:200], flush=True)
                        log(ids=[r["record_id"] for r in part], error=str(a.get("result"))[:300], stop=a.get("stop_reason"))
                        if a.get("stop_reason") != "refusal":
                            todo.append((v, part))
                        if errors > 20:
                            raise SystemExit("twenty errors in a row: stopped")
                        time.sleep(600 if "limit" in str(a.get("result")).lower() else 20)
                        checked = 0.0
                    else:
                        errors = 0
    for v in volumes:
        open_ = [i for i in label.corpus(v) if not label.done(i)]
        print(v, "stored", len(label.corpus(v)) - len(open_), "of", len(label.corpus(v)), "open:", " ".join(open_[:20]), flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("model", choices=label.READERS)
    a.add_argument("volumes")
    a.add_argument("--effort", default="low", choices=["low", "medium", "high"])
    a.add_argument("--jobs", type=int, default=4)
    a.add_argument("--week", type=int, default=80, help="percent of the week's limit at which the run ends")
    a.add_argument("--limit", type=int, default=0, help="at most this many requests")
    a = a.parse_args()
    run(a.model, a.volumes.split(","), a.effort, a.jobs, a.week, a.limit)
