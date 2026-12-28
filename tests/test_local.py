"""Rule-read facts and the assembly of a small model's compact answer (no model is called)."""

from ottoman_ledger.local import assemble, body, faults, load_glossary, markers, modern, passage, quote_in, with_father, words_for
from ottoman_ledger.rules import names, sums, witnesses
from ottoman_ledger.schema import RecordExtraction

TEXT = ("Mahmiye-i İstanbul’da sâkin müteveffâ Osman Ağa b. Ali’nin zevcesi Hadice bt. Mehmed nâm hatun meclis-i şer‘de Yani v. Yorgi nâm "
        "zimmî mahzarında zevcim Osman’a dört bin beş yüz guruş deyni vardır deyü da‘vâ eyledi. Fî 3 Muharrem sene 1180. "
        "Şuhûdu’l-hâl: Mehmed Ağa b. Ahmed, İsmail Çelebi b. Ali, ve gayruhum.")
REC = {"record_id": "x-1", "text": TEXT, "heading": "", "n_chars": len(TEXT)}
VOL = {"hijri_start": 1179, "hijri_end": 1180}


def test_witnesses():
    assert witnesses(TEXT) == ["Mehmed Ağa b. Ahmed", "İsmail Çelebi b. Ali"]
    assert witnesses("Fî 3 Muharrem sene 1180.") == []


def test_sums():
    assert [(s["value"], s["currency_normalized"]) for s in sums(TEXT)] == [(4500.0, "kurus")]
    assert sums("bir akçe ve bir habbe hakkım yokdur") == []
    assert [s["value"] for s in sums("beher şehr dörder guruşa")] == [4.0]
    assert [s["value"] for s in sums("25 kıyye, fî 16 meblağ 400")] == [400.0]


def test_markers_stand_beside_the_name():
    assert markers(TEXT, "Osman Ağa b. Ali")[0] == ["deceased"]
    assert markers(TEXT, "Yani v. Yorgi")[0] == ["zimmi"]
    assert markers(TEXT, "Hadice bt. Mehmed")[0] == []


def test_quote_is_cut_to_what_the_source_has():
    assert quote_in(TEXT, "dört bin beş yüz guruş deyni vardır") == "dört bin beş yüz guruş deyni vardır"
    assert quote_in(TEXT, "zevcim Osman’a dört bin beş yüz guruş deyni olduğunu söyleyip ayrıldı ve gitti").startswith("zevcim Osman’a dört bin")
    assert quote_in(TEXT, "bu sözler kaynakta hiç geçmiyor") == ""


def test_names():
    assert names(TEXT) == ["Osman Ağa b. Ali", "Hadice bt. Mehmed", "Yani v. Yorgi"]
    assert names("Mehmed Ağa mahallesinde sâkin Molla Hasan b. Ahmed ve Ahmed Efendi nâm kimesneler") == ["Molla Hasan b. Ahmed", "Ahmed Efendi"]


def test_passage_from_first_and_last_words():
    assert passage(TEXT, "zevcim Osman’a dört", "deyni vardır deyü") == "zevcim Osman’a dört bin beş yüz guruş deyni vardır deyü"
    assert passage(TEXT, "zevcim Osmana dort", "bu yok ki").startswith("zevcim Osman’a dört bin")  # end not found: to the end of the clause
    assert passage(TEXT, "hiç yok böyle", "bu yok ki") == ""


def test_body_leaves_out_what_rules_read():
    long = "Yani v. Yorgi nâm zimmî ikrâr eyledi. " * 8 + "Fî 3 Muharrem sene 1180. Şuhûdu’l-hâl: Mehmed Ağa b. Ahmed."
    assert body(long).endswith("ikrâr eyledi.")


def test_glossary_words_of_the_record():
    w = words_for("mezbûr İbrahim Bey bundan akdem fevt olup", load_glossary())
    assert "akdem = before" in w and "fevt = die" in w and "mezbur = the said" in w
    assert "release from" not in w and "sale" not in w  # İbrahim, Bey


def test_modern_turkish():
    assert modern("mezbûr Ali geldi. mezbûre Hadice nâm kimesne") == "Adı geçen Ali geldi. Adı geçen Hadice adlı kişi"


