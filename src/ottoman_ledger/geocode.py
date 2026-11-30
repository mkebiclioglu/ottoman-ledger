"""Conservative geocoding against Wikidata (CC0), cached in data/gazetteer.json.

Coordinates are attached only when a historical name can be matched to exactly one Wikidata
settlement-like item by exact (folded) label/alias, with these tie-breaks:
* local place types (mahalle, village, town, kaza, nahiye, landmark...) prefer a unique candidate
  inside the Istanbul region bounding box (all courts in the corpus sit in Istanbul);
* larger units (city, sancak, province, region, country) accept a candidate only if it is unique or
  clearly dominant (>= 5x the sitelinks of the runner-up).
Everything else stays unlocated. Modern coordinates are a centroid of the *modern* entity; the
historical extent of a mahalle or village can differ. Every match is marked unreviewed.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAZ_FILE = ROOT / "data" / "gazetteer.json"
UA = "OttomanLedger/0.1 (historical research dataset; contact via GitHub repository)"
ISTANBUL_BBOX = (40.75, 27.95, 41.65, 29.95)  # lat_min, lon_min, lat_max, lon_max (incl. Princes' Islands, Kartal, Gebze edge)
LOCAL_TYPES = {"mahalle", "village", "town", "kaza", "nahiye", "landmark", "building", "market", "waterway"}
SETTLEMENT_HINTS = re.compile(
    r"mahalle|semt|köy|ilçe|il\b|şehir|kent|kasaba|ada\b|neighbo|quarter|village|district|city|town|province|"
    r"island|region|bölge|capital|başkent|municipality|belde|country|ülke|sancak|eyalet|vilayet|historical|tarihi|ancient|antik",
    re.I,
)
TYPE_SUFFIX = re.compile(
    r"\s+(?:mahallesi|mahalle-i|mahallesinde|karyesi|karye-i|kazası|kazâsı|nâhiyesi|nahiyesi|sancağı|livâsı|kasabası|köyü|"
    r"eyâleti|vilâyeti|kal‘ası|kalesi|nâm karye|nâm mahalle)$",
    re.I,
)
PRECISION = {"mahalle": "neighborhood_modern_centroid", "village": "village_modern_centroid", "town": "town",
             "kaza": "district", "nahiye": "district", "city": "city", "sancak": "region", "province": "region",
             "region": "region", "country": "country", "building": "building", "landmark": "landmark", "market": "landmark",
             "waterway": "landmark", "other": "approximate"}


def fold(s: str) -> str:
    s = s.replace("İ", "i").replace("I", "ı").lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).replace("ı", "i")
    return re.sub(r"[^a-z0-9çğöşü]+", "", s)


def base_name(name: str) -> str:
    n = re.sub(r"[‘’'`]", "’", name.strip())
    n = TYPE_SUFFIX.sub("", n)
    n = re.sub(r"^(?:medîne-i|mahmiye-i|nefs-i|kasaba-i|karye-i|kazâ-i|nâhiye-i)\s*", "", n, flags=re.I)
    return n.strip(" ,.")


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def wikidata_candidates(name: str) -> list[dict]:
    q = urllib.parse.urlencode({"action": "wbsearchentities", "search": name, "language": "tr", "uselang": "tr",
                                "type": "item", "limit": 15, "format": "json"})
    hits = _get(f"https://www.wikidata.org/w/api.php?{q}").get("search", [])
    ids = [h["id"] for h in hits]
    if not ids:
        return []
    q2 = urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(ids), "props": "labels|aliases|descriptions|claims|sitelinks",
                                 "languages": "tr|en", "format": "json"})
    ents = _get(f"https://www.wikidata.org/w/api.php?{q2}").get("entities", {})
    out = []
    for qid, e in ents.items():
        coord = (e.get("claims", {}).get("P625") or [{}])[0].get("mainsnak", {}).get("datavalue", {}).get("value")
        if not coord:
            continue
        labels = [v["value"] for v in e.get("labels", {}).values()]
        aliases = [a["value"] for lang in e.get("aliases", {}).values() for a in lang]
        desc = " ".join(v["value"] for v in e.get("descriptions", {}).values())
        country = (e.get("claims", {}).get("P17") or [{}])[0].get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
        out.append({"qid": qid, "labels": labels, "aliases": aliases, "description": desc, "lat": coord["latitude"],
                    "lon": coord["longitude"], "sitelinks": len(e.get("sitelinks", {})), "country_qid": country,
                    "label_tr": e.get("labels", {}).get("tr", {}).get("value") or (labels[0] if labels else qid)})
    return out


def choose(name: str, place_type: str, cands: list[dict]) -> tuple[dict | None, str]:
    fn = fold(name)
    exact = [c for c in cands if fn in {fold(x) for x in c["labels"] + c["aliases"]} and SETTLEMENT_HINTS.search(c["description"] or "")]
    if not exact:
        return None, "no_exact_settlement_match"
    if place_type in LOCAL_TYPES:
        a, b, c_, d = ISTANBUL_BBOX
        ist = [c for c in exact if a <= c["lat"] <= c_ and b <= c["lon"] <= d]
        if len(ist) == 1:
            return ist[0], "unique_istanbul_match"
        if len(ist) > 1:
            return None, "ambiguous_istanbul"
        if len(exact) == 1:
            return exact[0], "unique_match_outside_istanbul"
        return None, "ambiguous"
    exact.sort(key=lambda c: -c["sitelinks"])
    if len(exact) == 1 or exact[0]["sitelinks"] >= 5 * max(1, exact[1]["sitelinks"]):
        return exact[0], "unique_or_dominant_match"
    return None, "ambiguous"


class Gazetteer:
    def __init__(self, data: dict):
        self.data = data  # key "<folded base name>|<place_type>" -> entry

    @classmethod
    def load(cls) -> "Gazetteer":
        return cls(json.loads(GAZ_FILE.read_text(encoding="utf-8")) if GAZ_FILE.exists() else {})

    def save(self):
        GAZ_FILE.write_text(json.dumps(self.data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")

    @staticmethod
    def key(name: str, place_type: str) -> str:
        return f"{fold(base_name(name))}|{place_type}"

    def lookup(self, place: dict, parent: str | None = None) -> dict | None:
        e = self.data.get(self.key(place["name_original"], place["place_type"]))
        if not e or not e.get("qid"):
            return None
        return {"lat": e["lat"], "lon": e["lon"], "modern_name": e["label_tr"], "country": None,
                "precision": PRECISION.get(place["place_type"], "approximate"),
                "source": f"wikidata:{e['qid']} ({e['rule']}; automatic, unreviewed)"}

    def populate(self, places: list[dict], sleep: float = 0.3) -> dict:
        stats = {"queried": 0, "matched": 0}
        for pl in places:
            k = self.key(pl["name_original"], pl["place_type"])
            if k in self.data:
                continue
            name = base_name(pl["name_original"])
            if len(fold(name)) < 3:
                self.data[k] = {"name": name, "qid": None, "rule": "too_short"}
                continue
            try:
                cands = wikidata_candidates(name)
            except Exception as ex:  # noqa: BLE001
                self.data[k] = {"name": name, "qid": None, "rule": f"lookup_error: {ex}"[:120]}
                continue
            stats["queried"] += 1
            c, rule = choose(name, pl["place_type"], cands)
            if c:
                stats["matched"] += 1
                self.data[k] = {"name": name, "qid": c["qid"], "label_tr": c["label_tr"], "lat": round(c["lat"], 5),
                                "lon": round(c["lon"], 5), "description": c["description"][:120], "rule": rule}
            else:
                self.data[k] = {"name": name, "qid": None, "rule": rule, "n_candidates": len(cands)}
            time.sleep(sleep)
        self.save()
        return stats
