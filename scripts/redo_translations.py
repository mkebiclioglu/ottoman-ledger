"""Ask again for translations that repeat the source or carry over the header of the request (see ottoman_ledger.translations).

Only the faulty translation is asked for, with an instruction that names the fault; nothing else in the record
changes. An answer is accepted if it is complete, passes the same checks, has a sensible length and names no figure that is not
in the record; otherwise it is asked for once more and then left as it was and listed. Accepted answers are kept in
work/retranslations/<record>.json and logged in record_ambiguity_flags, so the script can be stopped and run again.

Usage: python scripts/redo_translations.py [--check] [--budget USD] [--limit N] [--concurrency N] <volume_id> ...
"""
import argparse
import asyncio
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger.cli import load_config, load_records, load_volumes, model_spec, paths  # noqa: E402
from ottoman_ledger.dates import parse_expression  # noqa: E402
from ottoman_ledger.extract import chunk_text, latin_only  # noqa: E402
from ottoman_ledger.llm import Client, parse_json_text, with_retries  # noqa: E402
from ottoman_ledger.translations import ENGLISH, FOREIGN, HEADER, copied_share, problems, strange_figures  # noqa: E402

MODEL = os.environ.get("LEDGER_MODEL", "hy4-flash")
D, KEEP = ROOT / "work" / "extractions" / MODEL, ROOT / "work" / "retranslations"
COMMON = ("Translate completely, sentence by sentence, without summarising or explaining. Keep the names of persons and places as "
          "transcribed; keep technical terms (hüccet, ikrâr, vakıf, mehr, akçe, guruş ...) with a brief gloss in parentheses at "
          "first use. Keep editorial marks: ( ), [ ], ?, << >>. Copy figures exactly; write sums given in words as words. "
          "Give the translation only, without a heading or a note, as JSON: {\"translation\": \"...\"}. Inside the text write quotation "
          "marks as \u201c \u201d, never as the straight double quote.")
SCHEMA = latin_only({"type": "object", "properties": {"translation": {"type": "string"}}, "required": ["translation"], "additionalProperties": False})
SYSTEM = {
    "tr": ("You translate Ottoman Turkish court records (in Latin transcription) into present-day Turkish (günümüz Türkçesi) for "
           "readers who do not know Ottoman. Repeating the Ottoman wording is not a translation: rewrite every sentence in today's "
           "vocabulary and grammar. For example mezbûr, merkūm, mesfûr -> adı geçen; nâm kimesne -> adlı kişi; bundan akdem -> bundan "
           "önce; karye -> köy; sâkin -> oturan; ikrâr ve takrîr-i kelâm edip -> ikrarda bulunup şöyle dedi; meblağ-ı mezbûr -> söz "
           "konusu tutar; bey‘ -> satış; ahz u kabz -> teslim alma; vefât eden -> ölen; etmeğin -> ettiği için; Tahrîren fî -> "
           "yazıldığı tarih; Şuhûdü’l-hâl -> Duruşmada hazır bulunan şahitler. " + COMMON),
    "en": ("You translate Ottoman Turkish court records (in Latin transcription) into plain English for readers who know no Turkish. "
           "Leaving Ottoman phrases standing is not a translation: put every sentence into English. " + COMMON),
}
WHY = {"short": "the first one was missing or not complete",
       "copy": "the first one repeated the source", "header": "the first one carried over the header of the request",
       "English": "the first one had English words in it"}
NAME = {"tr": "Turkish", "en": "English"}


def years_read(x: dict, vol: dict) -> set:
    """Hijri years the date parser reads in the record's date expressions."""
    span = (vol["hijri_start"], vol["hijri_end"])
    return {y for d in x["dates"] if (y := parse_expression(d["expression"], span).year)}


def known_figures(x: dict, years: set) -> set:
    model = {d["hijri_year"] for d in x["dates"] if d["hijri_year"]}
    return {a["value"] for e in x["events"] for a in e["amounts"]} | years | (set() if years else model)


