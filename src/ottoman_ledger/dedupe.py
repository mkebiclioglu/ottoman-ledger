"""Near-duplicate detection across the whole corpus (MinHash + LSH, verified by exact Jaccard).

Duplicates are expected and informative: scribes re-registered records ("Önceki kaydın eksik
tekrarıdır"), and the same imperial order was copied into several courts' registers. They are
flagged, never removed.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

from .validate import fold

N_PERM, BANDS = 64, 16
ROWS = N_PERM // BANDS
PRIME = (1 << 61) - 1


def shingles(text: str, k: int = 5) -> np.ndarray:
    toks = [fold(t) for t in re.findall(r"\S+", text)]
    toks = [t for t in toks if t]
    if len(toks) < k:
        toks = toks + [""] * (k - len(toks))
    sh = {int.from_bytes(hashlib.blake2b(" ".join(toks[i : i + k]).encode(), digest_size=8).digest(), "little") & PRIME
          for i in range(len(toks) - k + 1)}  # stable across runs (no PYTHONHASHSEED dependence)
    return np.fromiter(sh, dtype=np.uint64)


def find_duplicates(records: list[dict], threshold: float = 0.8, min_chars: int = 200, seed: int = 1) -> list[dict]:
    rng = np.random.default_rng(seed)
    a = rng.integers(1, PRIME, N_PERM, dtype=np.uint64)
    b = rng.integers(0, PRIME, N_PERM, dtype=np.uint64)
    sets, sigs, ids = [], [], []
    for r in records:
        if r["n_chars"] < min_chars:
            continue
        s = shingles(r["text"])
        sets.append(set(s.tolist()))
        # (a*x + b) mod p with uint64 wraparound is a valid universal-ish hash family for MinHash
        h = (s[None, :] * a[:, None] + b[:, None])
        sigs.append(h.min(axis=1))
        ids.append(r["record_id"])
    buckets: dict = defaultdict(list)
    for i, sig in enumerate(sigs):
        for bnd in range(BANDS):
            buckets[(bnd, sig[bnd * ROWS : (bnd + 1) * ROWS].tobytes())].append(i)
    cand = set()
    for members in buckets.values():
        if 1 < len(members) <= 200:
            for x in range(len(members)):
                for y in range(x + 1, len(members)):
                    cand.add((members[x], members[y]))
    out = []
    for i, j in cand:
        inter = len(sets[i] & sets[j])
        jac = inter / len(sets[i] | sets[j])
        contain = inter / min(len(sets[i]), len(sets[j]))
        if jac >= threshold or contain >= 0.9:
            out.append({"a": ids[i], "b": ids[j], "jaccard": round(jac, 3), "containment": round(contain, 3)})
    out.sort(key=lambda d: (d["a"], d["b"]))
    return out


def run(corpus_dir: Path) -> dict:
    recs = [json.loads(l) for l in open(corpus_dir / "records.jsonl", encoding="utf-8")]
    pairs = find_duplicates(recs)
    (corpus_dir / "duplicates.json").write_text(json.dumps(pairs, indent=0))
    same_vol = sum(1 for p in pairs if p["a"][:6] == p["b"][:6])
    return {"pairs": len(pairs), "same_volume": same_vol, "cross_volume": len(pairs) - same_vol}
