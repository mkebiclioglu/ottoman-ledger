"""Conservative geocoding against Wikidata (CC0), cached in data/gazetteer.json.

Coordinates are attached only when a historical name can be matched to exactly one Wikidata
settlement-like item by exact (folded) label/alias, with these tie-breaks:
* local place types (mahalle, village, town, kaza, nahiye, landmark...) prefer a unique candidate
  inside the Istanbul region bounding box (all courts in the corpus sit in Istanbul);
* larger units (city, sancak, province, region, country) accept a candidate only if it is unique or
  clearly dominant (>= 5x the sitelinks of the runner-up).
Everything else stays unlocated. Modern coordinates are a centroid of the *modern* entity; the
historical extent of a mahalle or village can differ. Every match is marked unreviewed, except the few set by hand (`reviewed_by_hand`).
"""

from __future__ import annotations

import functools
import json
import re
import ssl
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAZ_FILE = ROOT / "data" / "gazetteer.json"
UA = "gazetteer-lookup/0.1 (small research script)"  # generic on purpose: Wikidata need not know the project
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
    n = re.sub(r"^(?:medîne-i|mahmiye-i|mahmiye-yi|mahrûse-i|mahruse-i|nefs-i|kasaba-i|karye-i|kazâ-i|nâhiye-i)\s*", "", n, flags=re.I)
    return n.strip(" ,.")