async def ask(client, rec, x, vol, lang, stats):
    src, years = rec["text"], years_read(x, vol)
    for attempt in (1, 2):
        async def part(ch):
            user = f"Record:\n{ch}" + ("\n\nWrite it in today's Turkish; do not repeat the text above." if lang == "tr" else "")
            r = await with_retries(lambda user=user, n=len(ch): client.complete(SYSTEM[lang], user, SCHEMA, max_tokens=800 + 2 * n))
            stats["cost"] += r.cost_usd
            stats["out"] += r.output_tokens
            return parse_json_text(r.text)["translation"].strip() if r.stop_reason in ("end_turn", "stop") else None

        parts = await asyncio.gather(*(part(ch) for ch in chunk_text(src, 7000)))
        if None in parts:
            why = "cut off"
            continue
        text = "\n".join(parts)
        odd = strange_figures(src, text, known_figures(x, years))
        # a misread year in a record with a single dated year; not after H. 1255, when a second, financial (Rumi) year stands beside it
        if len(odd) == 1 and 900 <= odd[0] < 1400 and len(years) == 1 and vol["hijri_end"] <= 1255:
            text = re.sub(rf"(?<![\d.,]){int(odd[0])}(?![\d]|[.,]\d)", str(next(iter(years))), text)
            odd = strange_figures(src, text, known_figures(x, years))
        ratio = len(text) / len(src)
        why = ("foreign letters" if FOREIGN.search(text) else "header" if HEADER.search(text) else
               "English" if lang == "tr" and ENGLISH.search(text) else
               f"copy {copied_share(src, text):.2f}" if copied_share(src, text) > .35 else
               f"length {ratio:.2f}" if not .6 <= ratio <= 2.6 else f"figures {odd}" if odd else None)
        if not why:
            return text, None
    return None, why


def apply(d: dict, new: dict, src: str) -> bool:
    x, done = d["extraction"], False
    for lang, v in new.items():
        if problems(src, x[f"translation_{lang}"], lang):
            x[f"translation_{lang}"] = v["text"]
            flag = f"curation: {NAME[lang]} translation made again by {MODEL} ({v['why']})"
            if flag not in x["record_ambiguity_flags"]:
                x["record_ambiguity_flags"].append(flag)
            done = True
    return done


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("volumes", nargs="+")
    ap.add_argument("--check", action="store_true", help="only count; no API calls")
    ap.add_argument("--budget", type=float, default=0.5)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--concurrency", type=int, default=48)
    a = ap.parse_args()
    cfg = load_config()
    vols_ = load_volumes(paths(cfg))
    vols = set(",".join(a.volumes).split(","))
    KEEP.mkdir(exist_ok=True)
    jobs, count, applied = [], Counter(), 0
    for rec in load_records(paths(cfg)):
        f = D / f"{rec['record_id']}.json"
        if rec["volume_id"] not in vols or not f.exists():
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if not d.get("extraction"):
            continue
        k = KEEP / f.name
        if k.exists() and not a.check and apply(d, json.loads(k.read_text(encoding="utf-8")), rec["text"]):
            f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            applied += 1
        for lang in ("tr", "en"):
            found = problems(rec["text"], d["extraction"][f"translation_{lang}"], lang)
            if found:
                count.update(f"{lang} {w}" for w in found)
                jobs.append((rec, f, lang, WHY[found[0]]))
    print(f"{applied} applied from work/retranslations; to do: {len(jobs)}, {sum(len(j[0]['text']) for j in jobs):,} characters, {dict(count)}", flush=True)
    if a.check or not jobs or a.budget <= 0:
        return
    jobs.sort(key=lambda j: len(j[0]["text"]))
    jobs = jobs[:: max(1, len(jobs) // a.limit)][: a.limit] if a.limit else jobs
    client, sem, stats, failed, lock = Client(model_spec(cfg, MODEL)), asyncio.Semaphore(a.concurrency), Counter(), [], asyncio.Lock()

    async def one(rec, f, lang, why):
        async with sem:
            if stats["cost"] >= a.budget:
                stats["skipped"] += 1
                return
            try:
                text, err = await asyncio.wait_for(ask(client, rec, json.loads(f.read_text(encoding="utf-8"))["extraction"], vols_[rec["volume_id"]], lang, stats), 600)
            except Exception as e:  # noqa: BLE001
                text, err = None, f"{type(e).__name__}: {str(e)[:80]}"
        if text is None:
            failed.append((rec["record_id"], lang, err))
            return
        async with lock:
            d, k = json.loads(f.read_text(encoding="utf-8")), KEEP / f.name
            new = json.loads(k.read_text(encoding="utf-8")) if k.exists() else {}
            new[lang] = {"text": text, "why": why}
            k.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
            apply(d, {lang: new[lang]}, rec["text"])
            f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            stats["done"] += 1
            if stats["done"] % 100 == 0:
                print(f"{stats['done']}/{len(jobs)} spent=${stats['cost']:.3f} failed={len(failed)}", flush=True)

    await asyncio.gather(*(one(*j) for j in jobs))
    print(f"done {stats['done']}, skipped for budget {stats['skipped']}, failed {len(failed)}, spent ${stats['cost']:.4f}, {stats['out']:,} output tokens")
    for x in sorted(failed):
        print("  FAILED", *x)


if __name__ == "__main__":
    asyncio.run(main())