def test_faults_name_what_is_missing():
    good = "The woman Hadice bt. Mehmed, wife of the late Osman Ağa b. Ali of Istanbul, claimed in court before the zimmî Yani v. Yorgi that he owed 4,500 guruş to her husband."
    f = faults(REC, good.replace("Yani v. Yorgi", "a man").replace("4,500", "4,000"), good)
    assert "en" not in f
    assert any("Yani v. Yorgi" in x for x in f["tr"]) and any("4500" in x for x in f["tr"])


def test_assemble():
    ev = {"type": "Debt claim", "status": "allegation", "category": "finance_credit_debt", "en": "Hadice claims a debt.", "tr": "Hadice alacak iddia eder.",
          "from": "zevcim Osman’a dört", "to": "guruş deyni vardır", "who": [{"p": 1, "role": "claimant"}, {"p": 2, "role": "defendant"}, {"p": 4, "role": "official"}],
          "sums": [{"n": 0, "kind": "debt"}, {"n": 7, "kind": "debt"}]}
    x = assemble({"en": "Hadice sued Yani.", "tr": "Hadice, mezbûr Yani'den davacı oldu.", "doc": "i‘lâm", "summary": "A debt claim.",
                  "more": ["Osman", "Ferhad Paşa"], "places": [{"name": "İstanbul", "type": "city"}, {"name": "Bursa", "type": "city"}], "events": [ev]}, REC, VOL)
    RecordExtraction.model_validate(x)
    assert [p["name_original"] for p in x["persons"]] == ["Osman Ağa b. Ali", "Hadice bt. Mehmed", "Yani v. Yorgi", "Osman"]  # no Ferhad Paşa in the text
    assert x["persons"][0]["religion_or_status_explicit"] == ["deceased"] and x["persons"][1]["gender_explicit"] == "female"
    assert [p["name_original"] for p in x["places"]] == ["İstanbul"]
    e = x["events"][0]
    assert e["evidence"] == "zevcim Osman’a dört bin beş yüz guruş deyni vardır"
    assert [(a["value"], a["amount_kind"]) for a in e["amounts"]] == [(4500.0, "debt")]
    assert [p["role"] for p in e["participants"]] == ["claimant", "defendant"]
    assert x["dates"][0]["hijri_day"] == 3 and x["dates"][0]["date_type"] == "registration"
    assert "adı geçen Yani" in x["translation_tr"] and "Tarih: 3 Muharrem 1180." in x["translation_tr"]
    assert x["translation_en"].endswith("Instrumental witnesses: Mehmed Ağa b. Ahmed, İsmail Çelebi b. Ali.")


def test_father_with_a_title_in_capitals():
    t = "Şerife Rafia Hanım bt. Es-Seyyid Osman nâm hatun meclis-i şer‘de takrîr-i kelâm edip"
    ev = {"type": "claim", "status": "allegation", "category": "civil_justice", "en": "x", "tr": "y", "from": "nâm hatun", "to": "kelâm edip", "who": [], "sums": []}
    x = assemble({"en": "a", "tr": "b", "doc": "other", "summary": "s", "more": [], "places": [], "events": [ev]}, {**REC, "text": t}, VOL)
    assert [p["name_original"] for p in x["persons"]] == ["Şerife Rafia Hanım bt. Es-Seyyid Osman"]


def test_goods_and_case_endings_in_an_estate():
    t = ("Muhallefâtü’l-merhûm Hasan b. Abdullahˈın terekesidir ki zikrolunur. Zümrüd küpe | 1600 Def‘a Gülistan 1 | 90 Câriye-i benâm Gül | 6000 "
         "Galataˈda Hakkâk Yusuf | 650 Yekûn | 8340")
    ev = {"type": "estate inventory", "status": "registration", "category": "inheritance_wealth", "en": "x", "tr": "y", "from": "Zümrüd küpe", "to": "Yekûn 8340",
          "who": [{"p": 0, "role": "deceased"}], "sums": []}
    x = assemble({"en": "a", "tr": "b", "doc": "tereke_inventory", "summary": "s", "more": ["Zümrüd", "Gülistan", "Gül", "Galataˈda Hakkâk Yusuf"], "places": [], "events": [ev]},
                 {**REC, "text": t}, VOL)
    listed = [p["name_original"] for p in x["persons"]]
    assert listed[0] == "Hasan b. Abdullah" and "Gül" in listed and "Zümrüd" not in listed and "Gülistan" not in listed
    assert "Hakkâk Yusuf" in listed and not any("ˈ" in n for n in listed)
    assert x["events"][0]["evidence"].endswith("Yekûn | 8340")


