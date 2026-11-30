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
