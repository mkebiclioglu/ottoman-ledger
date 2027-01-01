"""The limits of scripts/label_plan.py. No network, no `claude`."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import label_plan as plan  # noqa: E402

USE = "You are currently using your subscription to power your Claude Code usage\n\nCurrent session: {} used · resets 2pm\nCurrent week (all models): {} used · resets Jan 6"
M = "claude-opus-5-6"


def test_use_is_read_only_from_a_plan():
    assert plan.read_use(USE.format("3%", "41%")) == (3, 41)
    assert plan.read_use(USE.format("3%", "41%").replace("your subscription", "an API key")) is None
    assert plan.read_use("no figures") is None


def test_no_key_reaches_the_program():
    assert not [k for k in plan.ENV if k.startswith("ANTHROPIC_")]


@pytest.fixture
def fake(tmp_path, monkeypatch):
    recs = {f"x-{n:05d}": {"record_id": f"x-{n:05d}", "n_chars": 6000, "text": "a"} for n in range(5)}
    stored, asked = set(), []
    monkeypatch.setattr(plan, "ROOT", tmp_path)
    monkeypatch.setattr(plan.label_api, "system_text", lambda: "s")
    monkeypatch.setattr(plan.label, "load_volumes", lambda p: {"x": {}})
    monkeypatch.setattr(plan.label, "corpus", lambda v: recs)
    monkeypatch.setattr(plan.label, "done", lambda i: i in stored)
    monkeypatch.setattr(plan.label, "request", lambda r: "@@ " + r["record_id"])
    monkeypatch.setattr(plan.time, "sleep", lambda s: None)

    def store(r, vol, block, out, model, extra):
        if "bad" in block:
            return False, "bad form"
        stored.add(r["record_id"])
        return True, ""

    def ask(model, effort, q):
        asked.append(q)
        i = q.split()[1]
        bad = i == "x-00003" and "NOTE" not in q
        return {"stop_reason": "end_turn", "result": f"@@ {i}\n{'bad' if bad else 'en: x'}", "usage": {
            "input_tokens": 1, "output_tokens": 1, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}

    monkeypatch.setattr(plan.label, "store", store)
    monkeypatch.setattr(plan, "ask", ask)
    monkeypatch.setattr(plan, "use", lambda: (1, 1))
    return SimpleNamespace(stored=stored, asked=asked)


def test_a_rejected_answer_is_asked_again_with_the_reason(fake):
    plan.run(M, ["x"], "low", 2, 80, 0)
    assert len(fake.stored) == 5 and len(fake.asked) == 6
    assert "was rejected: bad form" in fake.asked[-1]


def test_nothing_is_sent_over_the_week_limit_or_without_a_plan(fake, monkeypatch):
    monkeypatch.setattr(plan, "use", lambda: (1, 80))
    plan.run(M, ["x"], "low", 2, 80, 0)
    monkeypatch.setattr(plan, "use", lambda: None)
    with pytest.raises(SystemExit):
        plan.run(M, ["x"], "low", 2, 80, 0)
    assert not fake.asked


def test_an_error_is_tried_again_and_not_counted_as_an_answer(fake, monkeypatch):
    real, n = plan.ask, []

    def once(*a):
        n.append(1)
        return {"is_error": True, "result": "usage limit"} if len(n) == 1 else real(*a)

    monkeypatch.setattr(plan, "ask", once)
    plan.run(M, ["x"], "low", 1, 80, 0)
    assert len(fake.stored) == 5
    assert "usage limit" in (json.dumps([json.loads(x) for x in (plan.ROOT / "log.jsonl").read_text().splitlines()]))
