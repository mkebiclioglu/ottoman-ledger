"""Deterministic, stratified sampling for the pilot (~100) and the human-annotation set (>=500)."""

from __future__ import annotations

import random
import re
from collections import Counter, defaultdict

# Editor-heading keywords (modern Turkish) -> coarse stratum. Used only for sampling balance,
# never as an extracted fact.
HEADING_STRATA = [
    ("inheritance", r"tereke|miras|vâris|varis|muhallefat|taksim"),
    ("slavery", r"köle|cariye|câriye|azat|azad|ıtk"),
    ("marriage_family", r"nikâh|nikah|boşa|muhalaa|mehir|nafaka|vasi|evlen"),
    ("waqf_religious", r"vakf|vakıf|mütevelli|cami|mescid|imam|zaviye|ihtida|müslüman"),
    ("criminal", r"katl|öldür|yarala|hırsız|çal[dı]|darp|döv|küfr|küfür|tazir|zina|şarap|içki|cürm|eşkıya"),
    ("prices", r"narh|fiyat"),
    ("tax_revenue", r"vergi|cizye|mukataa|iltizam|öşür|avarız|haraç|tımar"),
    ("debt_credit", r"borç|alacak|ödünç|karz|kefil|rehin|havale"),
    ("lease", r"kira|icare|icâre"),
    ("real_estate_sale", r"sattığı|satış|satın|bey‘|mülk"),
    ("administration", r"ferman|hüküm|tayin|atan|naip|nâib|emr|buyruldu|görevlendir|berat"),
    ("construction", r"tamir|inşa|bina|yapı|su yolu|çeşme|kaldırım"),
    ("trade_guild", r"esnaf|dükkân|dükkan|tüccar|ticaret|gemi|mal"),
]


def stratum(heading: str) -> str:
    h = heading.lower()
    for name, rx in HEADING_STRATA:
        if re.search(rx, h):
            return name
    return "other"


def length_band(n: int) -> str:
    return "short" if n < 700 else "medium" if n < 2000 else "long"


def century(volume: dict) -> int | None:
    g = volume.get("gregorian_start")
    return (g // 100 + 1) if g else None


def pilot_sample(records: list[dict], volumes: dict[str, dict], n_per_volume: int = 1, seed: int = 20261129, n_long: int = 2) -> list[dict]:
    """One record per volume (covers every court and century), balancing heading strata, length bands,
    and including Arabic-language records."""
    rng = random.Random(seed)
    by_vol: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        if r["text"].strip() and r["n_chars"] <= 20000:
            by_vol[r["volume_id"]].append(r)
    cat_count: Counter = Counter()
    len_count: Counter = Counter()
    picked = []
    vids = sorted(by_vol)
    rng.shuffle(vids)
    want_arabic = 6
    for vid in vids:
        cands = by_vol[vid]
        for _ in range(n_per_volume):
            if want_arabic > 0:
                ar = [r for r in cands if (r.get("language_note") or "").lower().startswith("arap")]
                if ar:
                    r = rng.choice(ar)
                    picked.append(r); cands.remove(r); want_arabic -= 1
                    cat_count[stratum(r["heading"])] += 1; len_count[length_band(r["n_chars"])] += 1
                    continue
            options = defaultdict(list)
            for r in cands:
                options[(stratum(r["heading"]), length_band(r["n_chars"]))].append(r)
            key = min(options, key=lambda k: (cat_count[k[0]], len_count[k[1]], rng.random()))
            r = rng.choice(options[key])
            picked.append(r); cands.remove(r)
            cat_count[key[0]] += 1; len_count[key[1]] += 1
    # plus a few very long records (inventories, fermans) to exercise split-mode translation
    long_pool = sorted((r for r in records if 8000 < r["n_chars"] <= 20000 and r not in picked), key=lambda r: r["record_id"])
    picked += rng.sample(long_pool, min(n_long, len(long_pool)))
    return picked


def annotation_sample(records: list[dict], volumes: dict[str, dict], pilot_ids: set[str], n_total: int = 500,
                      seed: int = 7) -> list[dict]:
    """Pilot records plus a stratified draw over century x court x heading stratum x length band."""
    rng = random.Random(seed)
    chosen = [r for r in records if r["record_id"] in pilot_ids]
    cells: dict[tuple, list[dict]] = defaultdict(list)
    for r in records:
        if r["record_id"] in pilot_ids or not r["text"].strip():
            continue
        v = volumes[r["volume_id"]]
        cells[(century(v), v["court_code"], stratum(r["heading"]), length_band(r["n_chars"]))].append(r)
    keys = sorted(cells, key=lambda k: tuple(str(x) for x in k))
    rng.shuffle(keys)
    # round-robin over cells so rare combinations are represented
    while len(chosen) < n_total and keys:
        nxt = []
        for k in keys:
            if len(chosen) >= n_total:
                break
            if cells[k]:
                chosen.append(cells[k].pop(rng.randrange(len(cells[k]))))
            if cells[k]:
                nxt.append(k)
        keys = nxt
    return chosen