# Standard identifications of Ottoman names with modern places (well established in the literature);
# looked up under the modern name and marked rule=curated_alias.
CURATED_ALIASES = {
    "bozok": "Yozgat", "sultanselim": "Yavuz Sultan Selim",  # Bozok sancak; the search otherwise returns a site in Kazakhstan
    "bogazici": "Boğaziçi", "kostantiniyye": "İstanbul", "konstantiniyye": "İstanbul", "deraliyye": "İstanbul", "dersaadet": "İstanbul",
    "asitane": "İstanbul", "deralliye": "İstanbul", "asitaneialiyye": "İstanbul", "asitaneisaadet": "İstanbul", "istanbul": "İstanbul", "islambol": "İstanbul", "mahmiyeiistanbul": "İstanbul",
    "sam": "Şam", "samiserif": "Şam", "haleb": "Halep", "misir": "Mısır", "kahire": "Kahire", "burusa": "Bursa",
    "bursa": "Bursa", "edirne": "Edirne", "iznikmid": "İzmit", "izmid": "İzmit", "gekvize": "Gebze", "gegbuze": "Gebze",
    "tekvurdagi": "Tekirdağ", "rodoscuk": "Tekirdağ", "kefe": "Feodosiya", "trabzon": "Trabzon", "sinob": "Sinop",
    "sakiz": "Sakız Adası", "midilli": "Midilli", "selanik": "Selanik", "bagdad": "Bağdat", "kudus": "Kudüs",
    "mekke": "Mekke", "medine": "Medine", "kayseriyye": "Kayseri", "kayseri": "Kayseri", "sivas": "Sivas",
    "konya": "Konya", "ankara": "Ankara", "ruha": "Şanlıurfa", "amid": "Diyarbakır",
    # Ottoman names of the Princes' Islands and nearby places (resolved in the Istanbul index)
    "adaikebir": "Büyükada", "buyukada": "Büyükada", "heybeliadasi": "Heybeliada", "heybeli": "Heybeliada",
    "burgazadasi": "Burgazada", "burgaz": "Burgazada", "kinaliadasi": "Kınalıada", "kinali": "Kınalıada", "engürü": "Ankara", "engurü": "Ankara", "engur": "Ankara",
}
# Large cities whose modern name is ambiguous in Wikidata search (city / province / municipality share the
# label), pinned by hand to the city item; used for city/town/kaza/nahiye/other places of a curated alias.
PINNED = {
    "İstanbul": ("Q406", 41.01, 28.96028), "Ankara": ("Q3640", 39.93576, 32.83869),
    "Bursa": ("Q40738", 40.19133, 29.08054), "Edirne": ("Q43387", 41.67304, 26.57361),
    "Konya": ("Q79857", 37.87277, 32.49214), "Sivas": ("Q107401", 39.75, 37.01667),
    "Trabzon": ("Q45301", 41.005, 39.7225),
    # Sultan Selim = the Yavuz Sultan Selim quarter in Fatih, not modern Sultanselim in Kağıthane
    "Yavuz Sultan Selim": ("Q6070316", 41.02711, 28.95499), "Yozgat": ("Q210292", 39.82083, 34.80833), "Şam": ("Q3766", 33.51306, 36.29194),
    "Kayseri": ("Q48338", 38.7225, 35.4875), "Sinop": ("Q599416", 42.02667, 35.15111),
    "Tekirdağ": ("Q182009", 40.98333, 27.51667), "Şanlıurfa": ("Q133118", 37.15833, 38.79167),
    "Boğaziçi": ("Q35958", 41.12, 29.08), "Kahire": ("Q85", 30.04444, 31.23583),
    # Princes' Islands: farther than the local radius from most courts, and the global search finds
    # other islands of the same name (Heybeliada off Kaş), so pinned for every place type
    "Büyükada": ("Q989883", 40.85778, 29.12), "Heybeliada": ("Q253317", 40.875, 29.08944),
    "Burgazada": ("Q6043285", 40.88028, 29.06855), "Kınalıada": ("Q579117", 40.91306, 29.05),
}
ANY_TYPE_PINS = {"Büyükada", "Heybeliada", "Burgazada", "Kınalıada"}
# (folded name, court) -> (qid, lat, lon, label): a name that means a different place depending on the
# court. Maltepe under Üsküdar is the Asian-shore village, not the Zeytinburnu quarter across the water;
# 'Sultan Selim' under Davud Paşa is the Yavuz Sultan Selim quarter in Fatih, not Sultanselim in Kağıthane.
COURT_PINS = {
    ("maltepe", "usk"): ("Q739547", 40.92472, 29.13083, "Maltepe"),
    ("sultanselim", "dpm"): ("Q6070316", 41.02711, 28.95499, "Yavuz Sultan Selim"),
}
# Ottoman 'Mısır' called as a city is Cairo (Mısır-ı Kâhire), as a region/country Egypt
CITY_ONLY_ALIASES = {"misir": "Kahire"}
PIN_TYPES = {"city", "town", "kaza", "nahiye", "other", "region"}
# Long Ottoman epithets of Istanbul (folded), e.g. Dârü'l-hilâfeti'l-aliyye Kostantıniyyeti'l-mahmiye
ISTANBUL_EPITHET = re.compile(r"^(?:medineti|bemakami|darulhilafetilaliyye(?:i|ve)?)?kostantiniyye(?:t[iu]l|i|e?l)?(?:mahmiy+e|mahruse)?$")

# Names that are local villages / neighbourhoods under an Ottoman name (only for those place types)
LOCAL_ALIASES = {"arnavud": "Arnavutköy", "arnavut": "Arnavutköy"}
# Ottoman towns / judicial districts of greater Istanbul that are neighbourhoods today; only these
# may match a modern quarter when the record calls them a town, kaza or nahiye.
HISTORIC_ISTANBUL_TOWNS = {"galata": "Galata", "tophane": "Tophane", "kasimpasa": "Kasımpaşa", "eyub": "Eyüp",
                           "eyyub": "Eyüp", "eyup": "Eyüp", "eyubsultan": "Eyüp", "hasköy": "Hasköy", "haskoy": "Hasköy",
                           "besiktas": "Beşiktaş", "uskudar": "Üsküdar", "iskudar": "Üsküdar", "kadikoy": "Kadıköy",
                           "beyoglu": "Beyoğlu", "ortakoy": "Ortaköy", "kartal": "Kartal", "pendik": "Pendik",
                           "yenikoy": "Yeniköy", "sariyer": "Sarıyer", "bebek": "Bebek", "rumelihisari": "Rumelihisarı"}
