"""Render the Hugging Face dataset card from the Parquet file and the pilot metrics."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

CARD = """---
license: other
license_name: research-use-with-attribution
language:
- ota
- tr
- en
- ar
pretty_name: OttomanLedger - Istanbul Kadi Sicilleri
size_categories:
- {size_cat}
task_categories:
- translation
- token-classification
- table-question-answering
tags:
- history
- ottoman-empire
- legal-history
- economic-history
- istanbul
- court-records
- sharia-court
configs:
- config_name: default
  data_files: ottoman_ledger.parquet
---

# OttomanLedger: Istanbul Kadı Sicilleri as structured data

Event-level, machine-readable data from the published Latin-script transcriptions of Istanbul's
Islamic court registers (*İstanbul Kadı Sicilleri*, 100 volumes, 16th-19th c.). Each row is one
atomic, source-supported event; all rows of a court record share `source_record_id`. Every row
also carries the full transcription, machine translations into modern Turkish and English, and
data-quality fields.

> **Status: {status}.** Translations and extractions are machine-generated and have not been
> verified by historians. Use `validation_status`, `validation_issues` and the evaluation
> results below; do not treat `model_confidence` as accuracy.

## Release notes

{release}

## Coverage

{coverage}

## Quick start

```python
import duckdb
duckdb.sql("SELECT primary_category, event_status, count(*) FROM 'hf://datasets/{repo}/ottoman_ledger.parquet' GROUP BY ALL ORDER BY 3 DESC")

from datasets import load_dataset
ds = load_dataset("{repo}", split="train")

import polars as pl
df = pl.read_parquet("hf://datasets/{repo}/ottoman_ledger.parquet")
```

Count records with `count(distinct source_record_id)`. Monetary amounts are nested in the event
they belong to (`amounts`), so summing over `unnest(amounts)` never double counts; filter
`amount_kind` so that totals are not added to item values. More queries: `example_queries.sql`.

## Structure

See `data_dictionary.md` for all columns. Main groups: provenance (court, register, folio,
printed page, editor heading, manuscript reference), time (verbatim date expression, Hijri
components, Gregorian / Julian ranges, precision, uncertainty, registration vs event dates),
geography (historical names, administrative hierarchy as written, modern names and coordinates
when matched), event (category, type, epistemic status, evidence type, descriptions),
participants (nested; gender / religion / legal status only when explicit, with evidence),
amounts and assets (nested), text (transcription, translations), quality (model, prompt version,
validation status and issues, ambiguity flags, missing information).

### Epistemic status

`event_status` distinguishes completed transactions, acknowledgements (ikrâr), allegations,
denials, testimony, legal declarations, judicial findings, court orders, imperial / official
orders, petitions, inspections, settlements, appointments, registrations, subsequent notes and
narrated past events. An allegation is never a fact, and an order is not evidence of compliance.

### Dates

Hijri expressions are parsed deterministically and converted with the tabular Islamic calendar
(civil epoch; equivalent to the TTK / Unat tables). Precision is explicit (day, decade, month,
year); coarser dates are ranges; day-precise dates carry +/-2 days uncertainty for lunar sighting.
`western_civil_*` uses Julian dates before 1582-10-15 and Gregorian after, as the editors do.

## Evaluation

{evaluation}

## Known limitations and biases

- **Selection**: the edited registers are a selection (first series: about one register per
  decade per court; second series weighted towards the intramural courts and the Çarşamba/Cuma
  divans). Istanbul-centred, urban, and biased towards people who used the courts.
- **Transcription**: editorial normalisation of spelling and of non-Muslim names, doubtful readings
  (`?`), illegible passages (`(…)`); facsimiles are not included.
- **Translation**: machine translation of formulaic legal Ottoman Turkish; terms without a modern
  equivalent are kept with a gloss; Arabic records are known only through the editors' Turkish.
- **Extraction**: model omissions and misclassifications remain; see `validation_issues`. Some 330
  events quote a `supporting_passage` the checks cannot find verbatim in the source, and 12 records
  (unreadable pages, fragments, and a few deeds the model failed on repeatedly) have no events.
- **Geography**: coordinates are modern centroids from automatic, unreviewed Wikidata matches.
- **Allegations vs facts**: filter on `event_status` before treating events as having happened.

## Source and attribution

Transcriptions: *İstanbul Kadı Sicilleri*, İSAM (2008-2012) and Kültür AŞ / İstanbul Medipol
Üniversitesi (2019), project director M. Âkif Aydın, editor Coşkun Yılmaz; originals in the
İstanbul Müftülüğü Şer‘iyye Sicilleri Arşivi; online at kadisicilleri.org. Code:
https://github.com/mkebiclioglu/ottoman-ledger (MIT).

## License and rights

The `source_transcription` column reproduces the editors' Latin-script transcription, © İSAM
(2008-2012 series) and İstanbul Kültür ve Sanat Ürünleri A.Ş. (2019 series). It is included with
full attribution for non-commercial research and teaching. Rights holders who object can open a
discussion on this repository and the text will be removed. Translations, structured fields and
code are released by the dataset author; Wikidata-derived coordinates are CC0.
"""


def render(parquet: Path, metrics_file: Path | None, repo: str, status: str, release: str = "", evaluation: str | None = None) -> str:
    con = duckdb.connect()
    f = f"'{parquet}'"
    n_rows, n_rec = con.sql(f"select count(*), count(distinct source_record_id) from {f}").fetchall()[0]
    by_court = con.sql(f"select court_name, count(distinct source_record_id) n from {f} group by 1 order by 2 desc").fetchall()
    by_cent = con.sql(f"select (volume_gregorian_start // 100) + 1 c, count(distinct source_record_id) from {f} group by 1 order by 1").fetchall()
    by_vol = con.sql(f"""select volume_id, any_value(court_name), any_value(volume_number), min(volume_hijri_start), max(volume_hijri_end),
                             min(volume_gregorian_start), max(volume_gregorian_end), count(distinct source_record_id)
                         from {f} group by 1 order by 6""").fetchall()
    cov = [f"- {n_rec:,} court records, {n_rows:,} rows (events), from {len(by_vol)} of the 100 published registers:", ""]
    cov += ["| register | court | Hijri | CE | records |", "|---|---|---|---|---|"]
    cov += [f"| {v} | {c} {num} | {hs}{'' if hs == he else '-' + str(he)} | {gs}{'' if gs == ge else '-' + str(ge)} | {n:,} |"
            for v, c, num, hs, he, gs, ge, n in by_vol]
    cov += [""]
    cov += [
           "- By century: " + ", ".join(f"{c}th: {n:,}" for c, n in by_cent) + ".",
           "- By court: " + ", ".join(f"{c} {n:,}" for c, n in by_court) + "."]
    ev = evaluation or "Human gold-set evaluation has not been carried out yet."
    if evaluation is None and metrics_file and metrics_file.exists():
        m = json.loads(metrics_file.read_text())
        c = m["corpus"]
        ev += (f" Automatic results from the pilot: record segmentation reconciles with the editors' indexes in "
               f"{c['volumes_fully_reconciled']}/{c['volumes']} volumes exactly; see the repository's "
               f"`reports/pilot_report.md` for validation and cross-model agreement.")
    size_cat = "n<1K" if n_rows < 1000 else "1K<n<10K" if n_rows < 10000 else "10K<n<100K" if n_rows < 100000 else "100K<n<1M"
    return CARD.format(size_cat=size_cat, status=status, coverage="\n".join(cov), repo=repo, evaluation=ev, release=release)
