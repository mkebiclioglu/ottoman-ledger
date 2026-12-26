"""Schema faults must be settled without asking for the whole record again."""

import asyncio
import copy
import json

from ottoman_ledger.extract import Extractor
from ottoman_ledger.llm import CallResult, ModelSpec
from ottoman_ledger.repair import apply_patch, patch_request, repair

REC = {"record_id": "tst001-00001", "text_sha256_16": "x", "text": "Mehmed b. Ali bey‘ eyledim dedikde", "n_chars": 40, "num": 1, "ref": "1a",
       "heading": "h", "volume_id": "tst001"}
VOL = {"court_name": "Test", "register_number": 1}
GOOD = {
    "document_type": "hüccet", "source_language": "ottoman_turkish", "translation_tr": "t", "translation_en": "e", "summary_en": "s",
    "persons": [{"person_id": "h1", "name_original": "Mehmed b. Ali", "name_normalized": "Mehmed b. Ali", "evidence": "Mehmed b. Ali",
                 "relations": [{"relation": "son", "target_name": "Ali", "evidence": "b. Ali"}]}],
    "events": [{"event_id": "e1", "category": "real_estate", "subcategory": "house_sale", "event_type": "sale", "status": "acknowledgement",
                "evidence_type": "acknowledgement_ikrar", "description_en": "d", "description_tr": "d", "evidence": "bey‘ eyledim", "model_confidence": 0.9}],
}


def faulty():
    x = copy.deepcopy(GOOD)
    del x["persons"][0]["relations"][0]["evidence"]
    x["events"][0]["status"] = "claim"
    return x


class FakeClient:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    async def complete(self, system, user, schema, history=None, max_tokens=None):
        self.calls.append(max_tokens)
        text, stop = self.answers.pop(0)
        return CallResult(text=text, model="m", input_tokens=1, output_tokens=1, stop_reason=stop)


def extract(tmp_path, *answers):
    ex = Extractor(ModelSpec("fake", "anthropic", "m", 0, 0, max_tokens=64000, cap_base=4000, cap_per_char=10), tmp_path)
    ex.client = FakeClient(*answers)
    return asyncio.run(ex.run_one(REC, VOL)), ex.client.calls


def test_patch_touches_only_faulty_fields():
    x = faulty()
    ask = patch_request(x, REC["text"])
    assert "persons.0.relations.0.evidence" in ask and "events.0.status" in ask
    y, done = apply_patch(x, {"persons.0.relations.0.evidence": "b. Ali", "events.0.status": "acknowledgement", "summary_en": "changed"})
    assert y == GOOD and len(done) == 2
    assert patch_request(GOOD, REC["text"]) is None


def test_rules_settle_what_a_patch_leaves():
    y, done = apply_patch(faulty(), {"events.0.status": "nonsense", "persons.0.relations.0.evidence": None})
    parsed, notes = repair(y)
    assert parsed["events"][0]["status"] == "other" and parsed["persons"][0]["relations"][0]["evidence"] == ""
    assert len(notes) == 2


def test_faulty_fields_cost_one_small_call(tmp_path):
    patch = {"persons.0.relations.0.evidence": "b. Ali", "events.0.status": "acknowledgement"}
    res, calls = extract(tmp_path, (json.dumps(faulty()), "end_turn"), (json.dumps(patch), "end_turn"))
    assert res["status"] == "ok" and calls == [4400, 4000]
    assert res["extraction"]["events"][0]["status"] == "acknowledgement"


def test_cut_answer_is_asked_again_with_the_full_limit(tmp_path):
    res, calls = extract(tmp_path, ('{"document_type": "h', "max_tokens"), (json.dumps(GOOD), "end_turn"))
    assert res["status"] == "ok" and calls == [4400, 64000]
    res, calls = extract(tmp_path / "b", ('{"docu', "max_tokens"), ('{"docu', "max_tokens"))
    assert res["status"] == "failed" and len(calls) == 2


def test_constrained_models_are_told_to_use_curly_quotes(tmp_path):
    for constrained in (True, False):
        ex = Extractor(ModelSpec("fake", "anthropic", "m", 0, 0, constrained=constrained), tmp_path)
        assert ("(curly)" in ex.message(REC, VOL, False)) is constrained
        assert ex.pversion == Extractor(ModelSpec("fake", "anthropic", "m", 0, 0), tmp_path).pversion
