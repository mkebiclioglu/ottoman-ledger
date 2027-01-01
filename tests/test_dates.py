import json
from pathlib import Path

import pytest

from ottoman_ledger import dates as D

convertdate = pytest.importorskip("convertdate")


@pytest.mark.parametrize("y,m,d", [(1, 1, 1), (919, 6, 1), (1016, 1, 1), (1178, 1, 14), (1222, 3, 21), (1300, 12, 29)])
def test_matches_convertdate_tabular(y, m, d):
    from convertdate import islamic

    assert D.hijri_to_jdn(y, m, d) == int(islamic.to_jd(y, m, d) + 0.5)


def test_epoch_is_16_july_622_julian():
    assert D.iso(D.jdn_to_julian(D.hijri_to_jdn(1, 1, 1))) == "0622-07-16"


def test_julian_gregorian_roundtrip():
    for jdn in range(2299150, 2299170):
        assert D.gregorian_to_jdn(*D.jdn_to_gregorian(jdn)) == jdn
        assert D.julian_to_jdn(*D.jdn_to_julian(jdn)) == jdn


def test_western_civil_switches_at_reform():
    assert D.western_civil(D.GREGORIAN_REFORM_JDN - 1) == "1582-10-04"
    assert D.western_civil(D.GREGORIAN_REFORM_JDN) == "1582-10-15"


def test_month_lengths_sum_to_year():
    for y in range(1000, 1031):
        assert sum(D.islamic_month_length(y, m) for m in range(1, 13)) == D.hijri_to_jdn(y + 1, 1, 1) - D.hijri_to_jdn(y, 1, 1)


@pytest.mark.parametrize(
    "expr,year,month,day,precision",
    [
        ("sene sitte aşere ve elf", 1016, None, None, "year"),
        ("sene seb‘a aşere ve elf", 1017, None, None, "year"),
        ("fî-gurreti Muharrem sene seb‘a aşere ve elf", 1017, 1, 1, "day"),
        ("Fi 14 Muharrem sene [1]178", 1178, 1, 14, "day"),
        ("Fî 27 Muharrem sene 926.", 926, 1, 27, "day"),
        ("Tahrîren fî evâsıtı Recebi’l-mu‘azzam sene 923.", 923, 7, None, "decade"),
        ("Tahrîren fî evâili âhiri’l-Cumâdeyn sene 919", 919, 6, None, "decade"),
        ("fî evâhiri Saferi’l-muzaffer sene 925", 925, 2, None, "decade"),
        ("fi’l-yevmi’t-tâsi‘ ve’l-ışrîn min-şehri Rebî‘i’l-evvel li-sene semân ve seb‘în ve mi’ete ve elf", 1178, 3, 29, "day"),
        ("Hurrire fi’l-yevmi’s-sâlis aşer min-şehri Cumâdelûlâ li-sene seb‘a ve semânîn ve mi’ete ve elf", 1187, 5, 13, "day"),
        ("Fi’l-yevmi’s-sâmin ve’l-ışrîn mine’l-Muharremi’l-harâm li sene seb‘a ve semânîn ve elf", 1087, 1, 28, "day"),
        ("Tahrîren fi’l-yevmi’r-râbi‘ aşer min-Şevvâli’l-mükerrem li-sene hamse ve elf", 1005, 10, 14, "day"),
        ("Fi’t-tâsi‘ min-Zilka‘deti’ş-şerîfe li-sene isneteyn ve seb‘în ve elf", 1072, 11, 9, "day"),
        ("Fî 9 Z sene [1]239", 1239, 12, 9, "day"),
        ("Fî-gurreti Ş sene 1258", 1258, 8, 1, "day"),
        ("Fî 8 Ca sene 1197", 1197, 5, 8, "day"),
        ("li-sene hamse ve sittîn ve tis‘a mi’e", 965, None, None, "year"),
        ("sene selâse ve tis‘a mi’e", 903, None, None, "year"),
    ],
)
def test_parse_expression(expr, year, month, day, precision):
    h = D.parse_expression(expr)
    assert (h.year, h.month, h.day, h.precision) == (year, month, day, precision)


def test_decade_ranges_are_ranges_not_points():
    h = D.parse_expression("fî evâili Muharrem sene 924")
    assert h.day is None and h.day_range == (1, 10)
    assert h.western_civil_start < h.western_civil_end