def test_words_before_a_name_are_not_stored_with_it():
    from ottoman_ledger.local import NOT_A_NAME
    for given, name in (("Ma‘rûz İbrahim Ağa", "İbrahim Ağa"), ("İmâmı Züfer", "Züfer"), ("Hâlâ Kasabbaşı Ali Ağa", "Kasabbaşı Ali Ağa"),
                        ("Mezbûr Rıdvan", "Rıdvan"), ("İmâm Ali", "İmâm Ali"), ("Mezbûr", "Mezbûr")):
        assert NOT_A_NAME.sub("", given) == name


def test_bars_of_a_table():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from label import nine
    from ottoman_ledger.local import passage
    head = ["a", "b", "c", "en", "tr"]
    assert nine([*head, "Minhâ Techîz ve", "Yekûn", "1888", "0:deceased, 2:creditor", ""])[5:] == ["Minhâ Techîz ve", "Yekûn 1888", "0:deceased, 2:creditor", ""]
    assert nine([*head, "Sahhu", "4383", "Hisse-i ibn", "2740", "2:heir", "3:remainder"])[5:] == ["Sahhu 4383", "Hisse-i ibn 2740", "2:heir", "3:remainder"]
    assert nine([*head, "ben müteveffâ", "matlûbumdur", "0:claimant"])[5:] == ["ben müteveffâ", "matlûbumdur", "0:claimant", ""]
    assert len(nine([*head, "from", "to", "no who", "0:x", "y"])) == 10  # not clear: stays wrong
    assert passage("Kaftan | 250 Minhâ Techîz ve tekfîn | 282 Yekûn | 1888 Bâkī | 5", "Minhâ Techîz ve", "Yekûn 1888") == "Minhâ Techîz ve tekfîn | 282 Yekûn | 1888"


def test_small_slips_of_an_answer_are_read():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from label import answers, read_answer
    head = "en: a\ntr: b\ndoc: other\nsum: s\nev: claim | allegation | civil_justice | x | y | bir iki | üç dört | "
    a = answers(f"@@ ist094-00001\n{head}| 3:official@@ ist094-00002\n{head}0:claimant | 1:claim, 2:debt\n")
    assert list(a) == ["ist094-00001", "ist094-00002"]
    assert read_answer(a["ist094-00001"])["events"][0]["who"] == [{"p": 3, "role": "official"}]
    assert [s["kind"] for s in read_answer(a["ist094-00002"])["events"][0]["sums"]] == ["other", "debt"]


def test_halves():
    from ottoman_ledger.local import halves
    for given, want in (("1,406½ guruş", "1406 ½ guruş"), ("1.406,5 kuruş", "1406 ½ kuruş"), ("616.5.", "616 ½."), ("937,5 kuruş", "937 ½ kuruş"),
                        ("58,502 and a half", "58,502 and a half"), ("1.500 kuruş", "1.500 kuruş"), ("1,500", "1,500"), ("3 Muharrem 1240.", "3 Muharrem 1240.")):
        assert halves(given) == want


def test_page_number_inside_a_sum():
    text = "deyn-i bâkī yüz doksan [120] beş guruşu müeccelen edâya, Fî 3 M sene [11]80"
    s = sums(text)
    assert [(x["value"], x["value_text"]) for x in s] == [(195.0, "yüz doksan [120] beş guruşu")]
    assert "[120]" not in body(text) and "[11]80" in body(text)


