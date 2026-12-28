"""The spending limit of scripts/label_api.py. No network."""

import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import label_api as api  # noqa: E402

M = "claude-sonnet-5-6"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    recs = {f"x-{n:05d}": {"record_id": f"x-{n:05d}", "n_chars": 5000, "text": "a" * 5000} for n in range(40)}
    monkeypatch.setattr(api, "ROOT", tmp_path)
    monkeypatch.setattr(api.label, "corpus", lambda v: recs)
    monkeypatch.setattr(api.label, "done", lambda i: False)
    monkeypatch.setattr(api.label, "request", lambda r: f"@@ {r['record_id']}\n{r['text']}")
    sent = []

    class Usage(SimpleNamespace):
        def model_dump(self):
            return vars(self)

    def create(requests):
        sent.append(requests)
        if getattr(create, "fail", False):
            raise ConnectionError
        return SimpleNamespace(id=f"b{len(sent)}")

    warm = Usage(input_tokens=1, output_tokens=0, cache_creation_input_tokens=3000, cache_read_input_tokens=0)
    c = SimpleNamespace(messages=SimpleNamespace(create=lambda **k: SimpleNamespace(usage=warm), batches=SimpleNamespace(create=create)))
    monkeypatch.setattr(api, "client", lambda retries=4: c)
    return SimpleNamespace(sent=sent, create=create, ids=lambda: [i for k in api.ledger() if (api.ROOT / "jobs" / f"{k}.json").exists() for p in api.job(k)["requests"].values() for i in p])


def test_cost_of_a_batched_answer():
    u = {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cache_read_input_tokens": 1_000_000, "cache_creation_input_tokens": 1_000_000}
    assert api.cost(M, u) == pytest.approx((2 + 10 + 0.1 + 4) / 2)
    assert api.cost(M, u, batch=False) == pytest.approx(16.1)


def test_a_wave_stays_within_its_own_limit_and_the_budget(fake, monkeypatch):
    api.send(M, "x", 0.5, "low", [], False)
    spent, open_ = api.committed(api.ledger())
    assert 0 < spent + open_ <= 0.5 and fake.sent
    monkeypatch.setattr(api, "BUDGET", spent + open_ + 0.01)
    api.send(M, "x", 50, "low", [], False)
    assert len(fake.sent) == 1  # nothing fits any more


def test_records_under_way_are_not_sent_twice(fake, monkeypatch):
    ticks = iter(range(100))
    real = api.dt.datetime
    monkeypatch.setattr(api.dt, "datetime", type("D", (real,), {"now": classmethod(lambda c, tz=None: real(2026, 1, 1, 0, 0, next(ticks) % 60, tzinfo=tz))}))
    api.send(M, "x", 0.5, "low", [], False)
    api.send(M, "x", 0.5, "low", [], False)
    assert len(fake.sent) == 2 and len(fake.ids()) == len(set(fake.ids()))


def test_an_interrupted_wave_keeps_its_reservation(fake):
    fake.create.__dict__["fail"] = True
    with pytest.raises(ConnectionError):
        api.send(M, "x", 0.5, "low", [], False)
    assert [e["state"] for e in api.ledger().values()] == ["settled", "intent"]
    assert api.committed(api.ledger())[1] > 0


def test_settling_replaces_the_reservation(fake):
    api.write("k", "intent", reserved=5.0)
    api.write("k", "sent", batch="b")
    assert api.committed(api.ledger()) == (0, 5.0)
    api.write("k", "settled", usd=1.25)
    assert api.committed(api.ledger()) == (1.25, 0)


def test_hold_stops_sending(fake):
    api.hold(["reason"])
    with pytest.raises(SystemExit):
        api.send(M, "x", 0.5, "low", [], False)
    assert not fake.sent


def test_alarms():
    e, ok = {"reserved": 2.0}, Counter(end_turn=10)
    assert api.alarms(e, 1.0, 10, ok, 60, 58, 4000) == []
    assert len(api.alarms(e, 2.5, 10, Counter(end_turn=7, max_tokens=3), 60, 30, 0)) == 4


def test_every_request_starts_with_the_same_cached_instructions(fake):
    api.send(M, "x", 0.5, "low", [], False)
    heads = {json.dumps(r["params"]["system"]) for r in fake.sent[0]}
    assert len(heads) == 1 and '"ttl": "1h"' in heads.pop()
    s = api.system_text()
    assert "## The answer" in s and "## Example" in s and "label.py" not in s and "work/label" not in s and "Final report" not in s