def test_never_fabricates_a_day_for_month_only():
    h = D.parse_expression("fî şehri Ramazân sene 1100")
    assert h.day is None and h.precision == "month"


def test_unresolved_without_year():
    h = D.parse_expression("fî 5 Receb")
    assert h.precision == "unresolved"


def test_abbreviated_year_needs_volume_range():
    h = D.parse_expression("Fî 3 Za sene 78", volume_years=(1178, 1184))
    assert h.year == 1178 and h.year_inferred_from_volume


def test_editor_supplied_pairs_agree():
    """Editors' own Hijri/Western pairs from the volume introductions. They use Julian dates before 1582
    and Gregorian after; a handful of pairs are typos in the books (year off by one etc.)."""
    pairs = json.loads((Path(__file__).parent / "data" / "editor_date_pairs.json").read_text())
    assert len(pairs) >= 100
    ok = 0
    for p in pairs:
        y, m, d = p["hijri"]
        jdn = D.hijri_to_jdn(y, m, d)
        gy, gm, gd = p["editor"]
        ref = D.julian_to_jdn(gy, gm, gd) if gy < 1582 else D.gregorian_to_jdn(gy, gm, gd)
        ok += abs(jdn - ref) <= D.UNCERTAINTY_DAYS_TABULAR
    assert ok / len(pairs) >= 0.9


def test_impossible_day_falls_back_to_month():
    hd = D.parse_expression("sene 991, 12 2200 Zilka‘desinin va‘desi", (990, 991))
    assert hd.precision in ("month", "unresolved")


def test_number_words_with_punctuation_and_case_endings():
    assert D.parse_expression("li-sene hamse ve sittîn ve mi’ete ve elf.", (1178, 1184)).year == 1165
    assert D.parse_expression("sene hamse ve semânîn ve tis‘a mi’e.", (985, 986)).year == 985
    assert D.parse_expression("sene sitte ve semânîn ve tis‘a mi’e’de", (985, 986)).year == 986


def test_elided_thousand_and_century():
    # earlier deeds quoted in a later register fall outside its own years
    assert D.parse_expression("iki yüz otuz iki senesi Zilka‘de’sinde", (1247, 1250)).year == 1232
    assert D.parse_expression("yüz bir senesi", (1247, 1250)).year == 1101
    assert D.parse_expression("otuz yedi senesi Şevvali’nin yirmi yedinci günü", (1241, 1242)).year == 1237
    assert D.parse_expression("li-sene ihdâ ve selâse mi’ete", (1300, 1301)).year == 1301
    assert D.parse_expression("sene tis‘a ve tis‘în ve tis‘a mi’e", (1241, 1242)).year == 999
    assert D.parse_expression("787 senesi R 11 günü", (1247, 1250)).year == 787  # explicit digits kept


def test_year_words_before_senesi_win():
    assert D.parse_expression("işbu seksen senesi on iki ay tamâmına değin", (1178, 1184)).year == 1180


def test_relative_period_is_not_a_year():
    hd = D.parse_expression("târîh-i kitâbdan iki sene üç ay mukaddem", (1178, 1184))
    assert hd.year is None and hd.precision == "unresolved"


def test_solar_month_dates():
    hd = D.parse_expression("fi 22 Temmuz sene [1]340", (1300, 1301))
    assert (hd.calendar, hd.gregorian_start) == ("rumi", "1924-07-22")
    hd = D.parse_expression("14 Kânûn-ı sânî sene [1]929", (1300, 1301))
    assert (hd.calendar, hd.gregorian_start) == ("gregorian", "1929-01-14")
    hd = D.parse_expression("1 Mart sene 1290", (1289, 1290))
    assert (hd.calendar, hd.gregorian_start) == ("rumi", "1874-03-13")


def test_unresolvable_abbreviated_year():
    hd = D.parse_expression("Cemâziyelevvel sene 12", (1300, 1301))
    assert hd.year is None and hd.precision == "unresolved"


def test_in_volume_reading_wins_and_durations_are_not_years():
    assert D.parse_expression("li-sene sitte ve erba‘în ve mi’ete", (1246, 1247)).year == 1246
    assert D.parse_expression("li-sene hamse ve mi’e", (1000, 1027)).year == 1005
    assert D.parse_expression("Muharreminden bir sene tamâmına", (964, 965)).year is None


