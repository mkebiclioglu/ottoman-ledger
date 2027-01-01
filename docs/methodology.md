# Methodology

## 1. Source

The İstanbul Kadı Sicilleri series publishes Latin-script transcriptions of 100 registers of
Istanbul's Islamic courts (16th-19th c.) in two series: 40 volumes by İSAM (2008-2012) and 60 by
Kültür AŞ / İstanbul Medipol Üniversitesi (2019). The originals are in the İstanbul Müftülüğü
Şer‘iyye Sicilleri Arşivi. Every volume has the same structure: front matter (Takdim,
introduction on the court and register, İmla Esasları), a subject index (KONU BAŞLIKLARI:
`N [folio-ref] heading / page`) and the text (METİN) where each record is preceded by a bold
heading `N [folio-ref] heading`. Folio refs are `<folio><a|b>-<n>` (recto/verso, record on the
page); `, Arapça` marks records written in Arabic, given in the editors' Turkish rendering.
Editorial marks: `(…)` torn/illegible, `?` doubtful reading, `…?` unreadable, `( )` left blank by
the scribe, `<< >>` crossed out. The first-series volumes also contain facsimiles that are not in
the PDFs.

The PDFs carry text layers; no OCR is used.

## 2. Deterministic text extraction (`pdftext.py`)

* Glyph-level rebuild of each line (PyMuPDF rawdict). A space glyph whose neighbours touch
  (gap < 0.6 pt) is a ligature artefact ("deft er" -> "defter") and is dropped.
* Old-style figures in the Private Use Area (U+F730-F739) and Symbol-font ASCII (U+F020-F07E)
  are mapped back to ASCII; Unicode NFC throughout; all transcription diacritics (â î û ā ū ‘ ’)
  are preserved.
