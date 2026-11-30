"""Deterministic text-layer extraction from the İstanbul Kadı Sicilleri PDFs.

The PDFs carry a real text layer (no OCR needed). Two problems have to be
handled when rebuilding lines:

* Ligature glyphs (fi, ff, ft, fl) are followed by a spurious space glyph
  that overlaps the next character ("deft er", "kefi l"). We rebuild every
  line from individual glyphs and drop a space whose neighbours touch.
* Running headers in the 2010-2012 series use a font with a broken ToUnicode
  map ("ñ 6 7 $ 1 % 8 /"), so headers are identified by position and
  repetition, never by their text.

Output is a list of Line objects per page carrying geometry, font and a
role (body / heading / header / page_number / footnote).
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pymupdf

EXTRACTOR_VERSION = "7"  # bump to invalidate caches when extraction logic changes
LIGATURE_SPACE_GAP = 0.6  # pt; a real space leaves a gap close to its own width (~2.3-2.6pt)

# Private-use / presentation-form ligatures, normalised to plain letters.
LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "ft", "ﬆ": "st"}
# Adobe old-style figures live in the Private Use Area (U+F730-F739) in several volumes,
# and Symbol-encoded fonts map ASCII to U+F020-F07E. Both are folded back to ASCII.
for _d in range(10):
    LIGATURES[chr(0xF730 + _d)] = str(_d)
for _o in range(0x20, 0x7F):
    LIGATURES[chr(0xF000 + _o)] = chr(_o)


@dataclass
class Line:
    page: int  # 0-based PDF page index
    y0: float
    y1: float
    x0: float
    x1: float
    size: float
    font: str
    bold: bool
    text: str
    role: str = "body"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PageText:
    page: int
    width: float
    height: float
    lines: list[Line] = field(default_factory=list)
    printed_page: int | None = None


def _span_text(chars: list[dict]) -> str:
    out: list[str] = []
    n = len(chars)
    for i, ch in enumerate(chars):
        c = ch["c"]
        if c == " " and 0 < i < n - 1:
            prev_end = chars[i - 1]["bbox"][2]
            next_start = chars[i + 1]["bbox"][0]
            prev_c = chars[i - 1]["c"]
            # A space glyph squeezed between touching glyphs is a ligature artefact.
            if next_start - prev_end < LIGATURE_SPACE_GAP and prev_c != " ":
                continue
        out.append(LIGATURES.get(c, c))
    return "".join(out)


def _is_bold(font: str, flags: int) -> bool:
    return bool(flags & 16) or "Bold" in font or "bold" in font or "Black" in font or "Semibold" in font


def extract_page(page: pymupdf.Page) -> PageText:
    if page.rotation:
        # Some Ghostscript-produced volumes store pages rotated 90 degrees; normalise so that
        # glyph geometry runs left-to-right and top-to-bottom.
        page.remove_rotation()
    d = page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP)
    pt = PageText(page=page.number, width=page.rect.width, height=page.rect.height)
    raw_lines = []
    block_of: dict[int, int] = {}  # id(Line) -> block index
    for bi, b in enumerate(d["blocks"]):
        for ln in b.get("lines", []):
            spans = ln["spans"]
            if not spans:
                continue
            text = "".join(_span_text(s["chars"]) for s in spans)
            if not text.strip():
                continue
            # dominant span = longest
            dom = max(spans, key=lambda s: len(s["chars"]))
            bold_chars = sum(len(s["chars"]) for s in spans if _is_bold(s["font"], s["flags"]))
            total = sum(len(s["chars"]) for s in spans) or 1
            x0, y0, x1, y1 = ln["bbox"]
            raw_lines.append(
                Line(
                    page=page.number,
                    y0=round(y0, 1),
                    y1=round(y1, 1),
                    x0=round(x0, 1),
                    x1=round(x1, 1),
                    size=round(dom["size"], 1),
                    font=dom["font"],
                    bold=bold_chars / total > 0.6,
                    text=unicodedata.normalize("NFC", text.rstrip()),
                )
            )
            block_of[id(raw_lines[-1])] = bi
    raw_lines = _merge_table_cells(raw_lines, block_of, page.rect.width)
    # Merge fragments that share a baseline (PyMuPDF sometimes splits a visual line).
    raw_lines.sort(key=lambda l: (round(l.y1), l.x0))
    merged: list[Line] = []
    for l in raw_lines:
        if merged and abs(merged[-1].y1 - l.y1) < 1.5 and l.x0 >= merged[-1].x1 - 1 and merged[-1].size == l.size:
            m = merged[-1]
            gap = l.x0 - m.x1
            m.text = m.text + (" " if gap > 1.2 else "") + l.text.lstrip()
            m.x1 = l.x1
            m.bold = m.bold and l.bold
        else:
            merged.append(l)
    pt.lines = merged
    return pt


def _join_cell(parts: list[str]) -> str:
    out = ""
    for t in parts:
        out = out + t if (out.endswith("-") or out.endswith("\u00ad") or not out) else out + " " + t
    return out.replace("\u00ad", "")


def _merge_table_cells(lines: list[Line], block_of: dict[int, int], page_width: float) -> list[Line]:
    """Grid tables (narh lists, inventories, estate shares) are typeset cell by cell: item / unit /
    price stacked inside a cell, cells side by side. Plain line order reads them column by column
    or interleaved. Narrow lines with a side-by-side neighbour are treated as table material;
    lines stacked directly under each other with similar centres form one cell; cells whose
    vertical extents overlap form one row, emitted as a single line with cells joined by ' | '."""
    W = page_width

    def narrow(l):
        return (l.x1 - l.x0) < 0.3 * W and not (l.bold and re.match(r"^\s*\d+\s*\[", l.text))

    nar = [l for l in lines if narrow(l)]
    cand = [l for l in nar if any(m is not l and abs(m.y0 - l.y0) < 8 and (m.x0 >= l.x1 - 1 or m.x1 <= l.x0 + 1) for m in nar)]
    if len(cand) < 6:
        return lines
    cand_ids = {id(l) for l in cand}
    cells: list[list[Line]] = []
    for l in sorted(cand, key=lambda l: (l.y0, l.x0)):
        cx = (l.x0 + l.x1) / 2
        best = None
        for c in cells:
            last = c[-1]
            gap = l.y0 - last.y1
            if -1 <= gap < 2.8 and abs((last.x0 + last.x1) / 2 - cx) < 30:
                best = c
        if best is not None:
            best.append(l)
        else:
            cells.append([l])
    # also absorb narrow lines directly below a cell that had no side-by-side partner of their own
    cell_lines = []
    for c in cells:
        cell_lines.append(Line(page=c[0].page, y0=min(x.y0 for x in c), y1=max(x.y1 for x in c), x0=min(x.x0 for x in c),
                               x1=max(x.x1 for x in c), size=c[0].size, font=c[0].font, bold=all(x.bold for x in c),
                               text=_join_cell([x.text.strip() for x in c])))
    cell_lines.sort(key=lambda c: (c.y0, c.x0))
    rows: list[list[Line]] = []
    for c in cell_lines:
        if rows and any(min(c.y1, r.y1) - max(c.y0, r.y0) > 0.3 * max(1.0, min(c.y1 - c.y0, r.y1 - r.y0)) for r in rows[-1]):
            rows[-1].append(c)
        else:
            rows.append([c])
    out = [l for l in lines if id(l) not in cand_ids]
    for r in rows:
        r.sort(key=lambda c: c.x0)
        y0 = min(c.y0 for c in r)
        out.append(Line(page=r[0].page, y0=y0, y1=y0 + 1.0, x0=r[0].x0, x1=r[-1].x1, size=r[0].size, font=r[0].font,
                        bold=all(c.bold for c in r), text=" | ".join(c.text for c in r)))
    return out


def _norm_header(text: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", "", text))


def classify(pages: list[PageText]) -> None:
    """Assign roles to lines using geometry and cross-page repetition."""
    if not pages:
        return
    # body font size = most common size weighted by characters
    sizes: Counter = Counter()
    for p in pages:
        for l in p.lines:
            sizes[l.size] += len(l.text)
    body_size = sizes.most_common(1)[0][0] if sizes else 11.0

    # Repetition of top-band texts across pages -> running header.
    top_counts: Counter = Counter()
    for p in pages:
        for l in p.lines:
            if l.y0 < p.height * 0.2:
                top_counts[_norm_header(l.text)] += 1
    repeated = {k for k, v in top_counts.items() if v >= 5}

    # Printed folios sit at fixed positions; find them so that digits in tables are not
    # mistaken for page numbers.
    pos_counts: Counter = Counter()
    for p in pages:
        for l in p.lines:
            if re.fullmatch(r"\d{1,4}", l.text.strip()) and (l.y0 < p.height * 0.2 or l.y0 > p.height * 0.84):
                pos_counts[round(l.y0)] += 1
    folio_ys = [y for y, c in pos_counts.items() if c >= max(5, len(pages) // 20)]

    for p in pages:
        for l in p.lines:
            t = l.text.strip()
            top = l.y0 < p.height * 0.2
            if re.fullmatch(r"\d{1,4}", t) and any(abs(l.y0 - y) <= 3 for y in folio_ys):
                l.role = "page_number"
                p.printed_page = int(t)
            elif SLUG_RE.search(t):
                l.role = "slug"  # InDesign print slug, e.g. "Eyup 19 nolu sicil.indd 319 31.05.2011 19:12:03"
            elif top and "[" not in t and (_norm_header(t) in repeated or l.font.startswith("Goudy") or LETTERSPACED_RE.fullmatch(t)):
                l.role = "header"
            else:
                l.role = "body"
        _mark_footnotes(p, body_size)


SLUG_RE = re.compile(r"\.indd\b|\d{2}\.\d{2}\.\d{4}\s+\d{2}:\d{2}:\d{2}")
LETTERSPACED_RE = re.compile(r"(?:\S ){4,}\S(?:\s+\S)*")
FOOTNOTE_START_RE = re.compile(r"^\s*(?:\*+|\d{1,2}(?:\s{2,}|\t))\s*\S|^\s*\*+\s*$")


def _mark_footnotes(p: PageText, body_size: float) -> None:
    """Editorial footnotes: a small-font cluster below the last body-size line of the page
    whose first line starts with a footnote marker. Small-font lines elsewhere are tables
    (inventories, price lists) and stay in the record text."""
    content = [l for l in p.lines if l.role == "body"]
    if not content:
        return
    big = [l for l in content if l.size >= body_size - 1.2 or l.bold]
    last_big = max((l.y1 for l in big), default=0.0)
    tail = sorted([l for l in content if l.y0 >= last_big - 0.5 and l.size < body_size - 1.2 and not l.bold], key=lambda l: l.y0)
    if tail and FOOTNOTE_START_RE.match(tail[0].text):
        for l in tail:
            l.role = "footnote"


def pdf_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_pdf(path: Path) -> list[PageText]:
    doc = pymupdf.open(path)
    pages = [extract_page(doc[i]) for i in range(doc.page_count)]
    classify(pages)
    # Fill printed page numbers by interpolation where a page lacks a printed folio.
    last_idx, last_no = None, None
    for p in pages:
        if p.printed_page is not None:
            last_idx, last_no = p.page, p.printed_page
        elif last_no is not None:
            p.printed_page = None  # keep None; inferred numbers stored separately
    return pages


def load_or_extract(pdf: Path, cache_dir: Path) -> tuple[list[PageText], str]:
    """Cached extraction keyed by file hash (idempotent, restartable)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = pdf_sha256(pdf)
    cache = cache_dir / f"{pdf.stem}.{digest[:16]}.v{EXTRACTOR_VERSION}.jsonl"
    if cache.exists():
        pages: dict[int, PageText] = {}
        with open(cache, encoding="utf-8") as f:
            meta = json.loads(f.readline())
            for p in meta["pages"]:
                pages[p["page"]] = PageText(page=p["page"], width=p["width"], height=p["height"], printed_page=p["printed_page"])
            for line in f:
                d = json.loads(line)
                pages[d["page"]].lines.append(Line(**d))
        return [pages[i] for i in sorted(pages)], digest
    pages = extract_pdf(pdf)
    tmp = cache.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps({"pdf": pdf.name, "sha256": digest, "pages": [
            {"page": p.page, "width": p.width, "height": p.height, "printed_page": p.printed_page} for p in pages]}, ensure_ascii=False) + "\n")
        for p in pages:
            for l in p.lines:
                f.write(json.dumps(l.to_dict(), ensure_ascii=False) + "\n")
    tmp.replace(cache)
    return pages, digest
