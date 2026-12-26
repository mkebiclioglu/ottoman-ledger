"""Records read and structured directly from the transcription, without the extraction model, because the model
could not finish them (it fell into repetition loops). Written by Claude Opus 5.6 and stored as extractions of
'claude-opus-5-6', so extraction_model tells them apart.

    .venv/bin/python scripts/hand_records.py     # writes work/extractions/claude-opus-5-6/*.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ottoman_ledger.cli import load_config, load_records, paths  # noqa: E402
from ottoman_ledger.schema import PROMPT_SCHEMA_VERSION, RecordExtraction  # noqa: E402

MODEL = "claude-opus-5-6"
WRITTEN = "2026-12-26T05:30:00+00:00"


def person(i, name, norm, ev, **k):
    return {"person_id": i, "name_original": name, "name_normalized": norm, "evidence": ev, **k}


def male(ev):
    return {"gender_explicit": "male", "gender_evidence": ev}


def female(ev):
    return {"gender_explicit": "female", "gender_evidence": ev}


def rel(r, t, n, ev):
    return {"relation": r, "target_person_id": t, "target_name": n, "evidence": ev}


def event(i, cat, sub, typ, status, evtype, en, tr, who, ev, **k):
    return {"event_id": i, "category": cat, "subcategory": sub, "event_type": typ, "status": status, "evidence_type": evtype,
            "description_en": en, "description_tr": tr, "participants": [{"person_id": p, "role": r} for p, r in who],
            "evidence": ev, "model_confidence": 0.95, **k}


def amount(v, t, cur, norm, kind, ev, **k):
    return {"value": v, "value_text": t, "currency_original": cur, "currency_normalized": norm, "amount_kind": kind, "evidence": ev, **k}


R = json.loads((Path(__file__).resolve().parents[1] / "data" / "hand_records" / "translations.json").read_text())
REC = {}

REC["glt090-00218"] = {
    "document_type": "hüccet", "source_language": "ottoman_turkish",
    "summary_en": "Derviş Çavuş proves with two witnesses and an oath that the late tavern-keeper Pamuk still owed him 110 of the 150 gold "
                  "coins given to him to be changed into small akçe; the court orders Pamuk's widow, as guardian, to pay from the estate.",
    "persons": [
        person("h1", "Derviş Çavuş b. İsmail", "Derviş Çavuş bin İsmail", "yeniçerileri çavuşlarından Derviş Çavuş b. İsmail", given_name="Derviş",
               patronym="İsmail", titles=["Çavuş"], occupations=["yeniçerileri çavuşlarından"], occupations_en=["janissary sergeant (çavuş)"],
               religion_or_status_explicit=["askeri"], status_evidence="yeniçerileri çavuşlarından Derviş Çavuş b. İsmail", **male("Derviş Çavuş b. İsmail")),
        person("h2", "Pamuk v. (  )", "Pamuk", "hâlik olan Pamuk v. (  ) nâm zimmînin", given_name="Pamuk", occupations=["meyhâneci"],
               occupations_en=["tavern-keeper"], religion_or_status_explicit=["zimmi", "deceased"], status_evidence="hâlik olan Pamuk v. (  ) nâm zimmînin",
               **male("zevce-i metrûkesi Malkona")),
        person("h3", "Malkona bt. ( )", "Malkona", "zevce-i metrûkesi Malkona bt. ( ) nâm nasrâniye", given_name="Malkona",
               religion_or_status_explicit=["christian"], status_evidence="Malkona bt. ( ) nâm nasrâniye", **female("zevce-i metrûkesi Malkona"),
               relations=[rel("widow_of", "h2", "Pamuk", "zevce-i metrûkesi Malkona"), rel("guardian_of", "h4", "Vestiyon", "sagīr-i mezbûrun tesviye-i umûruna kıbel-i şer‘den mansûbe vasîsi")]),
        person("h4", "Vestiyon", "Vestiyon", "sulbî sagīr oğlu Vestiyon", given_name="Vestiyon", religion_or_status_explicit=["minor"],
               status_evidence="sulbî sagīr oğlu Vestiyon", **male("oğlu Vestiyon"), relations=[rel("son", "h2", "Pamuk", "sulbî sagīr oğlu Vestiyon")]),
        person("h5", "Ali Bey b. Şaban", "Ali Bey bin Şaban", "Debbâğlar mahallesinde sâkin Ali Bey b. Şaban", given_name="Ali", patronym="Şaban",
               titles=["Bey"], residence_place_id="p2", **male("Ali Bey b. Şaban")),
        person("h6", "Ahmed b. Mehmed", "Ahmed bin Mehmed", "Fenâyî Dede mahallesinde sâkin Ahmed b. Mehmed", given_name="Ahmed", patronym="Mehmed",
               residence_place_id="p3", **male("Ahmed b. Mehmed"))],
    "instrumental_witnesses": ["Şâhî Çavuş? el-Mübâşir", "Mustafa Bey b. Mehmed el-Bevvâb-ı sultânî", "Mehmed Beşe b. Abdullah", "Mahmud Bey b. Mustafa", "Musa Bey b. ( )"],
    "places": [
        {"place_id": "p1", "name_original": "İstanbul", "place_type": "city", "modern_name": "İstanbul", "modern_country": "Türkiye", "evidence": "mahrûsa-i İstanbul’da"},
        {"place_id": "p2", "name_original": "Debbâğlar", "place_type": "mahalle", "parent_place_id": "p1", "evidence": "mahrûsa-i İstanbul’da Debbâğlar mahallesinde"},
        {"place_id": "p3", "name_original": "Fenâyî Dede", "place_type": "mahalle", "parent_place_id": "p1", "evidence": "Fenâyî Dede mahallesinde"}],
    "dates": [
        {"date_id": "d1", "expression": "Fi’l-yevmi’t-tâsi‘ aşer min Şevvâli’l-mükerrem li sene selâse ve seb‘în ve elf", "date_type": "registration", "calendar": "hijri",
         "hijri_year": 1073, "hijri_month": 10, "hijri_day": 19, "refers_to_event_ids": ["e9"]},
        {"date_id": "d2", "expression": "târih-i kitâbdan dört sene mukaddem", "date_type": "event", "calendar": "hijri", "refers_to_event_ids": ["e3"],
         "note": "four years before the record"}],
    "events": [
        event("e1", "inheritance_wealth", "heirs_established", "heirship_determination", "judicial_finding", "none_stated",
              "The heirs of the late zimmî tavern-keeper Pamuk are established as his widow Malkona and his minor son Vestiyon.",
              "Ölen zimmî meyhaneci Pamuk'un mirasçılarının dul eşi Malkona ve küçük oğlu Vestiyon olduğu sabit olur.",
              [("h2", "deceased"), ("h3", "heir"), ("h4", "heir")], "verâseti zevce-i metrûkesi Malkona bt. ( ) nâm nasrâniye ile sulbî sagīr oğlu Vestiyon’a münhasıra olduğu şer‘an zâhir ve müte‘ayyin oldukdan sonra"),
        event("e2", "civil_justice", "guardianship_appointment", "guardian_appointment", "appointment", "none_stated",
              "Malkona is the court-appointed guardian of the minor Vestiyon and holds Pamuk's estate.",
              "Malkona, küçük Vestiyon'un mahkemece tayin edilmiş vasisidir ve Pamuk'un terekesini elinde bulundurmaktadır.",
              [("h3", "guardian"), ("h4", "minor")], "sagīr-i mezbûrun tesviye-i umûruna kıbel-i şer‘den mansûbe vasîsi ve hâlik-i mezbûrun muhallefâtına vâzı‘atü’l-yed olan mezbûre Malkona"),
        event("e3", "finance_credit_debt", "money_exchange_claim", "money_handover_claim", "allegation", "none_stated",
              "Derviş Çavuş claims that four years earlier he gave Pamuk, then alive, 150 gold coins (sikke-i hasene) to be changed into small akçe.",
              "Derviş Çavuş, dört yıl önce hayattayken Pamuk'a hurda akçeye çevirmesi için 150 sikke-i hasene (altın) verdiğini iddia eder.",
              [("h1", "claimant"), ("h2", "recipient"), ("h3", "defendant")], "hâl-i hayâtında hurda akçeye tebdîl için yüz elli sikke-i hasene def‘ ve teslîm edip", date_ids=["d2"],
              amounts=[amount(150, "yüz elli sikke-i hasene", "sikke-i hasene", "gold_coin", "total", "yüz elli sikke-i hasene def‘ ve teslîm edip", payer_person_id="h1", payee_person_id="h2",
                              payment_purpose="to be changed into small akçe", payment_status="claimed", payment_frequency="one_time")]),
        event("e4", "finance_credit_debt", "partial_repayment", "partial_repayment", "reported_past_event", "none_stated",
              "Derviş Çavuş states that he got 40 of the gold coins back from Pamuk during his lifetime.",
              "Derviş Çavuş, bu altınların kırkını Pamuk'tan hayattayken geri aldığını belirtir.",
              [("h1", "creditor"), ("h2", "debtor")], "meblağ-ı mezbûrun kırk sikke-i hasenesini hâlik-i mezbûrun hâl-i hayâtında yedinden ahz ü kabz edip",
              amounts=[amount(40, "kırk sikke-i hasenesini", "sikke-i hasene", "gold_coin", "deduction", "meblağ-ı mezbûrun kırk sikke-i hasenesini", payer_person_id="h2", payee_person_id="h1", payment_status="paid")]),
        event("e5", "finance_credit_debt", "claim_on_estate", "debt_claim", "allegation", "none_stated",
              "He claims the remaining 110 gold coins, unpaid when Pamuk died, from the estate; Malkona denies the claim.",
              "Pamuk öldüğünde ödenmemiş olan 110 altını terekeden talep eder; Malkona iddiayı inkâr eder.",
              [("h1", "claimant"), ("h3", "defendant")], "yüz on sikke-i haseneyi kable’l-ahz ve’l-îfâ hâlik olmağla zimmetinde kalmışdır", depends_on_event_id="e3",
              amounts=[amount(110, "yüz on sikke-i haseneyi", "sikke-i hasene", "gold_coin", "remainder", "yüz on sikke-i haseneyi kable’l-ahz ve’l-îfâ", payer_person_id="h2", payee_person_id="h1", payment_status="claimed")]),
        event("e6", "civil_justice", "witness_testimony", "testimony", "testimony", "witness_testimony_beyyine",
              "Ali Bey b. Şaban and Ahmed b. Mehmed testify that Derviş Çavuş gave Pamuk the 150 gold coins four years earlier.",
              "Ali Bey b. Şaban ve Ahmed b. Mehmed, Derviş Çavuş'un dört yıl önce Pamuk'a 150 altını verdiğine şahitlik eder.",
              [("h5", "witness_to_facts"), ("h6", "witness_to_facts")], "biz bu husûsa bu vech üzre şâhidleriz şehâdet dahi ederiz deyû her biri edâ-i şehâdet-i şer‘iyye eylediklerinde", place_ids=["p2", "p3"], depends_on_event_id="e3"),
        event("e7", "civil_justice", "testimony_accepted", "testimony_accepted", "judicial_finding", "witness_testimony_beyyine",
              "After inquiry into the witnesses' probity, the court accepts their testimony.", "Şahitlerin güvenilirliği araştırıldıktan sonra mahkeme şahitliklerini kabul eder.",
              [("h5", "witness_to_facts"), ("h6", "witness_to_facts")], "gıbbe’t-ta‘dîl ve’ttezkiyye şehâdetleri hayyiz-i kabûlde vâkı‘a oldukdan sonra", depends_on_event_id="e6"),
        event("e8", "civil_justice", "claimant_oath", "oath", "legal_declaration", "oath_yemin",
              "Derviş Çavuş swears that he had not received the remaining sum, in whole or part, nor given it away, assigned it or released Pamuk from it.",
              "Derviş Çavuş, kalan meblağı kısmen veya tamamen almadığına, hibe veya havale etmediğine ve Pamuk'u ibra etmediğine yemin eder.",
              [("h1", "oath_taker")], "müdde‘î-i mezbûr Derviş Çavuş’a yemîn teklîf olundukda ol dahi alâ vefki’l-mes’ûl yemîn billâhi’l-aliyyi’l-a‘lâ etmeğin", depends_on_event_id="e5"),
        event("e9", "civil_justice", "order_to_pay_from_estate", "payment_order", "court_order", "witness_testimony_beyyine",
              "The court instructs Malkona, as guardian, to pay the remaining 110 gold coins to Derviş Çavuş from Pamuk's estate.",
              "Mahkeme, vasi Malkona'ya kalan 110 altını Pamuk'un terekesinden Derviş Çavuş'a ödemesini tembih eder.",
              [("h3", "guardian"), ("h1", "creditor")], "meblağ-ı bâkī yüz on sikke-i haseneyi hâlik-i mezbûrun muhallefâtından müdde‘î-i mezbûra edâ ve teslîme vasiyy-i mezbûreye tenbîh birle", date_ids=["d1"], depends_on_event_id="e7")],
    "missing_information": ["patronymics of Pamuk and Malkona left blank in the register"]}

REC["glt090-00264"] = {
    "document_type": "hüccet", "source_language": "ottoman_turkish",
    "summary_en": "Şaban b. Ahmed, heir of his cousin Âişe, sells the house he inherited in Tophâne to Ali Ağa b. Yakub for 5,000 akçe, and settles for "
                  "1,000 akçe his claim over her movables, which Ali Ağa had taken believing him dead.",
    "persons": [
        person("h1", "Şaban b. Ahmed", "Şaban bin Ahmed", "Susuzca nâm karyede sâkin Şaban b. Ahmed", given_name="Şaban", patronym="Ahmed", residence_place_id="p7",
               **male("Şaban b. Ahmed"), relations=[rel("heir", "h2", "Âişe bt. Receb", "verâseti li ebeveyn ammi oğlu olup"), rel("cousin", "h2", "Âişe bt. Receb", "ammim kızı mezkûre Âişe bt. Receb")]),
        person("h2", "Âişe bt. Receb b. Musa", "Ayşe bint Receb bin Musa", "vefât eden Âişe bt. Receb b. Musa", given_name="Âişe", patronym="Receb", residence_place_id="p3",
               religion_or_status_explicit=["deceased"], status_evidence="bundan akdem vefât eden Âişe bt. Receb b. Musa", **female("Âişe bt. Receb"),
               relations=[rel("granddaughter", "h5", "Musa", "Âişe bt. Receb b. Musa")]),
        person("h3", "Ali Ağa b. Yakub", "Ali Ağa bin Yakub", "fahrü’l-a‘yân Ali Ağa b. Yakub", given_name="Ali", patronym="Yakub", titles=["Ağa", "fahrü’l-a‘yân"],
               **male("Ali Ağa b. Yakub"), relations=[rel("nephew", "h5", "Musa", "mezkûr Musa’nın li ebeveyn karındaşı oğlu"), rel("son", "h6", "Yakub Bey", "müteveffâ Yakub Bey sulbî oğlu")]),
        person("h4", "el-Hâc Mahmud b. Mehmed", "Hacı Mahmud bin Mehmed", "vekâleti sâbite olan el-Hâc Mahmud b. Mehmed", given_name="Mahmud", patronym="Mehmed", titles=["el-Hâc"],
               **male("el-Hâc Mahmud b. Mehmed"), relations=[rel("agent_of", "h3", "Ali Ağa b. Yakub", "Ali Ağa b. Yakub tarafından ikrâr-ı âti’l-beyânı tasdîka vekîl olup")]),
        person("h5", "Musa", "Musa", "mezkûr Musa’nın li ebeveyn karındaşı oğlu", given_name="Musa", **male("Receb’in babası Musa"),
               relations=[rel("brother", "h6", "Yakub Bey", "Receb’in babası Musa’nın li ebeveyn karındaşı müteveffâ Yakub Bey")]),
        person("h6", "Yakub Bey", "Yakub Bey", "müteveffâ Yakub Bey sulbî oğlu", given_name="Yakub", titles=["Bey"], religion_or_status_explicit=["deceased"],
               status_evidence="müteveffâ Yakub Bey", **male("Musa’nın li ebeveyn karındaşı müteveffâ Yakub Bey")),
        person("h7", "Mustafa Efendi b. Şaban", "Mustafa Efendi bin Şaban", "mefharü’l-kuzât Mustafa Efendi b. Şaban", given_name="Mustafa", patronym="Şaban",
               titles=["Efendi", "mefharü’l-kuzât"], **male("Mustafa Efendi b. Şaban")),
        person("h8", "Abdi b. Süleyman", "Abdi bin Süleyman", "Abdi b. Süleyman nâm kimesneler", given_name="Abdi", patronym="Süleyman", **male("Abdi b. Süleyman")),
        person("h9", "Kapıcı Mehmed Bey", "Kapıcı Mehmed Bey", "bir tarafdan Kapıcı Mehmed Bey mülkü", given_name="Mehmed", titles=["Bey"], occupations=["Kapıcı"], occupations_en=["gatekeeper"]),
        person("h10", "kayıkçı Mehmed", "Kayıkçı Mehmed", "bir tarafdan kayıkçı Mehmed mülkü", given_name="Mehmed", occupations=["kayıkçı"], occupations_en=["boatman"]),
        person("h11", "Mahmud Efendi", "Mahmud Efendi", "bir tarafdan Mahmud Efendi mülkü", given_name="Mahmud", titles=["Efendi"])],
    "instrumental_witnesses": ["Mustafa Çelebi b. el-Hâc Ali", "Abdülkādir Çelebi b. el-Hâc Ali", "el-Hâc Ali b. Cafer", "Ali Beşe b. Ahmed", "el-Hâc Süleyman b. Mehmed el-Müezzin", "Ali Efendi b. Mehmed",
                               "Süleyman b. Abdullah", "Ramazan b. Mustafa", "Murtaza b. Şaban", "Şaban b. Abdullah", "Mustafa b. Receb", "Musa b. Receb"],
    "places": [
        {"place_id": "p1", "name_original": "Galata", "place_type": "town", "modern_name": "Galata", "modern_country": "Türkiye", "evidence": "Mahrûsa-i Galata’ya tâbi‘"},
        {"place_id": "p2", "name_original": "Tophâne", "place_type": "town", "parent_place_id": "p1", "modern_name": "Tophane", "modern_country": "Türkiye", "evidence": "kasaba-i Tophâne’de"},
        {"place_id": "p3", "name_original": "Fîruz Ağa", "place_type": "mahalle", "parent_place_id": "p2", "modern_name": "Firuzağa", "modern_country": "Türkiye", "evidence": "Fîruz Ağa mahallesinde"},
        {"place_id": "p4", "name_original": "Anadolu", "place_type": "province", "evidence": "vilâyet-i Anadolu’da"},
        {"place_id": "p5", "name_original": "Karahisâr-ı Şarkī", "place_type": "sancak", "parent_place_id": "p4", "modern_name": "Şebinkarahisar", "modern_country": "Türkiye", "evidence": "Karahisâr-ı Şarkī sancağında"},
        {"place_id": "p6", "name_original": "Perşembe", "place_type": "kaza", "parent_place_id": "p5", "evidence": "Perşembe kazâsına tâbi‘"},
        {"place_id": "p7", "name_original": "Susuzca", "place_type": "village", "parent_place_id": "p6", "evidence": "Susuzca nâm karyede"}],
    "dates": [{"date_id": "d1", "expression": "fi’l-yevmi’r-râbi‘ aşer min Şevvâli’l-mükerrem li sene selâse ve seb‘în ve elf", "date_type": "registration", "calendar": "hijri",
               "hijri_year": 1073, "hijri_month": 10, "hijri_day": 14, "refers_to_event_ids": ["e3", "e7", "e9"]}],
    "events": [
        event("e1", "inheritance_wealth", "heirs_established", "heirship_determination", "judicial_finding", "none_stated",
              "Şaban b. Ahmed is established as the heir of the late Âişe bt. Receb, whose full paternal cousin he is.",
              "Şaban b. Ahmed'in, amcasının kızı olan müteveffa Âişe bt. Receb'in mirasçısı olduğu şer‘an sabit olur.",
              [("h1", "heir"), ("h2", "deceased")], "verâseti li ebeveyn ammi oğlu olup", place_ids=["p3", "p7"]),
        event("e2", "civil_justice", "agency_proven", "agency_established", "judicial_finding", "witness_testimony_beyyine",
              "El-Hâc Mahmud's agency for Ali Ağa is proven by the testimony of Mustafa Efendi b. Şaban and Abdi b. Süleyman.",
              "El-Hâc Mahmud'un Ali Ağa adına vekâleti, Mustafa Efendi b. Şaban ve Abdi b. Süleyman'ın şahitliğiyle sabit olur.",
              [("h4", "agent"), ("h3", "principal"), ("h7", "witness_to_facts"), ("h8", "witness_to_facts")],
              "Mustafa Efendi b. Şaban ve Abdi b. Süleyman nâm kimesneler şehâdetleri ile şer‘an vekâleti sâbite olan el-Hâc Mahmud b. Mehmed"),
        event("e3", "real_estate", "house_sale", "sale", "completed_transaction", "acknowledgement_ikrar",
              "Şaban acknowledges selling to Ali Ağa, for 5,000 akçe, the house in Fîruz Ağa quarter that he inherited from Âişe.",
              "Şaban, Âişe'den miras kalan Fîruz Ağa mahallesindeki evi Ali Ağa'ya 5.000 akçeye sattığını ikrar eder.",
              [("h1", "seller"), ("h3", "buyer"), ("h4", "agent"), ("h9", "neighbour"), ("h10", "neighbour"), ("h11", "neighbour")],
              "îcâb ve kabûlü hâvî bey‘-i bâtt-ı sahîh-i şer‘î ile beş bin fıddî râyic fi’l-vakt akçeye bey‘ eyledim", place_ids=["p3"], date_ids=["d1"], secondary_categories=["inheritance_wealth"],
              amounts=[amount(5000, "beş bin fıddî râyic fi’l-vakt akçeye", "akçe", "akce", "price", "beş bin fıddî râyic fi’l-vakt akçeye bey‘ eyledim", payer_person_id="h3", payee_person_id="h1",
                              payment_purpose="price of the house", payment_frequency="one_time", payment_status="paid")],
              assets=[{"asset_type": "house", "description": "Inherited freehold house with upper and lower rooms, a privy and a garden with fruit-bearing and other trees",
                       "description_original": "fevkānî ve tahtânî iki bâb odaları ve bir kenîfi ve zât-ı eşcâr-ı müsmire ve gayr-ı müsmire bahçeyi müştemil cemî‘-i menzil-i mevrûsumu",
                       "quantity": 1, "property_characteristics": ["two rooms, upper and lower", "privy", "garden with fruit trees", "bounded by the properties of Kapıcı Mehmed Bey, kayıkçı Mehmed and Mahmud Efendi and by the public road"],
                       "ownership_status": "mulk_freehold", "owner_person_id": "h1", "location_place_id": "p3", "value_amount_index": 0, "evidence": "cemî‘-i menzil-i mevrûsumu kâffe-i hukūk ve merâfıkı ile"}]),
        event("e4", "real_estate", "price_received_house_delivered", "payment_and_delivery", "acknowledgement", "acknowledgement_ikrar",
              "Şaban acknowledges that he received the whole price and handed the vacated house to Ali Ağa, and has no further right in it.",
              "Şaban, bedelin tamamını aldığını, evi boş olarak Ali Ağa'ya teslim ettiğini ve evde hiçbir hakkının kalmadığını ikrar eder.",
              [("h1", "seller"), ("h3", "buyer")], "semen-i mezkûr beş bin akçeyi bana tamâmen def‘ ve teslîm edip ben dahi ahz ü kabz ve istîfâ eylediğimden sonra cemî‘-i menzil-i mezkûru fâriğan müvekkil-i mûmâ-ileyh Ali Ağa’ya teslîm edip",
              depends_on_event_id="e3"),
        event("e5", "inheritance_wealth", "estate_seizure", "taking_of_estate", "reported_past_event", "none_stated",
              "Şaban relates that when Âişe died, Ali Ağa, believing Şaban dead and himself the sole heir, took and used up all her movable estate.",
              "Şaban, Âişe öldüğünde Ali Ağa'nın onu ölmüş sanıp kendisini tek mirasçı sayarak bütün menkul terekeye el koyup tükettiğini anlatır.",
              [("h1", "heir"), ("h2", "deceased"), ("h3", "possessor")], "mevcûd olan cemî‘-i tereke-i menkūlesini vaz‘-ı yed ile istihlâk eyledikden sonra"),
        event("e6", "inheritance_wealth", "claim_for_estate_value", "estate_claim", "allegation", "none_stated",
              "Şaban had claimed from Ali Ağa the value of these movables on the day they were used up.",
              "Şaban, bu eşyanın tüketildikleri günkü değerini Ali Ağa'dan dava etmiştir.",
              [("h1", "claimant"), ("h3", "defendant")], "istihlâk eylediği eşyâ-i ma‘lûmenin yevm-i istihlâkde kıymetlerini müvekkil-i mûmâileyh Ali Ağa üzerine da‘vâ eylediğimde", depends_on_event_id="e5"),
        event("e7", "civil_justice", "estate_settlement", "settlement", "settlement", "acknowledgement_ikrar",
              "Mediators settle the claim for 1,000 akçe, which Ali Ağa pays and Şaban receives in full.",
              "Arabulucular davayı 1.000 akçe üzerine sulh eder; Ali Ağa bu bedeli öder, Şaban tamamını alır.",
              [("h1", "claimant"), ("h3", "defendant")], "müvekkil-i mezbûr Ali Ağa ile bin râyic fi’l-vakt akçe üzerine sulh eylediklerinde ben dahi sulh-i merkūmu kabûl edip", date_ids=["d1"], depends_on_event_id="e6",
              secondary_categories=["inheritance_wealth"],
              amounts=[amount(1000, "bin râyic fi’l-vakt akçe", "akçe", "akce", "settlement", "bin râyic fi’l-vakt akçe üzerine sulh eylediklerinde", payer_person_id="h3", payee_person_id="h1",
                              payment_purpose="settlement of the claim over the movable estate", payment_frequency="one_time", payment_status="paid")]),
        event("e8", "civil_justice", "release_of_claims", "release", "legal_declaration", "acknowledgement_ikrar",
              "Şaban releases Ali Ağa from every claim concerning Âişe's estate.", "Şaban, Âişe'nin terekesine ilişkin bütün davalardan Ali Ağa'yı ibra eder.",
              [("h1", "releasor"), ("h3", "releasee")], "Ali Ağa’nın zimmetini ibrâ-i âmm-ı kātı‘ü’n-nizâ‘la ibrâ ve iskāt eyledim", depends_on_event_id="e7"),
        event("e9", "civil_justice", "agent_confirms_and_deed_issued", "confirmation", "acknowledgement", "acknowledgement_ikrar",
              "Ali Ağa's agent el-Hâc Mahmud confirms the statement in person, and the deed is written and given to Ali Ağa.",
              "Ali Ağa'nın vekili el-Hâc Mahmud ikrarı yüz yüze tasdik eder; belge yazılıp Ali Ağa'ya verilir.",
              [("h4", "agent"), ("h1", "declarant"), ("h3", "recipient")], "ikrârını vekîl-i mezbûr el-Hâc Mahmud vicâhen ve şifâhen tasdîk ve tahkīk edicek", date_ids=["d1"], depends_on_event_id="e8")]}

REC["glt090-00296"] = {
    "document_type": "hüccet", "source_language": "ottoman_turkish",
    "summary_en": "Mehmed Çelebi b. Mehmed transfers to el-Hâc Nasır, for 25,000 akçe, his right to use a 21-dönüm vineyard in Üsküdar that belongs to "
                  "the waqf of the late Chief White Eunuch İsmail Ağa.",
    "persons": [
        person("h1", "Mehmed Çelebi b. Mehmed", "Mehmed Çelebi bin Mehmed", "Sirkeci Muslihiddin mahallesinde sâkin Mehmed Çelebi b. Mehmed", given_name="Mehmed", patronym="Mehmed",
               titles=["Çelebi"], residence_place_id="p3", **male("Mehmed Çelebi b. Mehmed")),
        person("h2", "el-Hâc Nasır b. el-Hâc Ahmed", "Hacı Nasır bin Hacı Ahmed", "işbu râfi‘ü’l-kitâb el-Hâc Nasır b. el-Hâc Ahmed", given_name="Nasır", patronym="el-Hâc Ahmed",
               titles=["el-Hâc"], residence_place_id="p4", **male("el-Hâc Nasır b. el-Hâc Ahmed")),
        person("h3", "İsmail Ağa", "İsmail Ağa", "Bâbü’s-sa‘âde ağası olan merhûm İsmail Ağa’nın", given_name="İsmail", titles=["Ağa"], occupations=["Bâbü’s-sa‘âde ağası"],
               occupations_en=["chief white eunuch (agha of the Gate of Felicity)"], religion_or_status_explicit=["deceased"], status_evidence="merhûm İsmail Ağa’nın"),
        person("h4", "Mustafa Beşe", "Mustafa Beşe", "etrâf-ı erba‘ası Mustafa Beşe", given_name="Mustafa", titles=["Beşe"]),
        person("h5", "Hasan Çelebi", "Hasan Çelebi", "Mustafa Beşe ve Hasan Çelebi", given_name="Hasan", titles=["Çelebi"]),
        person("h6", "Mehmed Çelebi", "Mehmed Çelebi", "Hasan Çelebi ve Mehmed Çelebi", given_name="Mehmed", titles=["Çelebi"]),
        person("h7", "Sefer Beşe", "Sefer Beşe", "Sefer Beşe nâm kimesneler", given_name="Sefer", titles=["Beşe"]),
        person("h8", "Avak", "Avak", "Avak ve Marya? nâm zimmîler", given_name="Avak", religion_or_status_explicit=["zimmi"], status_evidence="Avak ve Marya? nâm zimmîler"),
        person("h9", "Marya?", "Marya", "Avak ve Marya? nâm zimmîler", given_name="Marya", religion_or_status_explicit=["zimmi"], status_evidence="Avak ve Marya? nâm zimmîler")],
    "instrumental_witnesses": ["Ali Çelebi b. Mustafa", "Mehmed Çelebi b. İbrahim", "Osman Çelebi b. Habib İplikçi", "el-Hâc Mustafa b. Musa", "el-Hâc Mehmed b. Musa", "Mustafa Çelebi b. Ahmed el-Müezzin",
                               "el-Hâc Hasan b. el-Hâc Ahmed", "Hacı Cafer b. Abdullah", "el-Hâc Ömer b. ( )", "Ahmed Yazıcı b. Mehmed", "Âbid b. Mustafa"],
    "places": [
        {"place_id": "p1", "name_original": "Galata", "place_type": "town", "modern_name": "Galata", "modern_country": "Türkiye", "evidence": "Mahmiye-i Galata müzâfâtından"},
        {"place_id": "p2", "name_original": "Kasımpaşa", "place_type": "town", "parent_place_id": "p1", "modern_name": "Kasımpaşa", "modern_country": "Türkiye", "evidence": "kasaba-i Kasımpaşa’da"},
        {"place_id": "p3", "name_original": "Sirkeci Muslihiddin", "place_type": "mahalle", "parent_place_id": "p2", "evidence": "Sirkeci Muslihiddin mahallesinde"},
        {"place_id": "p4", "name_original": "Câmi‘-i Kebîr", "place_type": "mahalle", "parent_place_id": "p1", "evidence": "mahmiye-i mezbûre dâhilinde Câmi‘-i Kebîr mahallesinde"},
        {"place_id": "p5", "name_original": "Üsküdar", "place_type": "city", "modern_name": "Üsküdar", "modern_country": "Türkiye", "evidence": "medîne-i Üsküdar’da"},
        {"place_id": "p6", "name_original": "Yenimahalle", "place_type": "mahalle", "parent_place_id": "p5", "evidence": "medîne-i mezkûrede Yenimahalle kurbunda"}],
    "dates": [{"date_id": "d1", "expression": "selh min Şevvâli’l-mükerrem li sene selâse ve seb‘în ve elf", "date_type": "registration", "calendar": "hijri",
               "hijri_year": 1073, "hijri_month": 10, "refers_to_event_ids": ["e2", "e3"], "note": "last day of the month"}],
    "events": [
        event("e1", "religious_charitable", "waqf_vineyard_lease", "waqf_lease", "reported_past_event", "none_stated",
              "Mehmed Çelebi holds a 21-dönüm vineyard of the late İsmail Ağa's mosque waqf in Üsküdar, for an advance rent and 525 akçe a year.",
              "Mehmed Çelebi, merhum İsmail Ağa'nın Üsküdar'daki cami vakfına ait yirmi bir dönüm bağı, peşin kira ve yılda 525 akçe ücretle tasarruf etmektedir.",
              [("h1", "lessee"), ("h3", "waqf_founder")], "icâre-i mu‘accele-i ma‘lûme ve senede beş yüz yirmi beş akçe ücret-i müeccele ile mutasarrıf olduğum", place_ids=["p5", "p6"], secondary_categories=["real_estate"],
              amounts=[amount(525, "beş yüz yirmi beş akçe", "akçe", "akce", "rent", "senede beş yüz yirmi beş akçe ücret-i müeccele ile", payer_person_id="h1", payment_purpose="deferred yearly rent to the waqf", payment_frequency="yearly")]),
        event("e2", "real_estate", "usufruct_transfer", "transfer_of_usufruct", "completed_transaction", "acknowledgement_ikrar",
              "With the waqf trustee's knowledge, Mehmed Çelebi transfers his right to the vineyard to el-Hâc Nasır for 25,000 akçe.",
              "Mehmed Çelebi, vakıf mütevellisinin bilgisiyle bağın tasarruf hakkını 25.000 akçe karşılığında el-Hâc Nasır'a devreder.",
              [("h1", "transferor"), ("h2", "transferee"), ("h4", "neighbour"), ("h5", "neighbour"), ("h6", "neighbour"), ("h7", "neighbour"), ("h8", "neighbour"), ("h9", "neighbour")],
              "ma‘rifet-i mütevellî-i vakf-ı mezbûr ile merkūm el-Hâc Nasır’a yirmi beş bin akçe bedel mukābelesinde ferâğ ve tevfîz edip", place_ids=["p5", "p6"], date_ids=["d1"], secondary_categories=["religious_charitable"],
              amounts=[amount(25000, "yirmi beş bin akçe", "akçe", "akce", "price", "yirmi beş bin akçe bedel mukābelesinde", payer_person_id="h2", payee_person_id="h1", payment_purpose="transfer of the right to use the vineyard",
                              payment_frequency="one_time", payment_status="paid")],
              assets=[{"asset_type": "vineyard", "description": "Waqf vineyard of 21 dönüm planted with vines, near Yenimahalle in Üsküdar", "description_original": "kürûmu müştemil yirmi bir dönüm bağımı", "quantity": 21,
                       "unit_original": "dönüm", "property_characteristics": ["planted with vines", "bounded by the vineyards of six neighbours and the public road"], "ownership_status": "waqf", "location_place_id": "p6",
                       "value_amount_index": 0, "evidence": "kürûmu müştemil yirmi bir dönüm bağımı"}], depends_on_event_id="e1"),
        event("e3", "real_estate", "price_received", "payment_receipt", "acknowledgement", "acknowledgement_ikrar",
              "Mehmed Çelebi acknowledges receiving the whole sum and that the vineyard is now el-Hâc Nasır's to use as he wishes.",
              "Mehmed Çelebi, bedelin tamamını aldığını ve bağın artık el-Hâc Nasır'ın tasarrufunda olduğunu ikrar eder.",
              [("h1", "payee"), ("h2", "payer")], "bedel-i merkūm yirmi beş bin akçeyi yedinden tamâmen ahz ü kabz eyledim", date_ids=["d1"], depends_on_event_id="e2")]}


def main() -> None:
    p = paths(load_config())
    sha = {r["record_id"]: r["text_sha256_16"] for r in load_records(p) if r["record_id"] in REC}
    out = p["ext"] / MODEL
    out.mkdir(parents=True, exist_ok=True)
    for rid, x in REC.items():
        x = RecordExtraction.model_validate({**x, "translation_tr": R[rid]["tr"], "translation_en": R[rid]["en"]}).model_dump(mode="json")
        d = {"record_id": rid, "text_sha256_16": sha[rid], "prompt_version": f"{PROMPT_SCHEMA_VERSION}+by-hand", "model_name": MODEL, "model": MODEL, "effort": None,
             "split_mode": False, "call_mode": "by_hand", "status": "ok", "errors": [], "schema_repairs": [], "usage": {}, "extraction": x, "finished_at": WRITTEN}
        (out / f"{rid}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
    print(len(REC), "records written to", out)


if __name__ == "__main__":
    main()
