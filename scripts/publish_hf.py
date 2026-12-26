"""Publish the dataset to the Hugging Face Hub (PRIVATE by default).

Do not run before (1) the full-corpus run is approved and (2) redistribution rights for the
transcription text are cleared. Usage:

    HF_TOKEN=... python scripts/publish_hf.py --parquet work/out/ottoman_ledger.parquet \
        --repo <owner>/ottoman-ledger [--public]
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ottoman_ledger.hfcard import render  # noqa: E402


def quality_summary(parquet: Path) -> str:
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
    lines = ["Human gold-set evaluation has not been carried out yet. Every record went through deterministic checks "
             "against its own transcription (quotes, names, places, dates, amounts and currencies must occur in the source; "
             "gender, religion and status claims need explicit evidence; dates are re-parsed and converted independently of the model; "
             "inventory totals are reconciled). Results for this release:", ""]
    lines += [f"- `{k}`: {v} of {n} records" for k, v in st]
    if top:
        lines += ["", "Most frequent error-level checks (records affected): " + ", ".join(f"`{k}` {v}" for k, v in top) + ".",
                  "Filter with `validation_status` or inspect `validation_issues` per row."]
    warn = con.sql(f"""select i.code, count(distinct source_record_id) from (select source_record_id, unnest(validation_issues) i from {f})
                       where i.level='warning' group by 1 order by 2 desc limit 5""").fetchall()
    if warn:
        lines += ["", "Most frequent warnings (records affected): " + ", ".join(f"`{k}` {v}" for k, v in warn) + ". "
                  "Warnings flag items for review: e.g. a modern place name suggested by the model, a translation that writes a "
                  "number in words, or Hijri date components where the model's reading differs from the deterministic parser "
                  "(the published date columns always use the parser)."]
    cur = con.sql(f"""select
            count(distinct source_record_id) filter (where len(list_filter(record_ambiguity_flags, lambda x: x like 'curation: %')) > 0),
            count(distinct source_record_id) filter (where len(list_filter(record_ambiguity_flags, lambda x: x like 'curation (automatic)%')) > 0),
            count(distinct source_record_id) filter (where len(list_filter(record_ambiguity_flags, lambda x: x like 'curation (structural)%' or x like 'curation (schema repair)%')) > 0)
        from {f}""").fetchall()[0]
    lines += ["", f"Post-processing without further model calls, logged per record in `record_ambiguity_flags`: "
              f"hand corrections checked against the transcription ({cur[0]} records, `curation: ...`); amounts reset to "
              f"the number written in words when the model's figure disagreed and the wording is unambiguous "
              f"({cur[1]} records, `curation (automatic): ...`); removal of dangling references, of the court listed "
              f"as a place, and enum/schema fixes ({cur[2]} records, `curation (structural)` / `curation (schema repair)`)."]
    lines += ["", "On 79 records of a pilot sample drawn from all 100 registers, Hy4 Flash agreed with Claude Opus 5.5 on document "
              "type for 87% of records and on persons, amount values and registration dates for 81-84% (agreement F1). "
              "Agreement is not accuracy. Register glt090 was extracted with a different model, Gemma 4 26B-A4B (three of its records by Claude Opus 5.6), "
              "which that comparison does not cover; see `extraction_model`."]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parquet", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--public", action="store_true")
    ap.add_argument("--status", default="67 of 100 registers released")
    ap.add_argument("--release-notes", default="")
    a = ap.parse_args()
    from huggingface_hub import HfApi

    api = HfApi()
    api.create_repo(a.repo, repo_type="dataset", private=not a.public, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        shutil.copy(a.parquet, d / "ottoman_ledger.parquet")
        (d / "README.md").write_text(render(Path(a.parquet), None, a.repo, a.status, release=a.release_notes, evaluation=quality_summary(Path(a.parquet))), encoding="utf-8")
        for f in ("docs/data_dictionary.md", "docs/example_queries.sql", "docs/methodology.md", "NOTICE.md"):
            if (ROOT / f).exists():
                shutil.copy(ROOT / f, d / Path(f).name)
        api.upload_folder(folder_path=str(d), repo_id=a.repo, repo_type="dataset", commit_message="Upload OttomanLedger")
    print(f"https://huggingface.co/datasets/{a.repo} ({'public' if a.public else 'private'})")


if __name__ == "__main__":
    main()
