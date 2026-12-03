# OttomanLedger

A machine-readable dataset of the **İstanbul Kadı Sicilleri**: 100 published registers of
Istanbul's Islamic courts (16th to 19th century), about 54,600 court records. Each record is
translated into modern Turkish and English and broken down into atomic, source-supported events.
The output is one denormalized Parquet file in which every row is one event.

**Current release: 36 of the 100 registers** (19,727 court records, 1513 to 1884). Each record comes with its
full transcription and modern Turkish and English translations.

| register | court | years | records |
|---|---|---|---|
| usk001 | Üsküdar | H. 919-927 / 1513-1521 | 826 |
| usk002 | Üsküdar | H. 924-927 / 1518-1521 | 902 |
| usk005 | Üsküdar | H. 930-936 / 1524-1530 | 688 |
| usk009 | Üsküdar | H. 940-942 / 1534-1536 | 1072 |
| usk014 | Üsküdar | H. 953-955 / 1546-1549 | 657 |
| usk017 | Üsküdar | H. 956-963 / 1549-1556 | 873 |
| blt001 | Balat | H. 964-965 / 1557-1558 | 572 |
| tph002 | Tophane | H. 966-967 / 1558-1559 | 893 |
| bsk002 | Beşiktaş | H. 966-968 / 1558-1561 | 644 |
| usk026 | Üsküdar | H. 970-971 / 1562-1563 | 1032 |
| glt005 | Galata | H. 983-984 / 1575-1576 | 238 |
| glt007 | Galata | H. 985-986 / 1577-1578 | 223 |
| usk051 | Üsküdar | H. 987-988 / 1579-1580 | 750 |
| usk056 | Üsküdar | H. 990-991 / 1582-1583 | 497 |
| eyp003 | Eyüp | H. 993-995 / 1585-1587 | 346 |
| usk084 | Üsküdar | H. 999-1000 / 1590-1591 | 1379 |
| has003 | Hasköy | H. 1023-1081 / 1615-1670 | 314 |
| evm001 | Evkâf Muhasebesi | H. 1042-1044 / 1632-1635 | 282 |
| rsm080 | Rumeli Sadâreti | H. 1057-1059 / 1647-1649 | 292 |
| bsk063 | Beşiktaş | H. 1061-1062 / 1651-1652 | 381 |
| ahi001 | Ahî Çelebi | H. 1063-1064 / 1652-1653 | 534 |
| eyp082 | Eyüp | H. 1081 / 1670-1671 | 233 |
| has010 | Hasköy | H. 1085-1090 / 1674-1679 | 262 |
| krt001 | Kartal | H. 1128-1133 / 1716-1721 | 491 |
| ksm059 | Kısmet-i Askeriyye | H. 1143 / 1730-1731 | 431 |
| bab151 | Bâb | H. 1143-1144 / 1731 | 461 |
| usk403 | Üsküdar | H. 1154-1155 / 1740-1742 | 422 |
| eyp182 | Eyüp | H. 1154-1161 / 1741-1748 | 1066 |
| ada001 | Adalar (Princes' Islands) | H. 1178-1184 / 1764-1771 | 182 |
| dpm001 | Davud Paşa | H. 1196-1197 / 1782-1783 | 788 |
| glt580 | Galata | H. 1221-1222 / 1806-1808 | 718 |
| mpm001 | Mahmud Paşa | H. 1240-1242 / 1825-1827 | 571 |
| ist147 | İstanbul | H. 1241-1242 / 1826 | 141 |
| ana001 | Anadolu Sadâreti | H. 1247-1250 / 1831-1834 | 185 |
| mah003 | Mahfel-i Şer‘iyyât | H. 1273-1274 / 1857 | 143 |
| evk673 | Evkâf-ı Hümâyûn | H. 1300-1301 / 1883-1884 | 238 |

The other registers will follow in later releases, each appended to the same Parquet file. The
deterministic stage (PDF parsing, record segmentation, reconciliation, dates) already covers all
100 registers (54,592 records).

Dataset: https://huggingface.co/datasets/mkebiclioglu/ottoman-ledger

Translations and extractions are machine-generated with **Tencent Hy4 Flash** (`tencent/hy4-flash`
via OpenRouter, reasoning off, JSON output validated against a Pydantic schema). They have **not**
been verified by historians; human annotation of a 520-record gold set is planned.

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
| `extract.py`, `batch.py`, `llm.py` | async and batch runners, caching, schema repair, usage logging, providers |
| `validate.py` | deterministic checks of every extraction against its source |
| `dedupe.py` | corpus-wide near-duplicate records |
| `crossmodel.py` | agreement between models on the same records |
| `geocode.py` | conservative Wikidata geocoding, cached in `data/gazetteer.json` |
| `annotate.py`, `annotation/` | human gold-set workflow and scoring |
| `build.py` | typed Arrow schema and Parquet writer |
| `report.py` | data-quality report |

Methodology: [docs/methodology.md](docs/methodology.md). Terminology dictionary:
[data/terminology.yaml](data/terminology.yaml). Example queries:
[docs/example_queries.sql](docs/example_queries.sql).

## Reproducing

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
export OTTOMAN_LEDGER_SOURCES=/path/to/kadisicilleri   # the 100 PDFs (not distributed here)
export OPENROUTER_API_KEY=...                           # only for LLM stages

ottoman-ledger corpus                        # deterministic stage, ~2 min, no API
python scripts/refresh_corpus_dates.py       # after changing dates.py: re-parse corpus dates only
ottoman-ledger dedupe
ottoman-ledger sample                        # pilot (102) and annotation (520) samples
ottoman-ledger extract --model hy4-flash --sample volume:ist147   # one register
#   other selections: --sample pilot | annotation | all | volume:usk001,ist003
python scripts/repair_schema.py ist147      # deterministic fixes, no API calls:
python scripts/curate_auto.py ist147        #   enum/schema repair, amounts as written,
python scripts/curate_generic.py ist147     #   dangling references; scripts/curate_<vol>.py = hand fixes
python scripts/curate_manual.py             # hand fixes across registers: stray non-Latin words, misreadings, Istanbul names
python scripts/retranslate.py <record_id>   # re-translate a record whose translation a hand check found incomplete (API)
ottoman-ledger geocode --model hy4-flash --sample volume:ist147
ottoman-ledger build   --model hy4-flash --sample volume:usk001,usk002,usk005,usk009,usk014,usk017,blt001,tph002,bsk002,usk026,glt005,glt007,usk051,usk056,eyp003,usk084,has003,evm001,rsm080,bsk063,ahi001,eyp082,has010,krt001,ksm059,bab151,usk403,eyp182,ada001,dpm001,glt580,mpm001,ist147,ana001,mah003,evk673 --out work/out/ottoman_ledger.parquet
pytest
```

Models and concurrency live in [config/pipeline.toml](config/pipeline.toml). Anthropic models
and any OpenAI-compatible endpoint can be configured as providers. API keys are read from the
environment only.

The source PDFs are freely downloadable from kadisicilleri.org but are copyrighted
publications; they, and caches derived from them (`cache/`, `work/`), are excluded from the
repository.

## Licensing and attribution

Code: MIT. The transcriptions are © İSAM (2008-2012 series) and İstanbul Kültür ve Sanat Ürünleri
A.Ş. (2019 series); see [NOTICE.md](NOTICE.md). They are included in the dataset with full
attribution for non-commercial research and teaching, and will be removed on request of the
rights holders.

## Known limitations

- Sampling: the published registers are a selection (roughly one register per decade per court in
  the first series, weighted towards the intramural courts in the second). They are not a random
  sample of Ottoman Istanbul, still less of the empire.
- Transcription: the editors normalise spelling, unify variant spellings of non-Muslim names and
  mark doubtful readings; errors in the published transcription carry over.
- Translation and extraction are machine-generated by a compact model (Hy4 Flash). Automatic
  checks locate problems but do not measure accuracy.
- Coordinates are modern centroids from automatic, unreviewed Wikidata matches; historical
  neighbourhood extents differ.
- Dates convert by the tabular calendar; real month starts could differ by up to two days.
