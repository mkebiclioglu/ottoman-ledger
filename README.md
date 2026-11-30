# OttomanLedger

A machine-readable dataset of the **İstanbul Kadı Sicilleri**: 100 published registers of
Istanbul's Islamic courts (16th to 19th century), about 54,600 court records. Each record is
translated into modern Turkish and English and broken down into atomic, source-supported events.
The output is one denormalized Parquet file in which every row is one event.

Status: **pilot**. The deterministic stage (PDF parsing, record segmentation, reconciliation,
dates) covers the whole corpus. LLM extraction has run on a 102-record pilot only; see
[reports/pilot_report.md](reports/pilot_report.md). The data has **not** been historically
verified. Human annotation of a 520-record gold set is the next step.

## What is in a row

One event: a sale, a debt acknowledgement, an allegation, a witness statement, a judicial finding,
a court order, an appointment, an inventory, a price list. Each row carries its record's
provenance (court, register, folio, printed page, editor heading), dates (verbatim expression,
Hijri components, Gregorian/Julian ranges, precision, uncertainty), places, participants (nested,
with explicit-only gender, religion and status, each with evidence), monetary amounts and assets
(nested, so no transaction is multiplied), the full transcription and its translations, and
data-quality fields. The [data dictionary](docs/data_dictionary.md) has all 94 columns.

Each event's `event_status` says what kind of claim it is. An allegation is never recorded as a
fact, and a court order is never taken as evidence that it was carried out.

## Pipeline

```
PDFs ──pdftext──► lines (roles: body/header/footnote/page no.)
     ──records──► records + subject index, reconciled          work/corpus/records.jsonl
     ──dates────► deterministic Hijri parsing and conversion
     ──extract──► LLM translation + structured extraction       work/extractions/<model>/
     ──validate─► source-support, numeric, currency, date, integrity checks
     ──build────► ottoman_ledger.parquet
```

| module | role |
|---|---|
| `pdftext.py` | glyph-level text rebuild, ligature/PUA fixes, rotated pages, line roles |
| `records.py` | heading detection, multi-page records, hyphenation, index parsing, reconciliation |
| `volumes.py` | volume metadata from title pages |
| `dates.py` | Hijri expression parser + tabular calendar conversion (tested against editor pairs) |
| `schema.py` | Pydantic schema of the extraction |
| `extract.py`, `batch.py`, `llm.py` | async / Batch API runners, caching, repair, cost accounting, providers |
| `validate.py` | deterministic checks of every extraction against its source |
| `dedupe.py` | corpus-wide near-duplicate records |
| `crossmodel.py`, `judge.py` | cross-model agreement; translation quality judge |
| `geocode.py` | conservative Wikidata geocoding, cached in `data/gazetteer.json` |
| `annotate.py`, `annotation/` | human gold-set workflow and scoring |
| `build.py` | typed Arrow schema and Parquet writer |
| `report.py` | pilot quality / cost report |

Methodology: [docs/methodology.md](docs/methodology.md). Terminology dictionary:
[data/terminology.yaml](data/terminology.yaml). Example queries:
[docs/example_queries.sql](docs/example_queries.sql).

## Reproducing

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
export OTTOMAN_LEDGER_SOURCES=/path/to/kadisicilleri   # the 100 PDFs (not distributed here)
export ANTHROPIC_API_KEY=...                            # only for LLM stages

ottoman-ledger corpus                        # deterministic stage, ~2 min, no API
ottoman-ledger dedupe
ottoman-ledger sample                        # pilot (102) and annotation (520) samples
ottoman-ledger batch-submit  --model opus-5.5-medium --sample pilot
ottoman-ledger batch-collect --model opus-5.5-medium --sample pilot
#   or synchronous: ottoman-ledger extract --model opus-5.5-medium --sample pilot
ottoman-ledger geocode --model opus-5.5-medium
ottoman-ledger build   --model opus-5.5-medium --sample pilot
ottoman-ledger compare --models opus-5.5-medium,sonnet-5.5-medium,haiku-5.5-medium
ottoman-ledger judge   --judge-model sonnet-5.5-medium --model opus-5.5-medium
ottoman-ledger report  --sample pilot
pytest
```

Models, prices and concurrency live in [config/pipeline.toml](config/pipeline.toml). Any
OpenAI-compatible endpoint can be configured as a provider. API keys are read from the
environment only.

The source PDFs are freely downloadable from kadisicilleri.org but are copyrighted
publications; they, and caches derived from them (`cache/`, `work/`), are excluded from the
repository.

## Licensing and attribution

Code: MIT. The transcriptions are © İSAM (2008-2012 series) and İstanbul Kültür ve Sanat Ürünleri
A.Ş. (2019 series); see [NOTICE.md](NOTICE.md). Redistribution terms for the transcription text and
derived translations must be settled with the rights holders before a public dataset release.

## Known limitations

- Sampling: the published registers are a selection (roughly one register per decade per court in
  the first series, weighted towards the intramural courts in the second). They are not a random
  sample of Ottoman Istanbul, still less of the empire.
- Transcription: the editors normalise spelling, unify variant spellings of non-Muslim names and
  mark doubtful readings; errors in the published transcription carry over.
- Translation and extraction are machine-generated. Cross-model agreement and automatic checks
  locate problems but do not measure accuracy.
- Coordinates are modern centroids from automatic, unreviewed Wikidata matches; historical
  neighbourhood extents differ.
- Dates convert by the tabular calendar; real month starts could differ by up to two days.
