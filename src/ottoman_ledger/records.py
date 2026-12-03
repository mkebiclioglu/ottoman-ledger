"""Record segmentation and reconciliation for one volume.

Every published volume has two parallel structures:

* KONU BAŞLIKLARI (subject index): `N [folio-ref] editor heading / page`
* METİN (text): a bold heading `N [folio-ref] editor heading` followed by the
  transcription of the court record.

We parse both, align them, and report every disagreement. Text that sits
before the first record (cover notes) is kept as a preamble segment so that
no source text is silently dropped.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field

from .pdftext import PageText

# Heading in the text section. Tolerates "322- [57b-1]", "<<67 [17b-1]" (record crossed
# out in the manuscript) and a missing closing bracket ("150 [16b-3 Kosta ...").
HEAD_RE = re.compile(
    r"^\s*(?P<cancel><<)?\s*(?P<num>\d{1,5})\s*[-–.]?\s*\[(?P<ref>[^\]]{0,48}?)(?:\]|\s+(?=[A-ZÇĞİÖŞÜÂÎÛ‘’<(]))\s*(?P<title>.*)$"
)
HEAD_STRICT_RE = re.compile(
    r"^\s*(?P<cancel><<)?\s*(?P<num>\d{1,5})\s*[-–.]?\s*\[(?P<ref>[^\]]{0,60})\]\s*(?P<title>.*)$"
)


def match_heading(text: str):
    return HEAD_STRICT_RE.match(text) or HEAD_RE.match(text)


# Index entry; numbers are missing in a few volumes whose index font lacks digit glyphs.
INDEX_RE = re.compile(r"^\s*(?P<num>\d{0,5})\s*\[(?P<ref>[^\]]{0,48})\]\s*(?P<title>.*)$")
PAGE_TAIL_RE = re.compile(r"(?:/\s*|\.\s{1,3}|\s{2,})(?P<page>\d{1,4})\s*$")
FOLIO_RE = re.compile(r"\d+\s*[ab]|kapak|zahriye|derkenar|\d|^\s*[ab]\s*-", re.I)
INLINE_FOLIO_RE = re.compile(r"\[(\d{1,4}[ab])\]")
SOFT_HYPHEN = "­"
# Left parts after which a line-final hyphen is part of the transcription (izafet, Arabic article).
KEEP_HYPHEN_LEFT = re.compile(
    r"(?:^|[\s(\[])(?:el|ez|es|eş|ed|er|et|en|ec|ed|bi|li|fi|fî|min|an|alâ|ilâ|ani|ale|ve|bi’l|li’l|fi’l|ba‘de|kable|ibn|Ebu|Ebû|Ümm)-$",
    re.I,
)
IZAFET_RIGHT = re.compile(r"^(?:i|ı|u|ü|yi|yı|yu|yü)(?:\s|$|[,.;:])")


def norm_key(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^0-9a-z]", "", s.replace("ı", "i"))


def norm_ref(ref: str) -> str:
    return re.sub(r"\s+", "", ref.lower()).replace("–", "-")


@dataclass
class IndexEntry:
    seq: int
    num: int | None
    ref: str
    title: str
    printed_page: int | None
    pdf_page: int


@dataclass
class Record:
    volume_id: str
    seq: int  # order of appearance in the text section (1-based)
    num: int  # editor record number as printed
    ref: str  # manuscript folio reference as printed, e.g. "1a-1"
    folio_start: str | None
    folios: list[str]
    language_note: str | None  # e.g. "Arapça" -> record translated from Arabic by the editors
    cancelled: bool  # heading wrapped in << >> : crossed out in the manuscript
    heading: str
    index_heading: str | None
    index_printed_page: int | None
    pdf_page_start: int
    pdf_page_end: int
    printed_page_start: int | None
    printed_page_end: int | None
    text: str  # de-hyphenated running text
    text_lines: list[str]  # lines exactly as typeset (for audit)
    editor_notes: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    @property
    def record_id(self) -> str:
        return f"{self.volume_id}-{self.num:05d}" + ("" if "dup" not in " ".join(self.flags) else f"-s{self.seq}")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["record_id"] = self.record_id
        return d


def join_lines(lines: list[str]) -> str:
    out = ""
    glue = False  # previous line ended in a soft hyphen: join without space
    for raw in lines:
        stripped = raw.rstrip()
        soft = stripped.endswith(SOFT_HYPHEN)
        line = stripped.replace(SOFT_HYPHEN, "").strip()
        if not line:
            continue
        if not out:
            out, glue = line, soft
            continue
        if glue:
            out += line
        elif out.endswith("-") and not out.endswith(" -"):
            left_ok = KEEP_HYPHEN_LEFT.search(out[-12:]) is not None
            right_izafet = IZAFET_RIGHT.match(line) is not None
            if left_ok or right_izafet:
                out += line  # transcription hyphen: meclis-|i şer‘ , el-|Hâc
            else:
                out = out[:-1] + line  # typesetting hyphen: Pehli-|van
        else:
            out += " " + line
        glue = soft
    # Üsküdar 9 has Cyrillic 'і' typed for Latin 'i' throughout the transcription
    return re.sub(r"[ \t]+", " ", out).strip().replace("\u0456", "i")


def _line_iter(pages: list[PageText], start_page: int = 0):
    for p in pages[start_page:]:
        for l in p.lines:
            yield p, l


def parse_index(pages: list[PageText], text_start_page: int) -> list[IndexEntry]:
    entries: list[IndexEntry] = []
    cur: dict | None = None

    def flush():
        if not cur:
            return
        raw_lines = cur["lines"]
        page = None
        last = raw_lines[-1].rstrip()
        if re.fullmatch(r"\d{1,4}", last.strip()) and len(raw_lines) > 1:
            page = int(last.strip()); raw_lines = raw_lines[:-1]
        else:
            m = PAGE_TAIL_RE.search(last)
            if m:
                page = int(m.group("page")); raw_lines[-1] = last[: m.start()]
        title = join_lines(raw_lines).rstrip(" /")
        title = re.sub(r"\s*/\s*$", "", title).strip()
        entries.append(IndexEntry(seq=len(entries) + 1, num=cur["num"], ref=cur["ref"], title=title,
                                  printed_page=page, pdf_page=cur["pdf_page"]))

    # The index starts at the "KONU BAŞLIKLARI" title page (not the table-of-contents line,
    # which carries a page number); earlier pages are the editors' introduction, whose
    # prose cites folio refs like "(111 [22a-1])".
    index_start, found_title = 0, False
    for p in pages[:text_start_page]:
        if any(re.sub(r"\s+", "", l.text) == "KONUBAŞLIKLARI" for l in p.lines):
            index_start, found_title = p.page, True
            break
    for p, l in _line_iter(pages[index_start:text_start_page]):
        if l.role in ("header", "page_number", "slug"):
            continue
        m = INDEX_RE.match(l.text)
        if m and not l.bold and FOLIO_RE.search(m.group("ref") or "x") is not None and (m.group("num") or cur or entries or True):
            flush()
            num = int(m.group("num")) if m.group("num") else None
            cur = {"num": num, "ref": m.group("ref").strip(), "lines": [m.group("title")], "pdf_page": p.page}
        elif cur is not None and not l.bold:
            # continuation (or the page number of the entry on its own line)
            if l.text.strip() in ("K O N U B A Ş L I K L A R I", "KONU BAŞLIKLARI"):
                continue
            cur["lines"].append(l.text)
        elif cur is not None and l.bold:
            flush(); cur = None
    flush()
    # Without the index title page, guard against table-of-contents style false positives.
    return entries if found_title or len(entries) >= 5 else []


def segment(volume_id: str, pages: list[PageText]) -> tuple[list[Record], list[IndexEntry], dict]:
    # 1. heading candidates (bold, loose regex)
    cands = []
    for p, l in _line_iter(pages):
        if l.role != "body" or not l.bold:
            continue
        m = match_heading(l.text)
        if not m:
            continue
        ref = m.group("ref").strip()
        if not FOLIO_RE.search(ref):
            continue
        cands.append((p, l, m))
    if not cands:
        return [], [], {"error": "no headings"}

    # 2. Text starts at the first candidate numbered 1 (or the lowest number) that lies after
    #    the subject index; the index lines are not bold so they never appear here.
    first = next((c for c in cands if int(c[2].group("num")) in (0, 1)), cands[0])
    text_start_page = first[0].page
    index = parse_index(pages, text_start_page)
    idx_by_num: dict[int, list[IndexEntry]] = {}
    for e in index:
        if e.num is not None:
            idx_by_num.setdefault(e.num, []).append(e)

    # 3. accept headings in order; reject wild numbers that break the sequence and match no index entry
    accepted = []
    prev = 0
    for c in cands:
        p, l, m = c
        if p.page < text_start_page or (p.page == text_start_page and l.y0 < first[1].y0):
            continue
        n = int(m.group("num"))
        ref = norm_ref(m.group("ref"))
        in_index = any(norm_ref(e.ref) == ref for e in idx_by_num.get(n, []))
        plausible = prev < n <= prev + 12 or n == prev  # small gaps / duplicates
        if in_index or plausible or (not index and abs(n - prev) <= 12):
            accepted.append(c)
            prev = max(prev, n)

    # 4. build records
    accepted_ids = {id(c[1]) for c in accepted}
    records: list[Record] = []
    preamble: list[str] = []
    cur = None
    heading_mode = False
    index_iter_pos = 0
    by_seq_index = index if index and all(e.num is None for e in index) else None

    def close(rec_state):
        if rec_state is None:
            return
        rec, body, notes, last_page, last_printed = rec_state
        rec.text_lines = body
        rec.text = join_lines(body)
        rec.editor_notes = notes
        rec.pdf_page_end = last_page
        rec.printed_page_end = last_printed
        folios = []
        if rec.folio_start:
            folios.append(rec.folio_start)
        for f in INLINE_FOLIO_RE.findall(rec.text):
            if f not in folios:
                folios.append(f)
        rec.folios = folios
        if not rec.text.strip():
            rec.flags.append("empty_text")
        records.append(rec)

    for p, l in _line_iter(pages, text_start_page):
        if p.page == text_start_page and l.y0 < first[1].y0:
            if l.role == "body":
                preamble.append(l.text)
            continue
        if l.role in ("header", "page_number", "slug"):
            continue
        if id(l) in accepted_ids:
            close(cur)
            m = match_heading(l.text)
            n = int(m.group("num"))
            ref_raw = m.group("ref").strip()
            parts = [x.strip() for x in ref_raw.split(",")]
            folio_ref = parts[0]
            lang = ", ".join(parts[1:]) or None
            fm = re.match(r"(\d{1,4}\s*[ab])", folio_ref.replace(" ", ""))
            rec = Record(
                volume_id=volume_id, seq=len(records) + 1, num=n, ref=ref_raw, folio_start=fm.group(1) if fm else None,
                folios=[], language_note=lang, cancelled=bool(m.group("cancel")), heading=m.group("title").strip(),
                index_heading=None, index_printed_page=None, pdf_page_start=p.page, pdf_page_end=p.page,
                printed_page_start=p.printed_page, printed_page_end=p.printed_page, text="", text_lines=[],
            )
            if m.group("cancel"):
                rec.flags.append("cancelled_in_manuscript")
            cur = [rec, [], [], p.page, p.printed_page]
            heading_mode = True
            continue
        if cur is None:
            continue
        rec = cur[0]
        if heading_mode and l.bold and l.role == "body":
            rec.heading = (rec.heading + " " + l.text.strip()).strip() if not rec.heading.endswith("-") else rec.heading[:-1] + l.text.strip()
            continue
        heading_mode = False
        if l.role == "footnote":
            cur[2].append(l.text)
        else:
            cur[1].append(l.text)
        cur[3] = p.page
        cur[4] = p.printed_page if p.printed_page is not None else cur[4]
    close(cur)

    # 5. align with index
    recon = reconcile(records, index)
    recon["preamble"] = join_lines(preamble)
    recon["text_start_pdf_page"] = text_start_page
    return records, index, recon


def reconcile(records: list[Record], index: list[IndexEntry]) -> dict:
    out: dict = {"n_text_records": len(records), "n_index_entries": len(index)}
    nums = [r.num for r in records]
    dup = sorted({n for n in nums if nums.count(n) > 1})
    for r in records:
        if r.num in dup:
            r.flags.append("dup_number")
    out["duplicate_numbers"] = dup
    if records:
        expected = set(range(1, max(nums) + 1))
        out["numbers_missing_in_text"] = sorted(expected - set(nums))
    if not index:
        out["index_alignment"] = "no index parsed"
        return out
    if all(e.num is None for e in index):
        # positional alignment (index font without digits)
        for r, e in zip(records, index):
            r.index_heading, r.index_printed_page = e.title, e.printed_page
            if norm_key(e.title)[:40] != norm_key(r.heading)[:40]:
                r.flags.append("heading_differs_from_index")
        out["index_alignment"] = "positional"
        out["count_difference"] = len(records) - len(index)
        return out
    by_key = {}
    for e in index:
        by_key.setdefault((e.num, norm_ref(e.ref)), []).append(e)
    by_num = {}
    for e in index:
        by_num.setdefault(e.num, []).append(e)
    matched = set()
    for r in records:
        cand = by_key.get((r.num, norm_ref(r.ref))) or by_num.get(r.num) or []
        cand = [e for e in cand if e.seq not in matched]
        if cand:
            e = cand[0]
            matched.add(e.seq)
            r.index_heading, r.index_printed_page = e.title, e.printed_page
            if norm_ref(e.ref) != norm_ref(r.ref):
                r.flags.append("folio_ref_differs_from_index")
            if norm_key(e.title)[:40] != norm_key(r.heading)[:40]:
                r.flags.append("heading_differs_from_index")
        else:
            r.flags.append("not_in_index")
    out["index_entries_without_text"] = [
        {"num": e.num, "ref": e.ref, "title": e.title, "printed_page": e.printed_page} for e in index if e.seq not in matched
    ]
    out["text_records_without_index"] = [r.num for r in records if "not_in_index" in r.flags]
    out["index_alignment"] = "by_number"
    return out