def test_agent_and_principal_are_read_by_rule():
    from ottoman_ledger.rules import names, speakers

    t = ("Âişe Hatun bt. Mustafa tarafından husûs-ı âti’l-beyanda vekîl olduğu Hâfız Numan Efendi b. Mehmed ve Ali b. Mehmed şehâdetleriyle "
         "sâbit olan es-Seyyid Rasih b. Mustafa meclis-i şer‘-i şerîfde Süleyman Ağa b. Hasan mahzarında ikrâr edip")
    n = names(t)
    s = speakers(t)
    assert s.startswith(f"{n.index('es-Seyyid Rasih b. Mustafa')} speaks as agent of {n.index('Âişe Hatun bt. Mustafa')}")
    assert s.endswith(f"in the presence of {n.index('Süleyman Ağa b. Hasan')}")
    assert speakers("Ekmekçi esnafına tenbih olundu") == ""


def test_weekday_is_not_a_name_and_ve_separates_witnesses():
    from ottoman_ledger.rules import names, witnesses

    assert names("Hanife bt. Ahmed Çarşamba günü meclise gelip") == ["Hanife bt. Ahmed"]
    assert witnesses("ketb olundu. Şuhûdü’l-hâl: Es-Seyyid Ali b. Ahmed ve Molla Mehmed ve gayruhum.") == ["Es-Seyyid Ali b. Ahmed", "Molla Mehmed"]


def test_copied_date_is_taken_out_and_invented_faith_is_a_fault():
    from ottoman_ledger import local as L

    rec = {"record_id": "x", "heading": "", "text": "Mehmed b. Ali meclis-i şer‘de Hasan b. Veli mahzarında ikrâr edip otuz üç guruş aldım dedikde "
           "mâ-vaka‘a bi’t-taleb ketb olundu ve taraflar râzı olup da‘vâdan ferâgat eylediler ve her biri diğerinin zimmetini ibrâ eyledi. Fî 17 Şa‘bân sene 1179."}
    ans = {"en": "It was written down upon request. On the twelfth day of Safer in the year one thousand.", "tr": "Yazıldı. Hayırlı Safer ayının on ikinci günü, bin yılında."}
    L.without_date(rec, ans)
    assert ans == {"en": "It was written down upon request.", "tr": "Yazıldı."}
    assert any("zimmî" in f for f in L.faults(rec, "Mehmed ve Hasan otuz üç guruş", "Mehmed, a zimmî, and Hasan, thirty-three guruş")["en"])


def test_glossary_finds_joined_articles():
    from ottoman_ledger import local as L

    w = L.words_for("husûs-ı âti’z-zikrde ma‘lûmü’l-hudûd menzil", L.load_glossary())
    assert "mentioned below" in w and "boundaries are known" in w


def test_thousands_and_a_half_in_digits():
    assert [x["value"] for x in sums("semeni olan 2.088,5 guruş ve 172,5 guruş ve 1.500 guruş")] == [2088.5, 172.5, 1500.0]
    assert sums("ki cem‘an bin iki yüz yirmi [9] bin iki yüz yirmi sekiz guruş")[0]["value"] == 1228
    assert sums("masrûfu on [-beş] bin dört yüz altmış akçeye bâliğ")[0]["value"] == 15460
    assert sums("Osman [-iki yüz] otuz guruş kıymetli")[0]["value_text"] == "[-iki yüz] otuz guruş"
    assert sums("yüz yirmi dokuz kıt‘a esedî guruşa ve bir sülüs guruşa tarafeynden")[0]["value"] == 129.33
    assert sums("üç rub‘dan altı guruş ile üç rub‘a bana îcâr")[-1]["value"] == 6.75
    assert sums("on bir guruşa bir rub‘u bana îcâr")[0]["value"] == 11
    assert sums("yüz kırk guruşun bir sülüsü bana âid")[0]["value"] == 140
    text = "nakkaşlardan Salih Beşe [b.] Mehmed ve Koca [v.] Yani ve Ali [b.] el-Hâc Musa nâm kimesneler"
    assert [with_father(text, n) for n in ("Salih Beşe", "Mehmed", "Yani", "Ali")] == [
        "Salih Beşe b. Mehmed", "Salih Beşe b. Mehmed", "Koca v. Yani", "Ali b. el-Hâc Musa"]
    assert with_father("Ali [b.] Veli ve mezbûr Veli", "Veli") == "Veli"
    assert sums("mezbûr Ali Beşe yüz guruş verip")[0]["value"] == 100 and sums("on beş guruş")[0]["value"] == 15
    assert [(s["value"], s["value_text"]) for s in sums("Macar altını sekiz guruşa ve altı guruş")] == [(8, "sekiz guruşa"), (6, "altı guruş")]
    assert [(s["value"], s["currency_normalized"]) for s in sums("iki yüz Macar altını hakkım ve on guruş")] == [(10, "kurus"), (200, "gold_coin")]
    assert [(s["value"], s["currency_normalized"]) for s in sums("yirmi dokuz guruş ile otuz beş parasını bana edâ edip")] == [(29, "kurus"), (35, "para")]
    assert [(s["value"], s["currency_normalized"]) for s in sums("cümle mâlından iki yüz kırk bin fıddî ve râyicü’l-vakt akçeyi")] == [(240000, "akce")]
    assert [(s["value"], s["currency_normalized"]) for s in sums("bin yüz aded sahîhü’l-vezn ve kâmilü’l-ayâr sikke-i haseneyi")] == [(1100, "gold_coin")]
    assert sums("ki cem‘an iki yüz bin iki yüz guruş")[0]["value"] == 200200