# Ethnonyms and similar words the model sometimes types as places: never geocoded on their own
NOT_PLACES = {"arnavud", "arnavut", "rum", "frenk", "arab", "acem", "kurd", "tatar", "ordek", "ordekkasabi", "beyti"}
# Generic nouns (bath, market, church, spring, pool) that only identify a place together with its context
GENERIC_NAMES = {"kasaba", "yali", "baglar", "pasa", "hamam", "hammam", "carsi", "kilise", "eskikilise", "pinar", "ciftehavuz", "cami", "mescid", "han", "orta",
                 "ciftlik", "turbe"}
# Names reviewed by hand whose only search results are wrong (homonyms in other countries or modern
# quarters); left unmatched rather than guessed
REVIEWED_NO_MATCH = {"baya", "molova", "kostere",  # Baja (Hungary), Molivos (Lesbos), a nahiye of Kayseri; search returns places in Epirus, the Urals, Gümüşhane
                     "kervansaray", "yeldegirmeni",  # a caravanserai / a windmill, not named places
                     "akcahisar",  # Akçahisar = Krujë (Albania); search returns Anadolu Hisarı
                     "seban", "karcik",  # uncertain; search returns a village in Papua / in Kütahya
                     "fenar",  # kazâ-i Fenâr (Fanari in Thessaly); search returns a village in the Peloponnese
                     "hamid",  # Hamid sancak (Isparta); search returns a village in Iran
                     "kite", "tarhala", "isim", "kuhistan", "haslar", "isbat", "sogudlu", "yenisehir", "fener",
                     "murtazaabad", "sufla", "kesab",
                     "samako",  # Samokov (Bulgaria); search returns a stream in Mali
                     "lefke",   # Lefke (Bilecik) or Cyprus; ambiguous, and Cyprus is not Ottoman before 1571
                     "abaza",   # Abkhazia / Abaza people; search returns a town in Siberia
                     "akra",    # sancak name; search returns Accra (Ghana)
                     "kolina",  # search returns a barangay in Davao City
                     "tasra",   # taşra = the provinces; search returns a village in Iran
                     "hanicedid",  # hân-ı cedîd = 'the new inn'; search returns Koza Hanı in Bursa
                     "sagman", "teman", "hisaronu", "iskender",  # uncertain; search returns villages in Tunceli, Albania, Kars, Edirne
                     "livadiye",  # Livadya (Boeotia); search returns a village on Andros
                     "sark",    # şark = the East; search returns the Channel Island of Sark
                     "megri",   # Meğri = Fethiye; search returns a town in Armenia
                     "pecin", "velesin",  # Peçin (Muğla), Veles (Macedonia); search returns places in Czechia
                     "hora", "kotar", "mud", "rusi", "degirmen", "sugla",  # homonyms in Ukraine, India, Iran, Romania, Erzincan; Sığla read as Suvla
                     "ulus",    # Ulus kaza (Bartın); only the modern Beşiktaş quarter is found
                     # homonyms found for the 2026-12 registers: Borlı/Turgut kazas (Manisa), Çekmece, Istranca,
                     # İnönü (Eskişehir), Görele near Yalakâbâd, Yeni(ce)hisar (Rumeli or Anadolu Hisarı),
                     # Bahriye Kalesi; and village / quarter names matched to unrelated modern quarters
                     "borli", "turgut", "cekmece", "istranca", "inonu", "gorele", "yenihisar", "yenicehisar",
                     "bahriye", "pasak", "gultepe", "akbaba", "karaagac", "baglarbasi", "yunus", "alibey", "cavus"}


