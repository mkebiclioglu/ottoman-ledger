"""README.tr.md must carry the same registers, counts and commands as README.md."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EN, TR = ((ROOT / f).read_text(encoding="utf-8") for f in ("README.md", "README.tr.md"))


def rows(text):
    return re.findall(r"^\| ([a-z]{3}\d{3}) \| .+? \| H\. (\S+) / (?:M\. )?(\S+) \| (\d+) \|$", text, re.M)


def test_same_registers_and_totals():
    assert rows(EN) and rows(EN) == rows(TR)
    total = sum(int(r[3]) for r in rows(EN))
    assert f"{total:,} records from {len(rows(EN))} registers" in EN
    assert f"{len(rows(TR))} sicilden {total:,}".replace(",", ".") + " kayıt" in TR


def test_same_code_blocks():
    blocks = [re.findall(r"```\w+\n.*?```", t, re.S) for t in (EN, TR)]
    assert blocks[0] and blocks[0] == blocks[1]