def test_how_registers_write_sums():
    def values(t):
        return [s["value"] for s in sums(t)]
    assert values("beşyüz guruş") == [500.0]
    assert values("172,5 guruş") == [172.5]
    assert values("2382,5 guruş") == [2382.5]
    assert values("altı guruş on para") == [6.25]
    assert values("beher bini dört guruşa") == [4.0]


def test_namesakes_and_months():
    assert "Müezzin Molla Ahmed" in names("mahalle-i mezbûrede sâkin Müezzin Molla Ahmed nâm kimesne")
    assert names("mâh-ı Ramazan’da vâki‘ oldu") == []
    assert names("sâkin Bedros v. [161] Bogos nâm zimmî") == ["Bedros v. Bogos"]


def test_the_word_sirfi_does_not_open_a_date():
    """'hakk-ı sırfı olmuşdur ... Fî 27 Şevvâl': the closing sentence stays in the body, only the date is taken off."""
    t = ("Mahmiye-i İstanbul’da sâkin Mustafa b. Ali nâm kimesne meclis-i şer‘de takrîr-i kelâm edip "
         "Gedik-i mezkûrda alâkam kalmayıp müşteri-i mezbûr Hasan Ağa’nın mülk-i müşterâsı ve hakk-ı sırfı olmuşdur dedikde "
         "ketb olundu Fî 27 Şevvâl sene 1246 Şuhûdü’l-hâl: Kethüdâ Ali Ağa.")
    assert body(t).endswith("ketb olundu")


def test_words_struck_out_in_the_register_are_not_read():
    assert [s["value"] for s in sums("üç bin <<guruşu>> beş yüz guruşu")] == [3500.0]
    assert names("kethudâları İbrahim Çelebi b. <<Halil>> Abdullah") == ["İbrahim Çelebi b. Abdullah"]
    assert names("sâkin <<İsmail>> ismi ma‘lûmum olmayan") == []
    assert names("Ramazan gurresinde vâki‘ oldu") == []


def test_sums_with_editors_brackets_gold_coins_and_quarters():
    def read(t):
        return [(s["value"], s["value_text"], s["currency_normalized"]) for s in sums(t)]
    assert read("yir[mi] dört buçuk guruşu") == [(24.5, "yir[mi] dört buçuk guruşu", "kurus")]
    assert read("4892 [guru]ş") == [(4892.0, "4892 [guru]ş", "kurus")]
    assert read("iki [bin] guruş") == [(2000.0, "iki [bin] guruş", "kurus")]
    assert read("üç yüz guruş[u] taleb") == [(300.0, "üç yüz guruş[u]", "kurus")]
    assert read("beş yüz elli zer-i mahbûb deynini") == [(550.0, "beş yüz elli zer-i mahbûb", "gold_coin")]
    assert read("üç yüz on dört guruş ve bir rub‘ hisseme") == [(314.25, "üç yüz on dört guruş ve bir rub‘", "kurus")]
    assert read("bir altın sâ‘at") == []
    assert read("[iki yüz] otuz guruşu") == [(230.0, "[iki yüz] otuz guruşu", "kurus")]
    assert read("on iki bin [15a] beş yüz guruşu") == [(12500.0, "on iki bin [15a] beş yüz guruşu", "kurus")]


