from ottoman_ledger import geocode


def test_two_runs_do_not_erase_each_other(tmp_path, monkeypatch):
    monkeypatch.setattr(geocode, "GAZ_FILE", tmp_path / "gazetteer.json")
    first = geocode.Gazetteer({})
    first.data["a|city"] = {"qid": "Q1"}
    first.save()
    one, two = geocode.Gazetteer.load(), geocode.Gazetteer.load()
    one.data["b|city"] = {"qid": "Q2"}
    two.data["a|city"] = {"qid": None}
    one.save()
    two.save()
    assert geocode.Gazetteer.load().data == {"a|city": {"qid": None}, "b|city": {"qid": "Q2"}}
