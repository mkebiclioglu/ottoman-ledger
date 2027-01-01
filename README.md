# OttomanLedger

English · [Türkçe](README.tr.md)

[Download the Parquet dataset](https://huggingface.co/datasets/mkebiclioglu/ottoman-ledger) · [Data dictionary](docs/data_dictionary.md) · [DuckDB examples](docs/example_queries.sql) · [Methodology](docs/methodology.md)

OttomanLedger turns published transcriptions of Istanbul’s Ottoman court registers (*İstanbul Kadı Sicilleri*) into a searchable dataset. Follow a sale, debt, testimony or court order back to the register, printed page and passage it came from. Each record includes a transcription and machine translations in modern Turkish and English.

**The current release covers 50,986 records from 97 registers, spanning 1513–1911.** The initial PDF parsing stage covers all 100 published registers and 54,592 records. The remaining registers are outside this release.

> The translations and event classifications have not been verified by historians. Check the source passage and published edition before citing a record. See [known limitations](#known-limitations) and [source rights](NOTICE.md).

## Count records and events separately

One record can contain several events. For example, the same dispute might include an allegation, testimony and a court order. Use `source_record_id` to count records, `event_index > 0` to count extracted events and `event_status` to distinguish claims from findings. A row with `event_index = 0` preserves a record for which no event was extracted.

Download `ottoman_ledger.parquet` from the dataset link above. Run this query in DuckDB from the directory containing the file. You don’t need the PDFs or an API key.

```sql
SELECT
    volume_id,
    count(DISTINCT source_record_id) AS records,
    count(*) FILTER (WHERE event_index > 0) AS events
FROM read_parquet('ottoman_ledger.parquet')
GROUP BY volume_id
ORDER BY records DESC;
```

In this release, `usk084` should have **1,379 records**. Summing the records column across the 97 registers should give 50,986. A plain row count can overstate the number of records.

For money, inspect the nested `amounts` field and filter by `amount_kind` before summing. A total and its individual items can appear together. The [example queries](docs/example_queries.sql) show how to work with nested data.

<details>
<summary>All 97 registers, courts, dates and record counts</summary>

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
| blt002 | Balat | H. 970-971 / 1563 | 543 |
| glt015 | Galata | H. 981-1000 / 1573-1591 | 507 |
| glt005 | Galata | H. 983-984 / 1575-1576 | 238 |
| glt007 | Galata | H. 985-986 / 1577-1578 | 223 |
| usk051 | Üsküdar | H. 987-988 / 1579-1580 | 750 |
| usk056 | Üsküdar | H. 990-991 / 1582-1583 | 497 |
| eyp003 | Eyüp | H. 993-995 / 1585-1587 | 346 |
| usk084 | Üsküdar | H. 999-1000 / 1590-1591 | 1379 |
| ist191 | İstanbul | H. 1000-1027 / 1591-1617 | 536 |
| rsm021 | Rumeli Sadâreti | H. 1002-1003 / 1594-1595 | 339 |
| glt020 | Galata | H. 1005-1007 / 1596-1599 | 577 |
| glt032 | Galata | H. 1015-1016 / 1606-1607 | 276 |
| evk001 | Evkâf-ı Hümâyûn | H. 1016-1035 / 1608-1626 | 586 |
| has005 | Hasköy | H. 1020-1053 / 1612-1643 | 613 |
| glt037 | Galata | H. 1022-1024 / 1613-1615 | 207 |
| has003 | Hasköy | H. 1023-1081 / 1615-1670 | 314 |
| glt046 | Galata | H. 1024-1029 / 1615-1620 | 154 |
| ist003 | İstanbul | H. 1027 / 1618 | 781 |
| eyp019 | Eyüp | H. 1028-1030 / 1619-1620 | 629 |
| rsm040 | Rumeli Sadâreti | H. 1033-1034 / 1623-1624 | 372 |
| evm001 | Evkâf Muhasebesi | H. 1042-1044 / 1632-1635 | 282 |
| rsm056 | Rumeli Sadâreti | H. 1042-1043 / 1633 | 318 |
| eyp037 | Eyüp | H. 1047 / 1637-1638 | 604 |
| glt065 | Galata | H. 1051-1053 / 1641-1644 | 312 |
| eyp049 | Eyüp | H. 1054 / 1644 | 319 |
| rsm080 | Rumeli Sadâreti | H. 1057-1059 / 1647-1649 | 292 |
| bsk063 | Beşiktaş | H. 1061-1062 / 1651-1652 | 381 |
| ahi001 | Ahî Çelebi | H. 1063-1064 / 1652-1653 | 534 |
| eyp061 | Eyüp | H. 1065-1066 / 1655 | 353 |
| rsm106 | Rumeli Sadâreti | H. 1067-1069 / 1656-1658 | 870 |
| eyp074 | Eyüp | H. 1072-1073 / 1661-1662 | 451 |
| glt090 | Galata | H. 1073-1074 / 1663 | 546 |
| eyp082 | Eyüp | H. 1081 / 1670-1671 | 233 |
| bab011 | Bâb | H. 1081 / 1670-1671 | 625 |
| glt114 | Galata | H. 1083-1085 / 1672-1674 | 673 |
| has010 | Hasköy | H. 1085-1090 / 1674-1679 | 262 |
| ist018 | İstanbul | H. 1086-1087 / 1675-1676 | 689 |
| rsm127 | Rumeli Sadâreti | H. 1090-1091 / 1679-1680 | 381 |
| eyp090 | Eyüp | H. 1090-1091 / 1679-1680 | 775 |
| bab046 | Bâb | H. 1096-1097 / 1685-1686 | 796 |
| ist020 | İstanbul | H. 1099-1100 / 1688-1689 | 390 |
| bab054 | Bâb | H. 1102 / 1691 | 537 |
| ist022 | İstanbul | H. 1107-1108 / 1695-1697 | 561 |
| ksm019 | Kısmet-i Askeriyye | H. 1109-1110 / 1698-1699 | 860 |
| rsm161 | Rumeli Sadâreti | H. 1115-1116 / 1704 | 575 |
| bab092 | Bâb | H. 1120-1121 / 1709 | 644 |
| krt001 | Kartal | H. 1128-1133 / 1716-1721 | 491 |
| eyp138 | Eyüp | H. 1129-1131 / 1717-1718 | 212 |
| glt259 | Galata | H. 1137-1138 / 1724-1725 | 456 |
| ist024 | İstanbul | H. 1138-1151 / 1726-1738 | 307 |
| ksm059 | Kısmet-i Askeriyye | H. 1143 / 1730-1731 | 431 |
| bab151 | Bâb | H. 1143-1144 / 1731 | 461 |
| bab150 | Bâb | H. 1143-1144 / 1730-1732 | 829 |
| eyp163 | Eyüp | H. 1147-1149 / 1734-1736 | 242 |
| usk396 | Üsküdar | H. 1150-1151 / 1737-1738 | 291 |
| bab172 | Bâb | H. 1152-1153 / 1740 | 823 |
| usk403 | Üsküdar | H. 1154-1155 / 1740-1742 | 422 |
| eyp182 | Eyüp | H. 1154-1161 / 1741-1748 | 1066 |
| eyp175 | Eyüp | H. 1157-1159 / 1745-1746 | 338 |
| bab197 | Bâb | H. 1162-1163 / 1749-1750 | 770 |
| rsm272 | Rumeli Sadâreti | H. 1171-1172 / 1758 | 632 |
| ada001 | Adalar (Princes' Islands) | H. 1178-1184 / 1764-1771 | 182 |
| ist025 | İstanbul | H. 1179-1180 / 1765-1767 | 643 |
| ist033 | İstanbul | H. 1183-1185 / 1769-1770 | 266 |
| ist044 | İstanbul | H. 1193-1194 / 1779-1780 | 257 |
| dpm001 | Davud Paşa | H. 1196-1197 / 1782-1783 | 788 |
| ist056 | İstanbul | H. 1201-1203 / 1786-1787 | 295 |
| usk531 | Üsküdar | H. 1204-1207 / 1790-1793 | 1645 |
| ist078 | İstanbul | H. 1216-1217 / 1801-1803 | 653 |
| ist097 | İstanbul | H. 1217-1225 / 1802-1810 | 429 |
| glt580 | Galata | H. 1221-1222 / 1806-1808 | 718 |
| ist094 | İstanbul | H. 1222-1223 / 1807-1809 | 588 |
| ist137 | İstanbul | H. 1236-1238 / 1821-1822 | 471 |
| ist138 | İstanbul | H. 1237-1238 / 1821-1822 | 385 |
| ist154 | İstanbul | H. 1237-1246 / 1822-1831 | 270 |
| mpm001 | Mahmud Paşa | H. 1240-1242 / 1825-1827 | 571 |
| ist147 | İstanbul | H. 1241-1242 / 1826 | 141 |
| ist148 | İstanbul | H. 1241-1242 / 1826-1827 | 479 |
| ist156 | İstanbul | H. 1246-1247 / 1831-1832 | 474 |
| ana001 | Anadolu Sadâreti | H. 1247-1250 / 1831-1834 | 185 |
| ana002 | Anadolu Sadâreti | H. 1251-1257 / 1835-1841 | 253 |
| bab397 | Bâb | H. 1255-1256 / 1839-1840 | 590 |
| ist172 | İstanbul | H. 1257-1258 / 1841-1842 | 485 |
| mah003 | Mahfel-i Şer‘iyyât | H. 1273-1274 / 1857 | 143 |
| ist211 | İstanbul | H. 1278-1279 / 1862-1863 | 250 |
| ist334 | İstanbul | H. 1280-1329 / 1863-1911 | 527 |
| evk673 | Evkâf-ı Hümâyûn | H. 1300-1301 / 1883-1884 | 238 |

</details>

## Reading a row

| Question | What to check |
| --- | --- |
| Where did the text come from? | Register, court, folio, printed page, editor’s heading, full transcription and `supporting_passage`. |
| What happened? | Read `event_type` with `event_status`. A court order alone cannot establish that anyone carried it out. |
| When and where? | Compare the original date expression with the converted range and precision. The court’s location can differ from the event location. |
| Who took part? | Participant entries include roles and evidence for attributes such as religion or status when stated in the source. |

## How the dataset is built

The pipeline reconstructs text from PDFs, checks record boundaries against the subject index and parses Hijri dates. Tencent Hy4 Flash generates translations and structured events for 74 registers; Google Gemma 4 26B-A4B, run on a rented GPU, does so for `glt090`; Claude Opus 5.6 does so for `ist025`, `bab197`, `ist156`, `ist137`, `bab011`, `ist078`, `ist097`, `eyp090`, `ist018`, `bab046`, `evk001`, `ist022` and `rsm106` and Claude Sonnet 5.6 for `ist148`, `bab092`, `bab172`, `glt114`, `ist094`, `rsm161`, `ist172`, `bab150` and `usk531`, with names, sums, dates and witnesses read by rule. The `extraction_model` column names the model behind each record. Pydantic and source checks flag schema, numeric and citation problems before export.

The first 36 registers used Tencent’s endpoint. The 30 registers added in early December 2026 used Pearl Research with DeepInfra as fallback through OpenRouter. The eight registers added on 26 December 2026 used Fireworks through OpenRouter, with decoding constrained to the JSON schema and Latin script. The registers added since 27 December 2026 were labelled in batches by Claude, in Claude Code or through the Message Batches API. The pipeline logs the serving provider. A planned 520-record human review will help measure accuracy.

<details>
<summary>Pipeline modules and responsibilities</summary>

| module | role |
|---|---|
| `pdftext.py` | glyph-level text rebuild, ligature/PUA fixes, rotated pages, line roles |
| `records.py` | heading detection, multi-page records, hyphenation, index parsing, reconciliation |
| `volumes.py` | volume metadata from title pages |
| `dates.py` | Hijri expression parser + tabular calendar conversion (tested against editor pairs) |
| `schema.py` | Pydantic schema of the extraction |
| `extract.py`, `batch.py`, `llm.py` | async and batch runners, caching, schema repair, usage logging, providers |
| `local.py`, `rules.py` | facts read by rule, checks and assembly; used for batch labelling (`scripts/label.py`) and for extraction with a small local model (Ollama) |
| `repair.py` | corrects single faulty fields without repeating the whole extraction |
| `validate.py` | deterministic checks of every extraction against its source |
| `dedupe.py` | corpus-wide near-duplicate records |
| `crossmodel.py` | agreement between models on the same records |
| `geocode.py` | conservative Wikidata geocoding, cached in `data/gazetteer.json` |
| `annotate.py`, `annotation/` | human gold-set workflow and scoring |
| `build.py` | typed Arrow schema and Parquet writer |
| `report.py` | data-quality report |

</details>

## Rebuild one register

Use Python 3.11+ from the repository root. Download the source PDFs from [İstanbul Kadı Sicilleri](https://www.kadisicilleri.org/) and set `OTTOMAN_LEDGER_SOURCES` to their directory. The PDFs and local caches are excluded from Git.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,openai]"
export OTTOMAN_LEDGER_SOURCES=/path/to/kadisicilleri
ottoman-ledger corpus
ottoman-ledger dedupe
ottoman-ledger sample
pytest
```

The next stage sends text to a model provider and can incur charges. Configure `OPENROUTER_API_KEY` in your environment and review [pipeline.toml](config/pipeline.toml) first. This example processes the 141 records in `ist147`.

```bash
ottoman-ledger extract --model hy4-flash --sample volume:ist147
python scripts/repair_schema.py ist147
python scripts/curate_auto.py ist147
python scripts/curate_generic.py ist147
python scripts/curate_persons.py ist147
python scripts/curate_quotes.py ist147
python scripts/curate_years.py ist147
python scripts/curate_glosses.py ist147
python scripts/curate_formulas.py ist147
python scripts/redo_translations.py ist147
ottoman-ledger geocode --model hy4-flash --sample volume:ist147
ottoman-ledger build --model hy4-flash --sample volume:ist147 --out work/out/ist147.parquet
```

Run the query above with `work/out/ist147.parquet` to check the output. For multiple registers, pass the same comma-separated selection to each stage, such as `--sample volume:usk001,usk002`. The published release also includes manual corrections and targeted retranslations, so fresh model output may differ. See the [terminology dictionary](data/terminology.yaml) and [methodology](docs/methodology.md).

### Without an API key: a small model on your own computer

A register can also be extracted with [Ollama](https://ollama.com/) on a laptop without a GPU. Rules read the dates, witnesses, sums and most names; the model translates and orders the acts, with a similar released record as an example. Checks send faulty translations back once. Expect about five minutes a record on a 2018 laptop with 16 GB of memory. You can stop the run and start it again. `--append-to` adds the register to the released file, so the other extractions are not needed. In our trial the checks missed serious errors in long deeds, so read the output against the source; no released register was made this way. On Windows, set `PYTHONUTF8=1` first. See the [methodology](docs/methodology.md).

```bash
ollama pull gemma4:e4b
ottoman-ledger extract-local --sample volume:ist012 --released ottoman_ledger.parquet
ottoman-ledger geocode --model gemma4-e4b-local --sample volume:ist012
ottoman-ledger build --model gemma4-e4b-local --sample volume:ist012 --append-to ottoman_ledger.parquet --out work/out/ottoman_ledger.parquet
```

## Licensing and attribution

The code uses the MIT license. The transcriptions are © İSAM (2008-2012 series) and İstanbul Kültür ve Sanat Ürünleri
A.Ş. (2019 series). See [NOTICE.md](NOTICE.md). They are included in the dataset with full
attribution for non-commercial research and teaching, and will be removed on request of the
rights holders.

## Known limitations

- Sampling: the published registers are a selection (roughly one register per decade per court in
  the first series, weighted towards the intramural courts in the second). They are not a random
  sample of Ottoman Istanbul, still less of the empire.
- Transcription: the editors normalise spelling, unify variant spellings of non-Muslim names and
  mark doubtful readings; errors in the published transcription carry over.
- Translation and extraction are machine-generated (Hy4 Flash; Gemma 4 26B-A4B for `glt090`; Claude Opus 5.6 for `ist025`, `bab197`, `ist156`, `ist137`, `bab011`, `ist078`, `ist097`, `eyp090`, `ist018`, `bab046`, `evk001`, `ist022` and `rsm106`; Claude Sonnet 5.6 for `ist148`, `bab092`, `bab172`, `glt114`, `ist094`, `rsm161`, `ist172`, `bab150` and `usk531`). Automatic
  checks locate problems but do not measure accuracy. Some 370 events quote a `supporting_passage`
  the checks cannot find verbatim in the source, and 14 records (headings without a text, unreadable pages, fragments, a few
  deeds the model failed on repeatedly) have no events.
- The registers labelled by Claude Opus 5.6 and Claude Sonnet 5.6 (see `extraction_model`) have less detail than the others: no `assets`, family relations, payer or payee.
  Persons the rules did not recognise can be missing from `participants`; look for them in the translations.
- Coordinates are modern centroids from automatic, unreviewed Wikidata matches; historical
  neighbourhood extents differ. A quarter of another town can still sit at its namesake in Istanbul: check it against the record's text.
- Dates convert by the tabular calendar; real month starts could differ by up to two days.