def test_words_between_the_number_and_the_coin():
    def read(t):
        return [(s["value"], s["currency_normalized"]) for s in sums(t)]
    assert read("kırk kıt‘a esedî guruş") == [(40.0, "kurus")]
    assert read("yüz nakd-i râyic [fi’l]-vakt akçe") == [(100.0, "akce")]
    assert read("bin fıddî Osmânî râyicü’l-vakt akçeyi") == [(1000.0, "akce")]
    assert read("beş yüz sikke-i hasene") == [(500.0, "gold_coin")]
    assert read("sekiz guruş ve üç rub‘") == [(8.75, "kurus")]
    assert read("üç rub‘ guruşa") == [(0.75, "kurus")]
    assert read("iki yük kırk bin akçe") == [(240000.0, "akce")]
    assert read("elli beş esedî? gün") == read("bir çift altın küpe") == []
    assert read("on bir kerre yüz bin akçenin") == [(1100000.0, "akce")]
    assert read("yedi kerre yüz bin ve otuz bin akçe") == [(730000.0, "akce")]
    assert read("yedi tamâm ve üç rub‘ esedî guruşa") == [(7.75, "kurus")]
    assert read("yirmi altı kıt‘a esedî tamâm ve bir rub‘ esedî guruşunu") == [(26.25, "kurus")]
    assert read("elli üç esedî ve üç rub‘ guruş") == [(53.75, "kurus")]


def test_a_page_mark_does_not_cut_a_passage():
    text = "mezbûr Ali yüz guruşu bana [12b] edâ ve teslîm eyledi deyü takrîr etmeğin ketb olundu"
    assert passage(text, "yüz guruşu bana edâ", "bana edâ ve teslîm eyledi") == "yüz guruşu bana [12b] edâ ve teslîm eyledi"


def test_trade_and_address_are_not_part_of_a_name():
    t = "Fazîletlü İstanbul Kādısı Efendi mersûm Kostantın Guloko v. Yorgi Acem ve Hindistan ve Avrupa tüccârından olmak üzere"
    ev = {"type": "grant", "status": "registration", "category": "inheritance_wealth", "en": "x", "tr": "y", "from": "mersûm Kostantın", "to": "olmak üzere",
          "who": [], "sums": []}
    x = assemble({"en": "a", "tr": "b", "doc": "ferman_or_hüküm", "summary": "s", "more": ["Fazîletlü"], "places": [], "events": [ev]}, {**REC, "text": t}, VOL)
    assert [p["name_original"] for p in x["persons"]] == ["Kostantın Guloko v. Yorgi"]


def test_a_second_name_is_not_cut_off():
    from ottoman_ledger.local import whole_name

    t = "Mevlânâ Mehmed Râgıb zîde ilmühû ve Mustafa Nuri Efendi ve mezbûr Mustafa ile Ali Beşe"
    assert whole_name(t, "Mevlânâ Mehmed") == "Mevlânâ Mehmed Râgıb"
    assert whole_name(t, "Mustafa") == "Mustafa" and whole_name(t, "Ali") == "Ali"  # 'mezbûr Mustafa' stands alone: it may be another man


def test_a_father_named_like_a_district():
    t = "Hâlâ Mehmed b. Eyüb meclis-i şer‘de Ali b. Hasan’a yüz guruş verdim dedi"
    ev = {"type": "payment", "status": "registration", "category": "inheritance_wealth", "en": "x", "tr": "y", "from": "yüz guruş", "to": "verdim dedi", "who": [], "sums": []}
    x = assemble({"en": "a", "tr": "b", "doc": "hüccet", "summary": "s", "more": [], "places": [], "events": [ev]}, {**REC, "text": t}, VOL)
    assert [p["name_original"] for p in x["persons"]] == ["Mehmed b. Eyüb", "Ali b. Hasan"]