def test_folio_marker_and_typo_inside_year():
    assert D.parse_expression("li-sene ihdâ [40b] ve semânîn ve elf", (1081, 1081)).year == 1081
    assert D.parse_expression("li-sene ihdâ ve semâmîn ve elf", (1081, 1081)).year == 1081


def test_tens_after_tens_is_a_misspelt_unit():
    assert D.parse_expression("li sene hamsîn ve semânîn ve elf", (1085, 1090)).year == 1085
    assert D.parse_expression("li sene seb‘în ve semânîn ve elf", (1085, 1090)).year == 1087
    assert D.parse_expression("sene selâsin ve seb‘în ve elf târihinden", (1081, 1081)).year == 1073


def test_editor_corrections_and_insertions():
    assert D.parse_expression("li-sene selâse [erba‘a] ve sittin ve elf", (1063, 1064)).year == 1064
    assert D.parse_expression("gurre-i Receb sene 1023 [1043]", (1042, 1044)).year == 1043
    assert D.parse_expression("sene tis‘a [aşer] ve tis‘a mi’e", (919, 927)).year == 919


def test_last_digit_only_and_otaz():
    assert D.parse_expression("işbu sene erba‘ Recebi’nin on birinci günü", (964, 965)).year == 964
    assert D.parse_expression("bin yüz otaz bir senesi Muharremi gurresi", (1128, 1133)).year == 1131


def test_plain_yuz_is_literal_and_hand_years():
    assert D.parse_expression("yüz kırk yedi senesi", (1247, 1250)).year == 1147
    assert D.parse_expression("Fi’l-yevmi’t-tâsi‘ min-Cemâziyelûlâ li-sene erba‘a ve sittin ve mi’e ve elf", (1063, 1064)).year == 1064


def test_struck_out_text_and_bade_elf():
    assert D.parse_expression("sene <<seb‘>> semân ve elf Saferü’nin gurresinde", (1024, 1081)).year == 1008
    assert D.parse_expression("li-sene semân ba‘de elf", (1024, 1081)).year == 1008
    assert D.parse_expression("li-sene ihdâ ve selâsîn ba‘de’l-elf", (1024, 1081)).year == 1031


def test_fused_hundreds():
    assert D.parse_expression("sene seb‘a ve seb‘în ve tis‘ami’e", (966, 978)).year == 977


def test_edition_spellings_usk001_tph002():
    from ottoman_ledger.dates import parse_expression as P
    assert P("Sene sitte ve sittin ve tis‘a-mi’e’nin yirmi yedinci günü", (966, 967)).year == 966
    assert P("17 Ramażān li-seneti ›amsin ve ‘işrîne ve tis‘i-mi’e", (919, 927)).year == 925
    assert P("min şühûri seneti ›amse ‘aşerate ve tis‘i-mi’e", (919, 927)).year == 915
    assert P("evâsıtı Muharrem şuhûr-ı sene sittun ve işrîn ve tis‘a mi’e", (919, 927)).year == 926
    assert P("sene erba‘a ve sittûn ve tis‘a mi’e", (1016, 1035)).year == 964
    assert P("Cumâdelûlâ sene isney ve tis‘în ve tis‘a mi’e", (993, 995)).year == 992
    assert P("min-şuhûr-i sene iseneteyn ve seb‘în ve elf", (1023, 1081)).year == 1072
    assert P("evvel-i Rebî‘ayn li-seneselâsîn ve elf.", (1023, 1081)).year == 1030
    assert P("Şa‘bani’l-mu‘azzam sene min şuhûr-ı sene seb‘a ve işrîn ve tis‘a mi’e", (919, 927)).year == 927


def test_tens_with_case_ending_and_fused_sene():
    assert D.parse_expression("Tahrîren fî evâsıtı Zilka‘de sene selâsîne ve tis‘a mi’e", (930, 936)).year == 930
    assert D.parse_expression("li-sene seb‘îne ve tis‘a-mi’e", (970, 971)).year == 970
    assert D.parse_expression("Fî evâhiri Cumâdelûlâsene 925", (924, 927)).year == 925
    assert D.parse_expression("Fî 28 Rebî‘ülâhirsene 1154", (1154, 1155)).year == 1154
    assert D.parse_expression("min şühûrisene seb‘a ve semânîn ve tis‘a mi’e Zilhicce", (987, 988)).year == 987
    # hand years also apply when the year is in digits
    assert D.parse_expression("Tahrîren fî evâhiri Saferi’l-muzaffer sene 491", (940, 942)).year == 941