# "mahrûse-i Edirne’de Kasımpaşa mahallesinde": a quarter of another city that shares its name with one of Istanbul
_OTHER_CITY = (r"(?:Edirne|Edrene|Burs[ae]|Burusa|Belgra[dt]|Sel[aâ]nik|Konya|Ankara|İzmir|Haleb|Sofya|Filibe|Rodos[cç]uk|Tek[fv]urda[gğ]ı|Gelibolu|"
               r"İzni[kğ]mid|İzmid|Silivri|Trabzon|Sinob|Amasya|Tokad|Sivas|Bağdad|Kudüs|Yanya|Üsküb|Ma[gğ]?nisa|Kütahya|Yenişehir|Siroz|Kefe|"
               r"Kay[sş]eriy?y?e?|Dimetoka|Çorlu|Gümülcine)")
_IN_OTHER_CITY = re.compile(_OTHER_CITY + r"(?:[’'‘]?n?[dt][ae]\b|[’'‘]?n?[ıiuü]n\b|\s+(?:mah[aâ]ll[aâ]t\w*|muz[aâ]f[aâ]t\w*|kasabas\w+|kazâsında|şehrinde))")
_THE_CITY = re.compile(r"(?:mahmiyy?e|mahr[uû]se|med[iî]ne)-i " + _OTHER_CITY)
_SAID_CITY = re.compile(r"(?:mahmiyy?e|mahr[uû]se|med[iî]ne)-i (?:mezb[uû]re|mezk[uû]re|merk[uūû]me)\w*")
_ISTANBUL_PLACE = re.compile(r"İstanbul|İslambol|Galata|Eyy?ûb|Üsküdar|Kostantın|Kapı|kapı|Kapu|kapu|mahallesi")


def in_other_city(text: str, name: str, place_type: str) -> bool:
    """The record itself puts this quarter or building in a city other than Istanbul, directly before naming it."""
    i = text.find(name)
    if place_type not in ("mahalle", "building", "landmark", "market") or i < 0:
        return False
    before = text[max(0, i - 60):i]
    city = None
    for city in _IN_OTHER_CITY.finditer(before):
        pass
    if city and not _ISTANBUL_PLACE.search(before[city.end():]):
        return True
    # "medîne-i mezkûrede ... Sarâchâne Çarşısı": the said city is the one named before, if Istanbul was not
    return bool(_THE_CITY.search(text[:i]) and _SAID_CITY.search(text[max(0, i - 130):i])
                and not re.search(r"İstanbul|İslambol|Galata|Eyy?ûb|Üsküdar|Kostant|Âsitâne", text[:i]))


def in_istanbul(lat: float, lon: float) -> bool:
    return ISTANBUL_BBOX[0] <= lat <= ISTANBUL_BBOX[2] and ISTANBUL_BBOX[1] <= lon <= ISTANBUL_BBOX[3]


def _tls() -> ssl.SSLContext:
    """Certificates from certifi when it is installed: python.org builds on macOS come without a usable store."""
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def _get(url: str, attempts: int = 5) -> dict:
    for i in range(attempts):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=30, context=_tls()) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and i < attempts - 1:
                time.sleep(max(int(e.headers.get("Retry-After") or 0) + 1, 5 * (i + 1)))
                continue
            raise


