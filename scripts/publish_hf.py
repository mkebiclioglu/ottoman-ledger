"""Publish the dataset to the Hugging Face Hub (PRIVATE by default).

Do not run before (1) the full-corpus run is approved and (2) redistribution rights for the
transcription text are cleared. Usage:

    HF_TOKEN=... python scripts/publish_hf.py --parquet work/out/ottoman_ledger.parquet \
        --repo <owner>/ottoman-ledger --release-notes "..." --release-notes-tr "..." [--public] [--dry-run DIR]

The card is written in English (README.md) and Turkish (README.tr.md).
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger.hfcard import render, tr_number  # noqa: E402


CURATED = """select
            count(distinct source_record_id) filter (where len(list_filter(record_ambiguity_flags, lambda x: x like 'curation: %')) > 0),
            count(distinct source_record_id) filter (where len(list_filter(record_ambiguity_flags, lambda x: x like 'curation (automatic)%')) > 0),
            count(distinct source_record_id) filter (where len(list_filter(record_ambiguity_flags, lambda x: x like 'curation (structural)%' or x like 'curation (schema repair)%')) > 0)
        from {f}"""


def quality_summary(parquet: Path) -> tuple[str, str]:
    """The evaluation section in English and in Turkish."""
    import duckdb

    f = f"'{parquet}'"
    con = duckdb.connect()
    st = con.sql(f"""select s, count(*) from (select source_record_id,
                         case when bool_or(validation_status = 'auto_checks_failed') then 'auto_checks_failed'
                              when bool_or(validation_status = 'auto_checks_passed_with_warnings') then 'auto_checks_passed_with_warnings'
                              else any_value(validation_status) end s
                       from {f} group by 1) group by 1 order by 2 desc""").fetchall()
    top = con.sql(f"""select i.code, count(distinct source_record_id) from (select source_record_id, unnest(validation_issues) i from {f})
                      where i.level='error' group by 1 order by 2 desc limit 6""").fetchall()
    n = con.sql(f"select count(distinct source_record_id) from {f}").fetchall()[0][0]
    warn = con.sql(f"""select i.code, count(distinct source_record_id) from (select source_record_id, unnest(validation_issues) i from {f})
                       where i.level='warning' group by 1 order by 2 desc limit 5""").fetchall()
    cur = con.sql(CURATED.format(f=f)).fetchall()[0]
    return summary_en(n, st, top, warn, cur), summary_tr(n, st, top, warn, cur)


def summary_en(n, st, top, warn, cur) -> str:
    lines = ["Human gold-set evaluation has not been carried out yet. Every record went through deterministic checks "
             "against its own transcription (quotes, names, places, dates, amounts and currencies must occur in the source; "
             "gender, religion and status claims need explicit evidence; dates are re-parsed and converted independently of the model; "
             "inventory totals are reconciled). Results for this release:", ""]
    lines += [f"- `{k}`: {v} of {n} records" for k, v in st]
    if top:
        lines += ["", "Most frequent error-level checks (records affected): " + ", ".join(f"`{k}` {v}" for k, v in top) + ".",
                  "Filter with `validation_status` or inspect `validation_issues` per row."]
    if warn:
        lines += ["", "Most frequent warnings (records affected): " + ", ".join(f"`{k}` {v}" for k, v in warn) + ". "
                  "Warnings flag items for review: e.g. a modern place name suggested by the model, a translation that writes a "
                  "number in words, or Hijri date components where the model's reading differs from the deterministic parser "
                  "(the published date columns always use the parser)."]
    lines += ["", f"Post-processing without further model calls, logged per record in `record_ambiguity_flags`: "
              f"hand corrections checked against the transcription ({cur[0]} records, `curation: ...`); amounts reset to "
              f"the number written in words when the model's figure disagreed and the wording is unambiguous "
              f"({cur[1]} records, `curation (automatic): ...`); removal of dangling references, of the court listed "
              f"as a place, and enum/schema fixes ({cur[2]} records, `curation (structural)` / `curation (schema repair)`)."]
    lines += ["", "On 79 records of a pilot sample drawn from all 100 registers, Hy4 Flash agreed with Claude Opus 5.5 on document "
              "type for 87% of records and on persons, amount values and registration dates for 81-84% (agreement F1). "
              "Agreement is not accuracy. Register glt090 was extracted with a different model, Gemma 4 26B-A4B (three of its records by Claude Opus 5.6), "
              "and the registers added since 27 December 2026 by Claude Opus 5.6 and Claude Sonnet 5.6 with names, sums, dates and witnesses read by rule. That comparison covers neither; see `extraction_model`."]
    return "\n".join(lines)


def summary_tr(n, st, top, warn, cur) -> str:
    num = tr_number

    def codes(rows):
        return ", ".join(f"`{k}` {num(v)}" for k, v in rows)

    lines = ["İnsan eliyle hazırlanmış bir referans kümesiyle değerlendirme henüz yapılmamıştır. Her kayıt kendi transkripsiyonuyla kurala dayalı "
             "denetimlerden geçirilmiştir (alıntılar, adlar, yerler, tarihler, tutarlar ve para birimleri kaynakta geçmelidir; cinsiyet, din ve "
             "statü bilgisi açık bir dayanak ister; tarihler modelden bağımsız olarak yeniden çözümlenip çevrilir; tereke toplamları "
             "kalemleriyle karşılaştırılır). Bu sürümün sonuçları:", ""]
    label = {"auto_checks_passed": "sorun bulunmadı", "auto_checks_passed_with_warnings": "uyarı var, hata yok", "auto_checks_failed": "en az bir hata var"}
    lines += [f"- `{k}` ({label[k]}): {num(n)} kaydın {num(v)} tanesi" for k, v in st]
    if top:
        lines += ["", f"En sık görülen hata düzeyindeki bulgular (etkilenen kayıt sayısı): {codes(top)}.",
                  "`validation_status` alanına göre süzebilir veya her satırın `validation_issues` alanına bakabilirsiniz."]
    if warn:
        lines += ["", f"En sık görülen uyarılar (etkilenen kayıt sayısı): {codes(warn)}. Uyarılar, gözden geçirilmesi gereken yerleri işaretler: örneğin "
                  "modelin önerdiği bugünkü yer adı, bir sayıyı yazıyla veren çeviri ya da modelin okuduğu hicrî tarih bileşenlerinin kurala dayalı "
                  "çözümleyiciden farklı olması (yayımlanan tarih sütunları her zaman çözümleyicinin sonucunu kullanır)."]
    lines += ["", f"Modele yeniden başvurmadan yapılan ve her kaydın `record_ambiguity_flags` alanına yazılan işlemler: transkripsiyonla "
              f"karşılaştırılarak elle yapılan düzeltmeler ({num(cur[0])} kayıt, `curation: ...`); modelin verdiği rakam metinle uyuşmadığında ve ifade "
              f"açık olduğunda tutarın yazıyla belirtilen sayıya çevrilmesi ({num(cur[1])} kayıt, `curation (automatic): ...`); karşılığı olmayan "
              f"referansların ve yer olarak listelenmiş mahkemenin çıkarılması, kategori değeri ve şema düzeltmeleri ({num(cur[2])} kayıt, "
              f"`curation (structural)` / `curation (schema repair)`)."]
    lines += ["", "100 sicilin tamamından seçilen pilot örneklemin 79 kaydında Hy4 Flash ile Claude Opus 5.5, belge türünde kayıtların %87’sinde; kişilerde, "
              "tutarlarda ve tescil tarihlerinde ise %81-84 oranında uyuşmuştur (uyum F1). Uyum, doğruluk demek değildir. glt090 sicili farklı bir "
              "modelle, Gemma 4 26B-A4B ile işlenmiştir (üç kaydı Claude Opus 5.6 ile). 27 Aralık 2026’dan beri eklenen sicilleri Claude Opus 5.6 ve Claude Sonnet 5.6 işlemiştir; adları, tutarları, tarihleri ve "
              "şahitleri kurallar okur. Bu karşılaştırma bunların hiçbirini kapsamaz, bkz. `extraction_model`."]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parquet", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--public", action="store_true")
    ap.add_argument("--release-notes", required=True)
    ap.add_argument("--release-notes-tr", required=True)
    ap.add_argument("--dry-run", metavar="DIR", help="write both cards to DIR and upload nothing")
    a = ap.parse_args()
    parquet = Path(a.parquet)
    en, tr = quality_summary(parquet)
    cards = {"README.md": render(parquet, a.repo, a.release_notes, en), "README.tr.md": render(parquet, a.repo, a.release_notes_tr, tr, "tr")}
    if a.dry_run:
        for name, text in cards.items():
            (Path(a.dry_run) / name).write_text(text, encoding="utf-8", newline="\n")
        return
    from huggingface_hub import HfApi

    api = HfApi()
    api.create_repo(a.repo, repo_type="dataset", private=not a.public, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        shutil.copy(a.parquet, d / "ottoman_ledger.parquet")
        for name, text in cards.items():
            (d / name).write_text(text, encoding="utf-8", newline="\n")
        for f in ("docs/data_dictionary.md", "docs/example_queries.sql", "docs/methodology.md", "NOTICE.md"):
            if (ROOT / f).exists():
                shutil.copy(ROOT / f, d / Path(f).name)
        api.upload_folder(folder_path=str(d), repo_id=a.repo, repo_type="dataset", commit_message="Upload OttomanLedger")
    print(f"https://huggingface.co/datasets/{a.repo} ({'public' if a.public else 'private'})")


if __name__ == "__main__":
    main()
