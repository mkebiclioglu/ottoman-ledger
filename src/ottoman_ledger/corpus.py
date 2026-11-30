"""Stage 1 (deterministic, no LLM): PDFs -> records.jsonl, volumes.jsonl, reconciliation.json."""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import dates as D
from .pdftext import EXTRACTOR_VERSION, load_or_extract
from .records import segment
from .volumes import parse_volume, read_labels


def text_hash(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def _process(args):
    pdf, cache_dir, label = args
    pages, sha = load_or_extract(Path(pdf), Path(cache_dir))
    vid = Path(pdf).stem
    recs, index, recon = segment(vid, pages)
    vol = parse_volume(vid, label, pages, recon.get("text_start_pdf_page", 0))
    vy = (vol.hijri_start, vol.hijri_end) if vol.hijri_start else None
    out = []
    for r in recs:
        d = r.to_dict()
        reg = D.registration_date(r.text, vy)
        d["registration_date_deterministic"] = reg.to_dict() if reg else None
        d["all_date_expressions_deterministic"] = [x.to_dict() for x in D.find_dates(r.text, vy)]
        d["source_filename"] = Path(pdf).name
        d["source_sha256"] = sha
        d["source_url"] = vol.source_url
        d["text_sha256_16"] = text_hash(r.text)
        d["n_chars"] = len(r.text)
        d["has_replacement_char"] = "�" in r.text
        out.append(d)
    recon.update({"volume_id": vid, "stated_record_count": vol.stated_record_count, "pdf_pages": len(pages),
                  "source_sha256": sha})
    return vol.to_dict(), out, [e.__dict__ for e in index], recon


def build_corpus(src_dir: Path, out_dir: Path, cache_dir: Path, workers: int = 8) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    labels = read_labels(src_dir / "_report.txt")
    pdfs = sorted(src_dir.glob("*.pdf"))
    vols, recons = [], []
    n = 0
    with open(out_dir / "records.jsonl", "w", encoding="utf-8") as fr, \
            open(out_dir / "index_entries.jsonl", "w", encoding="utf-8") as fi, \
            ProcessPoolExecutor(workers) as ex:
        for vol, recs, idx, recon in ex.map(_process, [(str(p), str(cache_dir), labels.get(p.stem, "")) for p in pdfs]):
            vols.append(vol)
            recons.append(recon)
            for r in recs:
                fr.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
            for e in idx:
                e["volume_id"] = vol["volume_id"]
                fi.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(out_dir / "volumes.jsonl", "w", encoding="utf-8") as f:
        for v in vols:
            f.write(json.dumps(v, ensure_ascii=False) + "\n")
    summary = {
        "extractor_version": EXTRACTOR_VERSION,
        "n_volumes": len(vols),
        "n_text_records": n,
        "n_index_entries": sum(r["n_index_entries"] for r in recons),
        "volumes_fully_reconciled": sum(
            1 for r in recons
            if not r.get("index_entries_without_text") and not r.get("text_records_without_index")
            and not r.get("duplicate_numbers") and not r.get("numbers_missing_in_text")
        ),
        "per_volume": recons,
    }
    (out_dir / "reconciliation.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    manifest = [{"source_filename": p.name, "bytes": p.stat().st_size} for p in pdfs]
    (out_dir / "source_manifest.json").write_text(json.dumps(manifest, indent=1))
    return summary
