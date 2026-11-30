"""Volume-level metadata parsed from the title pages and the download report."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .pdftext import PageText

SOURCE_PAGE_URL = "https://kadisicilleri.org/?blm=yayin&nerede={vid}"

COURT_CODES = {
    "ada": "Adalar Mahkemesi", "ahi": "Ahi Çelebi Mahkemesi", "ana": "Anadolu Sadareti Mahkemesi",
    "bab": "Bab Mahkemesi", "blt": "Balat Mahkemesi", "bsk": "Beşiktaş Mahkemesi", "dpm": "Davud Paşa Mahkemesi",
    "evk": "Evkaf-ı Hümâyûn", "evm": "Evkaf Muhasebesi", "eyp": "Eyüp Mahkemesi", "glt": "Galata Mahkemesi",
    "has": "Hasköy Mahkemesi", "ist": "İstanbul Mahkemesi", "krt": "Kartal Mahkemesi",
    "ksm": "Kısmet-i Askeriye Mahkemesi", "mah": "Mahfel-i Şer‘iyyât Mahkemesi", "mpm": "Mahmudpaşa Mahkemesi",
    "rsm": "Rumeli Sadâreti Mahkemesi", "tph": "Tophane Mahkemesi", "usk": "Üsküdar Mahkemesi",
}
# Approximate seat of each court, used as the default *court* location (not event location).
COURT_SEAT = {
    "ada": "Adalar (Kartal)", "ahi": "İstanbul (Fatih)", "ana": "İstanbul (Fatih)", "bab": "İstanbul (Fatih)",
    "blt": "Balat (Fatih)", "bsk": "Beşiktaş", "dpm": "Davutpaşa (Fatih)", "evk": "İstanbul (Fatih)",
    "evm": "İstanbul (Fatih)", "eyp": "Eyüp", "glt": "Galata (Beyoğlu)", "has": "Hasköy (Beyoğlu)",
    "ist": "İstanbul (Fatih)", "krt": "Kartal", "ksm": "İstanbul (Fatih)", "mah": "İstanbul (Fatih)",
    "mpm": "Mahmutpaşa (Fatih)", "rsm": "İstanbul (Fatih)", "tph": "Tophane (Beyoğlu)", "usk": "Üsküdar",
}


@dataclass
class Volume:
    volume_id: str
    court_code: str
    court_name: str
    register_number: int
    label: str
    series: str  # "ISAM 2010-2012" (first 40) or "Kültür AŞ 2019" (second 60)
    series_volume_no: int | None
    hijri_start: int | None
    hijri_end: int | None
    gregorian_start: int | None
    gregorian_end: int | None
    publication_year: int | None
    isbn: list[str]
    contributors: str | None
    source_url: str
    stated_record_count: int | None

    def to_dict(self) -> dict:
        return asdict(self)


RANGE_RE = re.compile(r"\(\s*H\.?\s*(\d{3,4})\s*[-–]\s*(\d{3,4})\s*/\s*(?:M\.?\s*)?(\d{3,4})\s*[-–]\s*(\d{3,4})\s*\)")
RANGE_RE2 = re.compile(r"\(\s*H\.?\s*(\d{3,4})(?:\s*[-–]\s*(\d{3,4}))?\s*/\s*(?:M\.?\s*)?(\d{3,4})(?:\s*[-–]\s*(\d{2,4}))?\s*\)")


def parse_volume(volume_id: str, label: str, pages: list[PageText], text_start_page: int) -> Volume:
    front = "\n".join(l.text for p in pages[: max(text_start_page, 1)] for l in p.lines)
    first8 = "\n".join(l.text for p in pages[:8] for l in p.lines)
    hs = he = gs = ge = None
    m = RANGE_RE.search(first8.replace("\n", " "))
    if m:
        hs, he, gs, ge = map(int, m.groups())
    else:
        m2 = RANGE_RE2.search(first8.replace("\n", " "))
        if m2:
            hs = int(m2.group(1))
            he = int(m2.group(2) or m2.group(1))
            gs = int(m2.group(3))
            ge = int(m2.group(4) or m2.group(3))
            if ge < 100:
                ge = int(str(gs)[:2] + m2.group(4))
    series_no = None
    sm = re.search(r"İSTANBUL KADI SİCİLLERİ\s+(\d{1,3})", first8)
    if sm:
        series_no = int(sm.group(1))
    pub = None
    pm = re.search(r"İstanbul,\s*(?:[A-Za-zÇĞİÖŞÜçğıöşü]+\s+)?(20\d\d)", first8)
    if pm:
        pub = int(pm.group(1))
    isbn = sorted(set(re.findall(r"ISBN\s*([\d\-]{13,17})", first8)))
    series = "İstanbul Kadı Sicilleri, Kültür AŞ / Medipol (2019)" if "Medipol" in first8 or "Kültür AŞ" in first8 else \
        "İstanbul Kadı Sicilleri, İSAM (2008-2012)"
    contrib = None
    cm = re.search(r"Hazırlayanlar\s*\n(.+)", first8) or re.search(r"ÇEVİRİ YAZI\s*/\s*MUKABELE\s*\n(.+)", first8)
    if cm:
        contrib = cm.group(1).strip()
    stated = None
    for rx in (r"toplam kayıt sayısı\s*(\d{2,5})", r"(\d{2,5})\s+kayıt\s+(?:bulunmaktadır|vardır|yer almaktadır|ihtiva)",
               r"toplam\s+(\d{2,5})\s+(?:kayıt|hüküm|belge)"):
        mm = re.search(rx, front.replace("­", "").replace("\n", " "), re.I)
        if mm:
            stated = int(mm.group(1))
            break
    code = volume_id[:3]
    return Volume(
        volume_id=volume_id, court_code=code, court_name=COURT_CODES.get(code, code),
        register_number=int(volume_id[3:]), label=label, series=series, series_volume_no=series_no,
        hijri_start=hs, hijri_end=he, gregorian_start=gs, gregorian_end=ge, publication_year=pub, isbn=isbn,
        contributors=contrib, source_url=SOURCE_PAGE_URL.format(vid=volume_id), stated_record_count=stated,
    )


def read_labels(report_path) -> dict[str, str]:
    labels = {}
    try:
        for line in open(report_path, encoding="utf-8"):
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2 and re.fullmatch(r"[a-z]{3}\d{3}", parts[0]):
                labels[parts[0]] = parts[1]
    except FileNotFoundError:
        pass
    return labels