@functools.lru_cache(maxsize=None)  # the same name comes up under several courts and place types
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
    if place_type in ("town", "kaza", "nahiye", "city"):
        exact = [c for c in exact if not re.search(r"neighbo|mahalle|quarter", c["description"] or "", re.I)]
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
        self.loaded = dict(data)

    @classmethod
    def load(cls) -> "Gazetteer":
        return cls(json.loads(GAZ_FILE.read_text(encoding="utf-8")) if GAZ_FILE.exists() else {})

    def save(self):
        """Writes only what this run looked up over what is on disk now: another run may have saved in the meantime."""
        mine = {k: v for k, v in self.data.items() if self.loaded.get(k) != v}
        self.data = {**(json.loads(GAZ_FILE.read_text(encoding="utf-8")) if GAZ_FILE.exists() else {}), **mine}
        tmp = GAZ_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(GAZ_FILE)
        self.loaded = dict(self.data)

    @staticmethod
    def key(name: str, place_type: str, court: str | None = None) -> str:
        k = f"{fold(base_name(name))}|{place_type}"
        return f"{k}|{court}" if court and place_type in LOCAL_TYPES else k

    def lookup(self, place: dict, parent: str | None = None, court: str | None = None) -> dict | None:
        e = self.data.get(self.key(place["name_original"], place["place_type"], court))
        if not e or not e.get("qid"):
            return None
        return {"lat": e["lat"], "lon": e["lon"], "modern_name": e["label_tr"], "country": None,
                "precision": PRECISION.get(place["place_type"], "approximate"),
                "source": f"wikidata:{e['qid']} (" + (f"{e['rule']})" if e["rule"] == "reviewed_by_hand" else f"{e['rule']}; automatic, unreviewed)")}

    def populate(self, places: list[dict], sleep: float = 2.0) -> dict:
        """Istanbul places are matched offline against data/wikidata_istanbul.json (one bulk SPARQL
        export); only names not found there and of regional/city type use the rate-limited search API."""
        local = IstanbulIndex.load()
        stats = {"local_matched": 0, "queried": 0, "matched": 0, "lookup_errors": 0}
        seen_keys = set()
        seats: dict[str, tuple | None] = {}
        for pl in places:
            court = pl.get("_court")
            if court not in seats:
                seats[court] = court_seat_coords(court) if court else None
            k = self.key(pl["name_original"], pl["place_type"], court)
            if k in seen_keys:
                continue
            seen_keys.add(k)
            if k in self.data and not str(self.data[k].get("rule", "")).startswith("lookup_error"):
                continue
            name = base_name(pl["name_original"])
            alias = CURATED_ALIASES.get(fold(name))
            if not alias and ISTANBUL_EPITHET.match(fold(name)):
                alias = "İstanbul"
            if pl["place_type"] in ("city", "town") and fold(name) in CITY_ONLY_ALIASES:
                alias = CITY_ONLY_ALIASES[fold(name)]
            if (fold(name), court) in COURT_PINS:
                qid, lat, lon, label = COURT_PINS[(fold(name), court)]
                self.data[k] = {"name": name, "qid": qid, "label_tr": label, "lat": lat, "lon": lon,
                                "description": f"{label} (pinned by hand for this court)", "rule": "court_pin"}
                stats["local_matched"] += 1
                continue
            if alias in PINNED and (pl["place_type"] in PIN_TYPES or alias in ANY_TYPE_PINS):
                qid, lat, lon = PINNED[alias]
                self.data[k] = {"name": name, "qid": qid, "label_tr": alias, "lat": lat, "lon": lon,
                                "description": f"{alias} (pinned by hand)", "rule": "curated_alias:pinned"}
                stats["local_matched"] += 1
                continue
            if not alias and pl["place_type"] in ("village", "mahalle", "town"):
                alias = LOCAL_ALIASES.get(fold(name))
            if not alias and fold(name) in NOT_PLACES:
                self.data[k] = {"name": name, "qid": None, "rule": "not_a_place_name"}
                continue
            if fold(name) in GENERIC_NAMES:
                self.data[k] = {"name": name, "qid": None, "rule": "generic_name"}
                continue
            if fold(name) in REVIEWED_NO_MATCH and pl["place_type"] not in ("mahalle", "village"):
                self.data[k] = {"name": name, "qid": None, "rule": "reviewed_no_reliable_match"}
                continue
            if len(fold(name)) < 3:
                self.data[k] = {"name": name, "qid": None, "rule": "too_short"}
                continue
            hist = HISTORIC_ISTANBUL_TOWNS.get(fold(name))
            if local and hist and not alias:
                c, rule = local.match(hist, pl["place_type"] if pl["place_type"] in LOCAL_TYPES else "town", seats.get(court),
                                      allow_quarter=True)
                if c:
                    stats["local_matched"] += 1
                    self.data[k] = {"name": name, "qid": c["qid"], "label_tr": c["label_tr"] or hist, "lat": c["lat"],
                                    "lon": c["lon"], "description": ", ".join(c["types"][:3]), "rule": "historic_town:" + rule}
                    continue
            if local and alias:
                c, rule = local.match(alias, pl["place_type"] if pl["place_type"] in LOCAL_TYPES else "town", seats.get(court))
                if c:
                    stats["local_matched"] += 1
                    self.data[k] = {"name": name, "qid": c["qid"], "label_tr": c["label_tr"] or alias, "lat": c["lat"],
                                    "lon": c["lon"], "description": ", ".join(c["types"][:3]), "rule": "curated_alias:" + rule}
                    continue
            if pl["place_type"] in ("other", "building", "landmark", "market", "waterway") and not alias:
                if local:
                    c, rule = local.match(name, pl["place_type"], seats.get(court))
                    if c:
                        stats["local_matched"] += 1
                        self.data[k] = {"name": name, "qid": c["qid"], "label_tr": c["label_tr"] or name, "lat": c["lat"],
                                        "lon": c["lon"], "description": ", ".join(c["types"][:3]), "rule": rule}
                        continue
                self.data[k] = {"name": name, "qid": None, "rule": "generic_type_not_searched"}
                continue
            if local and not alias and pl["place_type"] in LOCAL_TYPES | {"city"}:
                c, rule = local.match(name, pl["place_type"], seats.get(court))
                if c:
                    stats["local_matched"] += 1
                    self.data[k] = {"name": name, "qid": c["qid"], "label_tr": c["label_tr"] or name, "lat": c["lat"],
                                    "lon": c["lon"], "description": ", ".join(c["types"][:3]), "rule": rule}
                    continue
                if pl["place_type"] in LOCAL_TYPES and rule != "not_in_istanbul_index":
                    self.data[k] = {"name": name, "qid": None, "rule": rule}
                    continue
                if pl["place_type"] in ("mahalle", "village"):
                    # a same-named neighbourhood or village elsewhere in the empire is not evidence
                    self.data[k] = {"name": name, "qid": None, "rule": "local_type_not_in_istanbul_index"}
                    continue
            before = wikidata_candidates.cache_info().misses
            try:
                cands = wikidata_candidates(alias or name)
            except Exception as ex:  # noqa: BLE001  (not cached as final: retried on the next run)
                self.data[k] = {"name": name, "qid": None, "rule": f"lookup_error: {ex}"[:120]}
                stats["lookup_errors"] += 1
                continue
            stats["queried"] = wikidata_candidates.cache_info().misses
            if alias:
                c, rule = choose(alias, "city", cands)
                rule = "curated_alias:" + rule
            else:
                c, rule = choose(name, pl["place_type"], cands)
            if c:
                stats["matched"] += 1
                self.data[k] = {"name": name, "qid": c["qid"], "label_tr": c["label_tr"], "lat": round(c["lat"], 5),
                                "lon": round(c["lon"], 5), "description": c["description"][:120], "rule": rule}
            else:
                self.data[k] = {"name": name, "qid": None, "rule": rule, "n_candidates": len(cands)}
            if stats["queried"] % 10 == 0 and wikidata_candidates.cache_info().misses > before:
                self.save()  # incremental: a crash keeps everything looked up so far
            if wikidata_candidates.cache_info().misses > before:
                time.sleep(sleep)
        self.save()
        return stats


