"""Rent one GPU on RunPod and serve an open model with vLLM for `ottoman-ledger extract`.

usage: gpu_pod.py up [--gpu ID] [--minutes 75] [--datacenter ID] | wait | log [N] | down

`up` writes work/pod.json (pod id, endpoint, key); `eval "$(python scripts/gpu_pod.py env)"` exports POD_BASE_URL and
POD_API_KEY for the extract command. The pod deletes itself when the server exits or the time is up, and RunPod stops
it a few minutes later in any case. Only the pod in work/pod.json is ever touched. Key: RUNPOD_API_KEY.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import secrets
import sys
import time
from pathlib import Path

import httpx

API = "https://api.runpod.io/v2"
STATE = Path(__file__).resolve().parents[1] / "work" / "pod.json"
IMAGE = "vllm/vllm-openai:v0.32.0-cu129"
MODEL, SERVED = "google/gemma-4-26B-A4B-it", "gemma-4-26b-a4b"


def client() -> httpx.Client:
    return httpx.Client(headers={"Authorization": f"Bearer {os.environ['RUNPOD_API_KEY']}"}, timeout=40)


def up(a):
    if STATE.exists():
        sys.exit(f"{STATE} exists: run `down` first")
    rev = httpx.get(f"https://huggingface.co/api/models/{MODEL}").json()["sha"]
    key = secrets.token_urlsafe(32)
    serve = (f"vllm serve {MODEL} --revision {rev} --tokenizer-revision {rev} --served-model-name {SERVED} --host 0.0.0.0 "
             f"--port 8000 --dtype bfloat16 --max-model-len 40960 --max-num-seqs {a.seqs} --gpu-memory-utilization 0.95 "
             """--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}' """
             """--structured-outputs-config '{"backend":"xgrammar","disable_any_whitespace":true}' --api-key "$POD_KEY" """)
    script = ("pip uninstall -y -q torchcodec >/dev/null 2>&1\n"  # built for another CUDA; vLLM fails on importing it
              f"timeout {a.minutes * 60} {serve} 2>&1 | tee /tmp/vllm.log\nsleep 90\n")
    stop = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=a.minutes + 5)
    body = {"name": "ottoman-ledger", "image": IMAGE, "entrypoint": ["bash", "-c"], "cmd": [script], "disk": 90,
            "ports": ["8000/http"], "env": {"POD_KEY": key}, "cloud": "SECURE",
            "gpu": {"id": a.gpu, "count": 1, "minCudaVersion": "12.9"},
            "restarts": {"policy": "NEVER", "terminateOnExit": True}, "stopAt": stop.strftime("%Y-%m-%dT%H:%M:%SZ")}
    if a.datacenter:
        body["dataCenterIds"] = [a.datacenter]
    with client() as c:
        r = c.post(f"{API}/pods", json=body)
    if r.status_code != 201:
        sys.exit(f"HTTP {r.status_code} {r.text[:400]}")
    p = r.json()
    STATE.write_text(json.dumps({"id": p["id"], "key": key, "revision": rev, "gpu": a.gpu, "cost": p.get("cost"),
                                 "datacenter": p.get("dataCenterId"), "created": time.time(),
                                 "url": f"https://{p['id']}-8000.proxy.runpod.net"}))
    STATE.chmod(0o600)
    print(p["id"], a.gpu, p.get("dataCenterId"), p.get("cost"))


def wait(st):
    while True:
        try:
            if httpx.get(st["url"] + "/health", timeout=10).status_code == 200:
                print(f"READY after {(time.time() - st['created']) / 60:.1f} min")
                return
        except httpx.HTTPError:
            pass
        with client() as c:
            r = c.get(f"{API}/pods/{st['id']}")
        if r.status_code == 404 or (r.status_code == 200 and r.json().get("status") in ("TERMINATED", "EXITED", "STOPPED")):
            sys.exit(f"pod is gone: {r.text[:200]}")
        time.sleep(10)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["up", "wait", "log", "env", "down"])
    ap.add_argument("n", nargs="?", type=int, default=40)
    ap.add_argument("--gpu", default="NVIDIA A100-SXM4-80GB")
    ap.add_argument("--minutes", type=int, default=75)
    ap.add_argument("--seqs", type=int, default=128)
    ap.add_argument("--datacenter")
    a = ap.parse_args()
    if a.cmd == "up":
        return up(a)
    st = json.loads(STATE.read_text())
    if a.cmd == "wait":
        wait(st)
    elif a.cmd == "env":
        print(f"export POD_BASE_URL={st['url']}/v1 POD_API_KEY={st['key']}")
    elif a.cmd == "log":
        with client() as c:
            r = c.get(f"{API}/pods/{st['id']}/logs", params={"tail": a.n})
        print(r.status_code, r.text[-6000:].replace(st["key"], "***"))
    else:
        with client() as c:
            r = c.delete(f"{API}/pods/{st['id']}")
        print("deleted" if r.status_code in (200, 204, 404) else f"HTTP {r.status_code} {r.text[:200]}")
        if r.status_code in (200, 204, 404):
            STATE.unlink()


if __name__ == "__main__":
    main()
