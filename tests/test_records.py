import os
from pathlib import Path

import pytest

from ottoman_ledger.pdftext import Line, PageText, _span_text
from ottoman_ledger.records import join_lines, match_heading, segment


def L(page, y, text, bold=False, size=11.5, role="body"):
    return Line(page=page, y0=y, y1=y + 10, x0=70, x1=500, size=size, font="MinionPro-Bold" if bold else "MinionPro-Regular",
                bold=bold, text=text, role=role)


def test_ligature_space_is_dropped():
    # 'deft er': the space glyph overlaps the following glyph
    chars = [{"c": c, "bbox": (x, 0, x + w, 10)} for c, x, w in
             [("d", 0, 5), ("e", 5, 5), ("f", 10, 3), ("t", 13, 3), (" ", 16, 2.6), ("e", 16.05, 5), ("r", 21, 4)]]
    assert _span_text(chars) == "defter"
    chars2 = [{"c": c, "bbox": (x, 0, x + w, 10)} for c, x, w in [("a", 0, 5), (" ", 5, 2.6), ("b", 7.6, 5)]]
    assert _span_text(chars2) == "a b"


@pytest.mark.parametrize("text,num,ref,cancel", [
    ("9 [2a-1] Pehlivan Mustafa’nın bağını sattığı", 9, "2a-1", False),
    (" 322- [57b-1] Şaban b. Mehmed’e emânet", 322, "57b-1", False),
    ("<<67 [17b-1] Ahmed b. Mehmed’in borcu", 67, "17b-1", True),
    ("4 [1a-2, Arapça] Eksik Hüküm", 4, "1a-2, Arapça", False),
    ("1 [İç Kapak-1] Zeyrek fırını", 1, "İç Kapak-1", False),
    ("150 [16b-3 Kosta b. Manol’un kardeşiyle", 150, "16b-3", False),
])
def test_heading_variants(text, num, ref, cancel):
    m = match_heading(text)
    assert m and int(m.group("num")) == num and m.group("ref").strip() == ref and bool(m.group("cancel")) == cancel


def test_join_lines_hyphenation():
    lines = ["sâkin Pehli­", "van Mustafa b. Ömer meclis-", "i şer‘de el-", "Hâc Ali", "Hü-", "seyin"]
    assert join_lines(lines) == "sâkin Pehlivan Mustafa b. Ömer meclis-i şer‘de el-Hâc Ali Hüseyin"


def test_segment_index_and_text_reconcile():
    idx = PageText(page=0, width=567, height=765, lines=[
        L(0, 90, "KONU BAŞLIKLARI", bold=True),
        L(0, 120, "1 [1a-1] Kasap Veli’nin kefil olduğu / 35"),
        L(0, 140, "2 [1a-2] Ölen Esteban’ın terekesinin varislerine"),
        L(0, 155, "taksim olunduğu / 35"),
    ])
    txt = PageText(page=1, width=567, height=765, printed_page=35, lines=[
        L(1, 60, "35", role="page_number"),
        L(1, 100, "[Dış Kapak]"),
        L(1, 130, "1 [1a-1] Kasap Veli’nin kefil olduğu", bold=True),
        L(1, 150, "Kasab Veli Beşe huzûr-ı şer‘de kefil olup"),
        L(1, 170, "2 [1a-2] Ölen Esteban’ın terekesinin varislerine", bold=True),
        L(1, 185, "taksim olunduğu", bold=True),
        L(1, 205, "Beygir 6 aded", size=9.0),
        L(1, 225, "Yekûn 248", size=9.0),
    ])
    recs, index, recon = segment("tst001", [idx, txt])
    assert [r.num for r in recs] == [1, 2]
    assert recs[1].heading == "Ölen Esteban’ın terekesinin varislerine taksim olunduğu"
    assert recs[1].index_heading == "Ölen Esteban’ın terekesinin varislerine taksim olunduğu"
    assert recs[1].index_printed_page == 35 and recs[1].printed_page_start == 35
    assert "Yekûn 248" in recs[1].text  # small-font tables stay in the record text
    assert recon["preamble"] == "[Dış Kapak]"
    assert recon["index_entries_without_text"] == [] and recon["text_records_without_index"] == []


SRC = Path(os.environ.get("OTTOMAN_LEDGER_SOURCES", "~/Downloads/kadisicilleri")).expanduser()


@pytest.mark.skipif(not (SRC / "ada001.pdf").exists(), reason="source PDFs not available")
def test_real_volume_ada001(tmp_path):
    from ottoman_ledger.pdftext import load_or_extract

    pages, _ = load_or_extract(SRC / "ada001.pdf", tmp_path)
    recs, index, recon = segment("ada001", pages)
    assert len(recs) == 182 and len(index) == 182
    r9 = next(r for r in recs if r.num == 9)
    assert "Pehlivan Mustafa b. Ömer" in r9.text and "kırk dört bin dört yüz seksen akçe" in r9.text
