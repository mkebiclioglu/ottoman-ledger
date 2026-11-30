# Annotation guidelines

The gold set measures how accurate and how complete the automatic extraction is. Annotators
need reading knowledge of Ottoman Turkish in Latin transcription and of Ottoman legal formulae.
Two annotators per record are recommended for a 20% overlap subset to measure inter-annotator
agreement.

## Sample

`work/corpus/sample_annotation.json`: 520 records (the 102 pilot records plus 418 drawn by
round-robin over century x court x editor-heading stratum x length band; seeds are fixed in
`sample.py`). It covers 16th-19th centuries, 20 courts, 14 subject strata, short / medium / long
records and Arabic-language records.

## Workflow

1. `ottoman-ledger annotate-export` writes one packet per record to `annotation/packets/`.
2. Open `annotation/tool/index.html` in a browser (works offline), load a packet.
3. Read the transcription. For every pre-filled person, place, date and event choose
   correct / partially correct / incorrect. Fix partially correct items and delete incorrect ones
   in the JSON. Add every missing item. Gold must follow the same rules as the model (below).
4. Save; move `<record_id>.gold.json` into `annotation/gold/`.
5. `ottoman-ledger annotate-score --model <name>` computes precision, recall (completeness), F1
   and exact-match accuracies.

## What counts

- Persons: everyone named who acts or is acted upon, including the deceased, heirs, neighbours
  named as boundaries, officials. Instrumental witnesses (şuhûdü'l-hâl) go only into
  `instrumental_witnesses`.
- Gender, religion, legal status, occupation, origin: only when explicit in the text; the
  evidence quote must contain the marker.
- Places: every named place, with the administrative parent when stated.
- Dates: every date expression; Hijri components only as written (no day for evâil/evâsıt/evâhir).
- Events: one per distinct act. Use the status vocabulary strictly - an allegation stays an
  allegation even when later proven (the proof is a separate `judicial_finding` event); an order
  is never evidence of compliance.
- Amounts: every sum of money with its own event; number words converted to digits; currency as
  written; equivalences linked.

## Metrics reported

- Precision / recall / F1 for persons, places, events (category + status), amounts (value +
  currency), witnesses.
- Exact-match accuracy for Hijri dates (per expression), amount values and currencies.
- Completeness = recall against gold, reported alongside precision.
- Model `model_confidence` is never used as a measure of accuracy; calibration can be checked
  against the gold set.

Until enough gold is in place, the dataset must not be described as historically verified.