* Rotated pages (two Ghostscript-produced volumes) are normalised before extraction.
* Line roles: page numbers (digit-only lines at the volume's modal folio positions), running
  headers (top band, repeated across pages, or letter-spaced / broken-font headers), InDesign
  slugs, editorial footnotes (small-font cluster below the last body line starting with `*` or a
  footnote number), body. Small-font inventory and price tables stay in the body.

## 3. Record segmentation and reconciliation (`records.py`)

Headings are bold lines matching `N [ref] title` with tolerance for `322- [..]`, `<<67 [..]`
(crossed out) and a missing closing bracket. The subject index is parsed from the KONU
BAŞLIKLARI title page up to the first text heading; entries are aligned to text records by
number and folio ref. Every disagreement is reported in `work/corpus/reconciliation.json`:
index entries without text, text records without index entry, duplicate numbers, gaps.
Hyphenation: soft hyphens are joined; a line-final hyphen is kept when it belongs to the
transcription (izafet `meclis-|i`, Arabic article `el-|Hâc`) and removed otherwise.
Text before the first record (cover notes) is kept as a volume preamble.

## 4. Dates (`dates.py`)

Parsing recognises Arabic number words (units, teens, tens, hundreds additive or
multiplicative, `elf`), Turkish number words, Arabic ordinal days ("el-yevmü's-sâmin ve'l-ışrîn"),
Turkish ordinals ("yirmi beşinci günü"), month names in Ottoman/Arabic forms and the
abbreviations M S Ra R Ca C B Ş N L Za Z, `gurre` (1st), `selh` (last day), `evâil` (1-10),
`evâsıt` (11-20), `evâhir` (21-end) and editor brackets (`sene [1]178`).

Conversion uses the tabular Islamic calendar (civil epoch, 30-year cycle with leap years 2, 5, 7,
10, 13, 16, 18, 21, 24, 26, 29), the scheme behind F. R. Unat's conversion tables used by the
editors. Tests confirm agreement with the `convertdate` library and with 150 Hijri/Western pairs
the editors themselves give in the volume introductions: 138 of 150 agree to the day (Julian before
1582, Gregorian after); the other 12 are off by a year, a month or more and are slips in the books. Each date carries:

* precision: day / decade / month / year / unresolved; ranges for anything coarser than a day;
* `uncertainty_days` = 2 for day precision (month starts depended on moon sighting);
* proleptic Gregorian, Julian and "western civil" (Julian < 1582-10-15 <= Gregorian) ranges.

The registration date (the "Tahrîren fî ... / Fî ... sene ..." formula) is separated from dates of
narrated events. The model quotes each date expression verbatim and classifies its type; the
components are recomputed by the parser and any disagreement is flagged. A year is never taken
from the volume range, except that an abbreviated year ("sene 78") is completed with the century
inside the volume range and flagged `year_inferred_from_volume`; likewise "sene 302" in a register of the late 13th or 14th
century H. is read as 1302. It is looked for in the second half of a record; in an estate inventory, where the date stands before
the table of goods, it is taken from there, but not the months an account covers ("gurre-i Muharrem ... ilâ-gāyeti Zilhicce") or the day of a death. A year the editors correct in brackets after the date ('sene 1162 [1163]') is read as corrected. The registration date is part of the corpus file: after a change in `dates.py`, run
`scripts/refresh_corpus_dates.py` before building; `scripts/refresh_released_dates.py` does the same for a released Parquet file.

## 5. LLM translation and extraction (`extract.py`, `prompts/extract_v1.md`, `schema.py`)

One request per record; the system prompt (instructions, the terminology dictionary and the JSON
schema) is cached. The model returns a JSON object validated by Pydantic: complete modern
Turkish and English translations, persons, places, dates, events with participants, amounts,
assets and attributes. Records longer than 8,000 characters get the extraction in one call and
the translations in sentence-aligned chunks. Invalid JSON gets one deterministic clean-up (unknown
keys dropped and logged) and, if still invalid, one LLM repair round. For registers extracted from
2026-12-26 on, decoding is constrained to the JSON schema and to Latin script; a faulty field is asked for on its own and then
settled by fixed rules (`repair.py`), and only a cut-off answer is requested again in full. All results and every API
attempt (tokens, time, request id) are cached on disk: reruns skip completed records.

A translation that repeats the Ottoman wording instead of translating it, carries over the header of the request, has English
words in the Turkish text or is not complete is found by `translations.py` and asked for again on its own
(`scripts/redo_translations.py`). The new text is accepted only if it passes the same checks and names no figure that is not in the
record. On 2026-12-26 this replaced about one Turkish translation in ten in the registers released before that date; the
records concerned say so in `record_ambiguity_flags`. Item lists, which are alike in both languages, are not counted as copies.

Gender and status claims, quotes and years that the checks cannot find in the source are settled by fixed rules
(`curate_persons.py`, `curate_quotes.py`, `curate_years.py`): the wording of the source is put in, or the claim is removed.
What the rules cannot settle is decided by hand against the source (`curate_manual.py`).

Model: the released data uses Tencent Hy4 Flash (`tencent/hy4-flash` through OpenRouter, pinned to
Tencent's endpoint, reasoning off, JSON mode; later registers through other hosts of the same model, those of 2026-12-26 through
Fireworks with constrained decoding). Before choosing it, the same 102-record pilot was run
with Claude Opus 5.5, Sonnet 5.5 and Haiku 5.5; on those records Hy4 Flash agreed with Opus 5.5 on
document type for 87% of records and on persons, amount values and registration dates for 81-84%
(agreement F1). Agreement is not accuracy.

Register `glt090` was extracted with Google Gemma 4 26B-A4B (`google/gemma-4-26B-A4B-it`, full precision, vLLM on a rented
GPU; `scripts/gpu_pod.py`). Decoding was constrained to the JSON schema and to Latin script. In a single request this model
stopped after one event, so each record took two: first everything except the events, with a list of the acts in
order, then exactly one event per listed act. Its habitual errors (misread years repeated in the
translations, clipped date quotes, attesting witnesses entered as parties, status words used as event types) were
corrected from the source by `scripts/curate_gemma.py`, and individual records by `scripts/gemma_hand_fixes.py`. Three records
the model could not finish were read and structured directly from the transcription by Claude Opus 5.6
(`scripts/hand_records.py`), which also rewrote the translations of seven others (`data/hand_records/translations.json`).
`extraction_model` tells these records apart. The model comparison above does not cover Gemma.

### Registers labelled in batches by Claude (`scripts/label.py`, `docs/labelling_guide.md`)

The registers added since 27 December 2026 were read in two ways. ist025, bab197, ist156, ist137, bab011, ist078, ist097, eyp090, ist018, bab046, evk001, ist022, rsm106, 33 records of ist148 and 343 of bab150 were read by Claude Opus 5.6 in Claude Code
sessions (28 records of ist078 by the same model through the API); ist148, bab092, bab172, glt114, ist094, rsm161, ist172, bab150, usk531 were read by Claude Sonnet 5.6 through the Message Batches API
(`scripts/label_api.py`, `extraction_effort` `low`), with the same instructions, answer format, rules and checks. Sonnet was chosen after both models had read the same 28 records
of ist078: all answers of both could be stored, the translations of two difficult records read against the source were equally accurate, and Sonnet cost less
than half as much. Its passages are longer and were cut at 700 characters more often. Claude Haiku 5.5 was tried too and not used: it shortened the records. `label.py make` writes
batches of about 22,000 characters of source text, each record with its numbered persons and sums, its witnesses, its date and the glossary entries it needs.
An agent (or, in requests of about 11,000 characters, the API) reads the batch and writes, for every record, both translations, a summary, the places and the acts; an act refers to persons
and sums by number and names the first and last words of its passage. `label.py take` applies the rules, checks and assembly of the
next section and stores the record. Words struck out in the register (`<< >>`)
are not read; letters supplied by the editors are (`4892 [guru]ş`). Fourteen of the 643 records of ist025 were worked out by hand earlier in the same form.

A third way, `scripts/label_plan.py`, sends the same requests one by one through the `claude` command line program on a subscription; no released
register was made with it so far.

What to know before using these registers: `extraction_model` is `claude-opus-5-6` or `claude-sonnet-5-6` and `call_mode` is `batch`. There are no `assets`,
`relations`, payer or payee. `participants` lists the persons the rules recognise and those the reader added, so co-owners, wives
and children named only in passing can be missing. `model_confidence` is a constant 0.95. Where the source contradicts itself (a total that does
not add up, two names for one person), the translations keep its wording and say so in square brackets. The work was
done by a model and spot-checked by a model; no historian has reviewed it.

### Extraction on a local computer (`local.py`, `rules.py`)

A register can also be extracted without a paid API, by a small open model on a laptop without a GPU (Ollama,
`gemma4:e4b`, 4-bit; Intel i5-8250U, 16 GB). A model of this size cannot do the task of section 5 in one request, so the program
around it does as much as it can (the same rules serve the batches above):

* **Read by rule, not by the model**: Hijri dates; attesting witnesses; sums of money with value and currency; most persons ('X b. Y',
  a name with a title, 'X nâm kimesne', or a common given name of the released registers, `data/given_names.txt`); gender, religion and
  legal status (only from words that stand in the name or directly beside it). The model gets persons and sums as numbered lists and
  answers with the numbers. Compared with the released extraction of ist020 and ist033, the rules find 93% of the persons; with
  ist020, ist033 and ist044 (913 records), 95-99% of the witnesses at 97-99% precision and 76-88% of the amounts at 95-97% precision. That
  extraction is itself made by a model: many of the "missed" amounts are shares, animals or cubits rather than money.
* **A worked example in every request** (`data/local_examples.jsonl`): 14 records of ist025 were worked out by hand in the compact form asked
  for. They were chosen by the program as the ones most similar to the rest of the register. Each request carries the most similar one, by
  weighted overlap of word stems and word pairs; a released record of the same period is used instead only if it is much closer (1.8 times).
  The hand-made examples serve 613 of the 643 records. In a first trial with released examples alone, all checks passed and the translations
  were still wrong in places.
* **A glossary cut to the record**: `data/local_glossary.txt` explains about 700 words and set phrases of these registers; a request
  carries only those the record contains, at most 70.
* **Who speaks for whom** (`speakers`): where a deed uses the fixed formulas ('A tarafından vekîl olduğu B ve C şehâdetleriyle sâbit olan
  D', 'E mahzarında'), the request states that D speaks as agent of A before E, and that B and C only testified to the agency. The rule is
  silent where the formula is absent or unclear; it reads about 70 of the 643 records of ist025.
* **A compact answer**: two translations, a summary, places, and up to eight acts. An act names the first and the last three words of
  the passage that states it; the program copies the passage from the source.
* **Checks that talk back** (`faults`): if a translation leaves out a person or a sum, has a figure that is not in the record, copies the
  Ottoman wording, is too short, or gives someone a religion the record does not mention, the model is told exactly that and asked once more. The new text is kept only if fewer faults remain.
* **Assembly** (`assemble`): names and places that are not in the source are left out and noted; a sum the model gave to no act goes
  to the nearest one before it with `amount_kind = other`; the closing date and the names of the witnesses are added to both translations
  by rule, and a date the model copied from the worked example is taken out. Records above 3,000 characters are translated in pieces.

No released register was made this way. A trial on ist025 was ended on 27 December 2026: in the first records read against the source, long deeds had
serious errors that the checks did not catch. The output has the same gaps as the batch labels, and
`model_confidence` is a constant 0.5. `extraction_model` is `gemma4-e4b-local`. The glossary and the 14 examples were written by Claude Opus 5.6 and have not been reviewed by a historian.

Key rules in the prompt: verbatim evidence for everything; no inferred gender / religion /
occupation / relationship / identification; a strict epistemic status vocabulary (allegation,
testimony, judicial finding, court order, imperial order, ...); one event per act and each amount
in exactly one event; witness lists kept separately.

## 6. Validation (`validate.py`, `dedupe.py`, `crossmodel.py`)

Deterministic checks per record: every quote, name, place, date expression and amount text must
occur in the source (diacritic-folded, elisions allowed); gender / status claims need evidence
containing the marker; amounts are re-derived from Turkish number words (incl. distributive and
fused forms, 'kere yüz bin' = x 100,000, rates such as 'yüzde dört' and 'ona on bir', ranges such as
'kırk elli', fractions and sub-units); amounts read by hand and found right although their words do
not parse to the value are listed in `HAND_CHECKED_AMOUNTS` and reported as info; currency normalisation is checked against the written currency; akçe/kuruş
equivalences must be plausible; probate inventories are reconciled (sum of items vs stated total);
referential integrity of all ids; same amount in several events (double counting); translation
length ratio, numbers and names carried into both translations. Corpus-level near-duplicates are
found with MinHash/LSH and exact Jaccard; records written out again in other words are found by
idf-weighted overlap of word stems within a register (>= 0.85, or >= 0.75 when the closing lines
match), and a few pairs are confirmed by hand. About a third of the reworded matches are closely
related records rather than copies, so the column is "possible" duplicates. Cross-model agreement (same prompt, other models)
locates likely problems. None of these is accuracy.

## 7. Human evaluation

A stratified gold set of 520 records (`sample.py`), an offline annotation tool and scoring
(`annotate.py`) measure precision, recall (completeness) and F1 for persons, places, events and
amounts, plus exact-match accuracy for dates, amounts and currencies. Model self-reported
confidence is stored separately and can be calibrated against the gold set. The dataset is not
described as historically verified until this evaluation is done.

## 8. Geocoding (`geocode.py`)

Wikidata (CC0) lookup by exact folded label/alias; settlement-like items with coordinates only;
local place types must resolve uniquely inside the Istanbul region; larger units must be unique or
clearly dominant. Coordinates are modern centroids; matches are automatic and marked unreviewed.
For the registers labelled in batches by Claude the list of new matches was looked through and the doubtful ones were checked in their records: wrong ones (such as Kuşada, the jugs
of Kuşadası, found in Nigeria) were taken out, or set by hand where the place is known (`reviewed_by_hand`).

Quarters of other cities often share their name with one of Istanbul ('mahrûse-i Edirne’de Kasımpaşa mahallesi'). Since the release of
96 registers a quarter, building, landmark or market gets no Istanbul coordinates when the record puts it in another city directly
before naming it, or in 'the said city' when the city named before is not Istanbul (`in_other_city`). The rule knows a fixed list of
cities, so a quarter of a smaller town can still be misplaced; `parent_name` and the evidence help to check. In a released file whose
extractions are not at hand, `scripts/fix_places.py` takes out coordinates that this rule or a later review rejects and changes nothing else.