def test_bracketed_gregorian_year_is_not_a_correction():
    assert D.parse_expression("Tahrîren fî gurre-i (…) min şuhûri sene 926 [1520]", (924, 927)).year == 926
    assert D.parse_expression("Fî 18 M sene [1]220 [1221].", (1221, 1222)).year == 1221
    assert D.parse_expression("sene hamse ve sitte yıllarının", (956, 963)).year == 955


def test_thousand_left_out_in_late_registers():
    late = (1280, 1329)
    assert D.parse_expression("fî 24 Şevval sene 302", late).year == 1302
    assert D.parse_expression("21 Ca sene 303", late).gregorian_start == "1886-02-25"
    rumi = D.parse_expression("fî 31 Mart sene 302", late)
    assert (rumi.calendar, rumi.gregorian_start) == ("rumi", "1886-04-12")
    assert D.parse_expression("sene 925", (919, 927)).year == 925
    assert D.parse_expression("fî 25 L sene 300", (1278, 1279)).year == 1300  # a later note beside the record
    assert D.parse_expression("14 ve 20 ve 21 Teşrîn-i evvel sene 908", late).gregorian_start == "1908-10-21"
    assert D.parse_expression("târîh-i İseviyye’nin sekiz yüz otuz yedi senesi Martı’nın yirminci günü", (1255, 1256)).gregorian_start == "1837-03-20"


def test_bracketed_century_and_min():
    """'sene [11]79' (digits supplied by the editors) and 'Fî 3 min-Zilhicce' (ist025)."""
    from ottoman_ledger.dates import registration_date

    pad = "huzûr-ı âlîlerine i‘lâm olundu. " * 3
    for text, ymd in (("Fî 20 B sene [11]79.", (1179, 7, 20)), ("Fî 22 min-Receb sene [11]79.", (1179, 7, 22)), ("Fî 27 min-Ş sene [11]79.", (1179, 8, 27)),
                      ("Fî 3 min-Zilhicce sene 1179.", (1179, 12, 3)), ("Fî-gurreti M sene [11]80.", (1180, 1, 1)), ("Fî 10 min-M sene [1]180.", (1180, 1, 10))):
        d = D.registration_date(pad + text, (1179, 1180))
        assert d and (d.year, d.month, d.day) == ymd, text


def test_words_between_the_day_and_the_month():
    from ottoman_ledger.dates import parse_expression
    for expr, day in (("Fî 16 min-şehri Ramazani’l-mübârek sene 1081", 16), ("Fî 9 şehri Rebî‘ülevvel sene 1081", 9), ("Fî 14 M [Muharrem] sene 1081", 14),
                      ("fî 12 yevmü’l-ahad Rebî‘ilevvel sene 1081", 12), ("Fi’l-yevmi’t-tâsiʻ ve’l-ışrîn min-Zilhicce sene 1081", 29),
                      ("sene 970 Ramazanı’nda", None)):
        assert parse_expression(expr, (1080, 1082)).day == day, expr


def test_date_before_the_goods_of_an_estate():
    from ottoman_ledger.dates import registration_date
    head = "Muhallefâtü’l-merhûm İbrahim Beşe. Vaka‘a’t-tahrîr fî-evâsıt-ı şehr-i Saferi’l-hayr li-sene erba‘a ve semânîn ve elf."
    d = D.registration_date(head + " Ayna 2 | 130 Mest 2 | 30 Hırdavat | 25 Kaftan | 250 Leğen | 130 Gömlek 1 | 146 Kuşak | 102 Satıl 1, tas 1 | 100" * 2, (1083, 1085))
    assert (d.year, d.month) == (1084, 2)
    assert registration_date(head + " Ba‘dehû mezbûr da‘vâ edip takrîr-i kelâm eyledikde suâl olundu." * 5, (1083, 1085)) is None


def test_months_of_an_account_are_not_its_date():
    from ottoman_ledger.dates import registration_date
    goods = " Asl: 37.200 | 20 Mahsûl | 300 Bakıye | 40 Harc | 200" * 5
    assert registration_date("Vakf-ı Hacı Ferhad, der-tahvîl-i Ahmed Beşe, gurre-i Muharrem sene 1043 ilâ-gāyeti Zilhicce sene-i minh." + goods, (1042, 1045)) is None
    assert registration_date("Vakf-ı Ferhad, an-gurre-i Receb sene 1043 ilâ-gāyeti Cemâziyelâhir sene 1044." + goods, (1042, 1045)) is None