MAX_LOCAL_KM = 15  # neighbourhoods / villages must lie within this distance of the court seat
SETTLEMENT_TYPES = re.compile(r"mahalle|neighbo|quarter|village|human settlement|district|municipality|island|town|city|köy|belde|hamlet|suburb|locality", re.I)
TYPE_PREF = {"mahalle": re.compile(r"mahalle|neighbo|quarter", re.I), "village": re.compile(r"village|mahalle|köy|neighbo", re.I),
             "town": re.compile(r"town|district|municipality|neighbo|mahalle", re.I),
             "kaza": re.compile(r"district|municipality", re.I), "nahiye": re.compile(r"district|municipality", re.I)}


class IstanbulIndex:
    FILE = ROOT / "data" / "wikidata_istanbul.json"

    def __init__(self, items: list[dict]):
        self.by_name: dict[str, list[dict]] = {}
        for it in items:
            for n in {x for x in [it.get("label_tr"), *it.get("aliases", [])] if x}:
                self.by_name.setdefault(fold(n), []).append(it)

    @classmethod
    def load(cls):
        if not cls.FILE.exists():
            return None
        return cls(json.loads(cls.FILE.read_text(encoding="utf-8"))["items"])

    def match(self, name: str, place_type: str, near: tuple[float, float] | None = None,
              allow_quarter: bool = False) -> tuple[dict | None, str]:
        cands = self.by_name.get(fold(name), [])
        if not cands:
            return None, "not_in_istanbul_index"
        if place_type in ("building", "landmark", "market", "waterway"):
            pool = cands
        else:
            pool = [c for c in cands if any(SETTLEMENT_TYPES.search(t) for t in c["types"])]
        uniq = {c["qid"]: c for c in pool}
        if near and place_type in ("mahalle", "village"):
            # a neighbourhood or village named in a court record is local to that court's district
            uniq = {q: c for q, c in uniq.items() if _km(near, (c["lat"], c["lon"])) <= MAX_LOCAL_KM}
            if not uniq:
                return None, "only_far_from_court"
        if len(uniq) > 1 and near:
            # same name in several parts of Istanbul: take the one clearly nearest the court's seat
            ranked = sorted(uniq.values(), key=lambda c: _km(near, (c["lat"], c["lon"])))
            d1, d2 = _km(near, (ranked[0]["lat"], ranked[0]["lon"])), _km(near, (ranked[1]["lat"], ranked[1]["lon"]))
            if d1 <= 25 and d1 * 2 <= d2:
                return ranked[0], "istanbul_index_nearest_to_court"
        if place_type in ("town", "kaza", "nahiye", "city") and not allow_quarter:
            # a town / district named in a record is not an Istanbul neighbourhood that shares its name
            uniq = {q: c for q, c in uniq.items() if not all(re.search(r"mahalle|neighbo|quarter", t, re.I) for t in c["types"])}
            if not uniq:
                return None, "not_in_istanbul_index"
        pref = TYPE_PREF.get(place_type)
        if pref and len(uniq) > 1:
            pool = [c for c in uniq.values() if any(pref.search(t) for t in c["types"])] or list(uniq.values())
            uniq = {c["qid"]: c for c in pool}
        if len(uniq) == 1:
            return next(iter(uniq.values())), "istanbul_index_unique"
        return None, "ambiguous_istanbul" if uniq else "no_settlement_in_istanbul_index"


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    import math

    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


# Seats whose modern district name is ambiguous in Wikidata (e.g. "Fatih" also names villages
# elsewhere in the province). Fatih = the historic peninsula, near Süleymaniye / Ağa Kapısı.
FIXED_SEATS = {"Fatih": (41.0145, 28.9640)}


def court_seat_coords(court_code: str) -> tuple[float, float] | None:
    from .volumes import COURT_SEAT

    seat = COURT_SEAT.get(court_code)
    if not seat:
        return None
    m = re.search(r"\(([^)]+)\)", seat)
    name = m.group(1) if m else seat
    if name in FIXED_SEATS:
        return FIXED_SEATS[name]
    ix = IstanbulIndex.load()
    c, _ = ix.match(name, "town") if ix else (None, None)
    return (c["lat"], c["lon"]) if c else None