def test_number_at_the_start_of_a_sentence():
    from ottoman_ledger.validate import word_numbers
    assert word_numbers("İki yüz elli guruş", "tr") == {250.0}  # 'İ'.lower() is two characters


def test_two_persons_of_one_name():
    t = "Ayşe bt. Abdullah nâm hâtun mahzarında işbu Ayşe bt. Abdullah nâm hâtun ikrâr edip"
    n = len(names(t))
    ev = {"from": "Ayşe bt. Abdullah", "to": "ikrâr edip", "category": "other", "type": "acknowledgement", "status": "other", "en": "a", "tr": "b",
          "who": [{"p": 0, "role": "heir"}, {"p": n, "role": "holder_of_estate"}], "sums": []}
    ans = {"en": "a", "tr": "b", "doc": "other", "summary": "s", "more": ["Ayşe bt. Abdullah"], "places": [], "events": [ev]}
    assert [p["name_original"] for p in assemble(ans, {**REC, "text": t}, VOL)["persons"]] == ["Ayşe bt. Abdullah"] * 2
    ev["who"].pop(0)  # only one of them acts: the same woman named again
    assert len(assemble(ans, {**REC, "text": t}, VOL)["persons"]) == 1


def test_medina_and_the_jurists_are_no_parties():
    t = "Medîne-i Münevvere fukarâsına vakf edip İmâm Muhammed b. el-Hasan eş-Şeybânî ve İmâm Züfer kavilleri üzere udûl-i Müslimînden Hasan Bey b. Mehmed nâm kimesne ikrâr edip"
    ans = {"en": "a", "tr": "b", "doc": "other", "summary": "s", "more": [], "places": [], "events": []}
    assert [p["name_original"] for p in assemble(ans, {**REC, "text": t}, VOL)["persons"]] == ["Hasan Bey b. Mehmed"]


def test_coins_described_before_they_are_named():
    from ottoman_ledger.rules import sums
    t = "dokuz yüz kıt‘a kâmilü’l-vezn ve’l-a‘yâr aynî esedî guruşa ve kırk bin çil akçeyi ve seksen bin atîk akçe ve üç bin beş yüz tâmmü’l-vezn riyâlî guruşa"
    assert [s["value"] for s in sums(t)] == [900.0, 40000.0, 80000.0, 3500.0]


def test_only_one_end_of_a_passage_is_found():
    t = "Ahmed Çelebi meclis-i şer‘de ikrâr edip menzilimi yüz guruşa bey‘ eyledim dedikde"
    assert passage(t, "Ahmed Çelebi meclis-i", "eyledim dedikde", whole=True) == t
    assert passage(t, "Ahmed Çelebi meclis-i", "tasdîk etdikde") and not passage(t, "Ahmed Çelebi meclis-i", "tasdîk etdikde", whole=True)


def test_number_words_written_as_one():
    from ottoman_ledger.rules import sums
    t = "yetmişbirbin akçeye ve dört yüzyirmi guruşa ve kırküçbuçuk kuruş ve iki bin beşyüz guruş ve bir akçe ziyâde"
    assert sorted(s["value"] for s in sums(t)) == [43.5, 420.0, 2500.0, 71000.0]


def test_witnesses_with_long_titles():
    t = ("ketb olundu. Şuhûdü’l-hâl: umdetü’l-mevâliyyi’l-fihâm Seyfzâde es-Seyyid İbrahim Efendi el-kadı be-medîne-i Selanik sâbık, Ali Çelebi b. Hasan, "
         "Çukadâr Ali Ağa. Temme fî-hâze’l-makām es-Seyyid Abdurrahim el-kādı bi-Dârü’l-hilâfeti’l-aliyye nemekahü’l-fakīr ileyhi azze şânühû")
    assert witnesses(t) == ["umdetü’l-mevâliyyi’l-fihâm Seyfzâde es-Seyyid İbrahim Efendi el-kadı be-medîne-i Selanik sâbık", "Ali Çelebi b. Hasan", "Çukadâr Ali Ağa"]