def test_apostrophe_of_glt114_and_ezafe_teens():
    from ottoman_ledger.dates import registration_date
    day = lambda t, vy: (d := registration_date("Mâ hüve’l-vâki‘ bi’t-taleb ketb olundu ve gayruhum mine’l-huzzâr mâ vaka‘a kayd olundu. " * 2 + t, vy)) and (d.year, d.month, d.day)  # noqa: E731
    assert day("Fiˈs-sâmin veˈl-işrîn min-Şevvaliˈl-mükerrem li-sene erba‘a ve semânîn ve elf.", (1083, 1085)) == (1084, 10, 28)
    assert day("Fiˈl-hâmis-i aşer min-Zilhicce sene [10]83", (1083, 1085)) == (1083, 12, 15)
    assert day("Fi’l-yevmi’l-hâmis-i aşer min Cemâziyelevvel li sene 1077", (1076, 1078)) == (1077, 5, 15)
    assert day("huzûr-ı âlîlerine i‘lâm olundu. Fî 29 Zil‘ka‘de sene 1152.", (1152, 1153)) == (1152, 11, 29)
    assert day("huzûr-ı [âlîlerine i‘lâm olundu] Fî 24 [Re]ceb sene 1258", (1258, 1258)) == (1258, 7, 24)


def test_a_man_called_after_a_month_before_the_date():
    from ottoman_ledger.dates import find_dates
    d = find_dates("Hamza b. Mürsel ve Halil b. Şaban şehâdetleri ile sâbit olup kayd-ı sicil olundu Tahrîren fî 2 Cemâziyelevvel li-sene 971.", (970, 971))[-1]
    assert (d.year, d.month, d.day) == (971, 5, 2) and d.expression.startswith("Tahrîren")


def test_corrected_year_after_the_date():
    d = D.registration_date("huzûr-ı âlîlerine arz ve i‘lâm olundu. Fî 9 min-M sene 1209 [1207]", (1204, 1207))
    assert (d.year, d.month, d.day) == (1207, 1, 9) and d.expression.endswith("[1207]")
    d = D.registration_date("huzûr-ı âlîlerine arz ve ketb olundu. Fî 2 Muharrem sene 1162 [1163]", (1162, 1163))
    assert (d.year, d.month, d.day) == (1163, 1, 2)
    d = D.registration_date("huzûr-ı âlîlerine arz ve i‘lâm olunup bi’t-taleb ketb olundu. Tahrîren fî evâsıtı Cemâziyelâhir sene 926 [1520]", (924, 927))  # the Gregorian year
    assert d.year == 926
    d = D.registration_date("huzûr-ı âlîlerine arz ve i‘lâm olundu. Fî 19 Şa‘bân sene [12]59 [1257]", (1257, 1258))
    assert (d.year, d.month, d.day) == (1257, 8, 19)
    d = D.registration_date("huzûr-ı âlîlerine arz ve i‘lâm olunup bi’t-taleb ketb olundu. Fî 29 Zilhicce sene [1]300 [148] Bayram Ağa", (1300, 1301))  # a page number
    assert d.year == 1300


@pytest.mark.parametrize("expr, ymd, precision", [
    ("Fî ( ) min-S sene 1205", (1205, 2, None), "month"),  # the day left blank in the register
    ("Fî ( ) min-Za sene 1205", (1205, 11, None), "month"),
    ("Fî-selhi Ca [Cemâdelûlâ] sene 1205", (1205, 5, 30), "day"),
    ("Fî-selh-i Ra sene 1206", (1206, 3, 30), "day"),
    ("Fî 15 min-şehri R sene 1206", (1206, 4, 15), "day"),
    ("Fî 20 min-N sene1206", (1206, 9, 20), "day"),
    ("Fî 19 min-Receb sene 120[5]", (1205, 7, 19), "day"),
    ("Fî 2 min-Ca sene 1204", (1204, 5, 2), "day"),
])
def test_short_date_forms_of_usk531(expr, ymd, precision):
    d = D.registration_date("mûmâileyhin iltimâsıyla huzûr-ı âlîlerine i‘lâm olundu. " + expr, (1204, 1207))
    assert ((d.year, d.month, d.day), d.precision, d.expression) == (ymd, precision, expr)
