import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from curate_glosses import GLOSS, RX  # noqa: E402
from curate_persons import FEMALE, MALE, MARK, passage  # noqa: E402
from curate_quotes import nearest, parts  # noqa: E402
from ottoman_ledger.translations import copied_share, problems, strange_figures  # noqa: E402

SRC = ("Mahmiye-i İstanbul’da Hoca Kasım mahallesinde sâkin Abdullah Bey b. Osman nâm kimesne meclis-i şer‘de takrîr-i kelâm edip "
       "mezbûr Ali zimmetinde bin yüz elli akçe hakkım vardır taleb ederim dedikde ol dahi ikrâr etmeğin ketb olundu. Fî 3 Safer sene [1]292")
TR = ("İstanbul’da Hoca Kasım mahallesinde oturan Abdullah Bey b. Osman adlı kişi mahkemede söz alıp adı geçen Ali’nin kendisine bin yüz elli "
      "akçe borcu olduğunu söyleyerek bunu istedi; o da kabul ettiği için yazıldı. 3 Safer 1292.")


def test_copy_is_told_from_translation():
    assert copied_share(SRC, SRC) == 1 and problems(SRC, SRC, "tr") == ["copy"]
    assert copied_share(SRC, TR) < .2 and problems(SRC, TR, "tr") == []


def test_item_lists_are_not_copies():
    items = " | ".join(["Tencere 30 akçe", "Sahan 10 akçe", "El tavası 12 akçe", "Köhne yorgan 29 akçe"] * 6)
    assert copied_share(items, items) == 0


def test_header_english_and_missing():
    assert "header" in problems(SRC, "Kayıt 5. Editör başlığı (modern Türkçe): " + TR, "tr")
    assert "English" in problems(SRC, TR + " seksen Two guruş", "tr")
    assert problems(SRC, TR + " Mehmed Said Efendi", "tr") == []  # Said is a name
    assert "short" in problems(SRC, "", "en")


def test_strange_figures():
    assert strange_figures(SRC, "1.150 akçe, 1292", set()) == []
    assert strange_figures(SRC, "1002 yılı", set()) == [1002]
    assert strange_figures("Fî 9 Mart sene 299", "9 Mart 1299", set()) == []


def test_person_passages():
    ok, quote = passage("sagīr oğulları Lütfullah ve Mehmed", "Lütfullah", *MARK["minor"])
    assert ok and quote == "sagīr oğulları Lütfullah"
    assert passage("kebîr oğlu el-Hâc Ahmed", "el-Hâc Ahmed", *MARK["minor"])[0] is False
    assert passage("Ali b. İbrahim geldi", "İbrahim", MALE, FEMALE)[0] is None  # the father of somebody else


def test_quotes_from_the_source():
    assert nearest("isâbet eden yüz kırk guruşu ben", "yüz kırş guruş", .85) == "yüz kırk guruşu"
    assert nearest("isâbet eden yüz kırk guruşu ben", "üç bin akçe", .85) is None
    assert parts("birinci bölüm burada ve ikinci bölüm orada", "birinci bölüm burada ... hiç olmayan bölüm") == "birinci bölüm burada"


def test_glosses_are_turkish_and_settled():
    for g in GLOSS.values():
        assert not RX.search(f"({g})"), g
    assert json.loads(json.dumps(GLOSS)) == GLOSS


def test_register_header_in_front_of_a_translation():
    src = "Havâss-ı Aliyye kazâsına tâbi‘ karyede sâkin Yani meclis-i şer‘de ikrâr edip"
    for t, lang in (("Eyüp Mahkemesi, 37 numaralı sicil. Kayıt 48 [7a-1]. Havâss-ı Aliyye kazasında oturan Yani ikrar edip dedi ki", "tr"),
                    ("Court of Eyüp, register no. 19, record 442 [78b-1]. Yani, who lives in the district, said in court", "en"),
                    ("Editor’s heading: Yani’s sale. Yani, who lives in the district of Havâss-ı Aliyye, said in court", "en")):
        assert "header" in problems(src, t, lang)
    assert "header" not in problems(src, "Register note recording that Yani, who lives in the district, said in court that he sold it", "en")


def test_opening_formula_of_letters():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from curate_formulas import fix

    src = "Taraf-ı Âlî-i Hazret-i Meşîhat-penâhî’ye, Ma‘rûz-ı bende-i dîrîneleridir ki, Mürûr Nizâmnâmesi’nin"
    out = fix(src, "Yüce makama, Uzun ömürlü kulunuzun arzıdır ki, Mürûr", "it is the long-standing petition of your humble servant that")
    assert out == ("Yüce makama, Eski kulunuzun arzıdır ki, Mürûr", "it is the petition of your longtime servant that")
    assert fix(src, *out) == out
    assert fix("başka bir metin", "uzun süredir kulunuzun arzıdır", "long petition of your servant")[0] == "uzun süredir kulunuzun arzıdır"
