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


def test_a_quarter_of_another_city_is_not_put_in_istanbul():
    f = geocode.in_other_city
    assert f("Mahmiye-i Edirne’de Sultan Selim mahallesinde sâkin iken vefât eden", "Sultan Selim", "mahalle")
    assert f("medîne-i Filibe mahallâtından Câmi‘-i Kebîr mahallesinde sâkine", "Câmi‘-i Kebîr mahallesinde", "mahalle")
    assert not f("mahmiye-i İstanbul’da Edirnekapısı kurbünde Keçeci Pîrî mahallesi ahâlîsinden", "Keçeci Pîrî mahallesi", "mahalle")
    assert not f("mahrûse-i Edirne’de meclis-i şer‘de mahmiye-i İstanbul’da Hobyar mahallesinde", "Hobyar", "mahalle")
    assert not f("Edirne’de sâkin", "Edirne", "city")
    said = "medîne-i mezkûrede vâki‘ Sarâchâne Çarşısı derûnunda"
    assert f("medîne-i Filibe’de sâkin iken " + said, "Sarâchâne Çarşısı", "market")
    assert not f("medîne-i Filibe’den gelip İstanbul’da sâkin iken " + said, "Sarâchâne Çarşısı", "market")
