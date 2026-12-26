"""Put English glosses left in the Turkish text into Turkish: 'ikrâr (formal admission)' -> 'ikrâr (resmî kabul beyanı)'.

The model takes these from the English terminology list in the prompt. Only a gloss in parentheses that is exactly one of the
phrases below is replaced, in translation_tr and event descriptions in Turkish. No API calls. Idempotent.
Usage: python scripts/curate_glosses.py <volume_id>[,<volume_id> ...]
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "work" / "extractions" / os.environ.get("LEDGER_MODEL", "hy4-flash")
IKRAR = "resmî kabul beyanı"
GLOSS = {
    "formal admission": IKRAR, "formal acknowledgement": IKRAR, "formal acknowledgment": IKRAR, "acknowledgement": IKRAR,
    "acknowledgement, formal admission": IKRAR, "court acknowledgement": IKRAR, "formal kabul": IKRAR, "formal ikrar": IKRAR,
    "ikrar; formal admission": IKRAR, "formal admission / ikrar": IKRAR, "ikrar [formal admission]": IKRAR,
    "ikrar [acknowledgement]": IKRAR, "court deed? no: acknowledgement": IKRAR, "court deed? no: ikrar, formal admission": IKRAR,
    "court deed": "mahkeme belgesi", "court-issued deed": "mahkeme belgesi", "court deed claim": "mahkeme belgesi",
    "definitive sale": "kesin satış", "sale, definitive sale": "kesin satış", "sale": "satış",
    "sale with right of redemption": "geri alım haklı satış",
    "claim": "dava, iddia", "claim, lawsuit": "dava, iddia", "claim, lawsuit / dava": "dava, iddia", "court claim": "dava, iddia",
    "imperial order": "padişah emri", "imperial decree": "padişah fermanı", "ferman, imperial order": "padişah emri",
    "ferman [imperial order]": "padişah emri", "court order": "mahkeme emri", "order by the court": "mahkeme emri",
    "court order to comply": "mahkemenin uyarı ve emri", "admonition/order by the court to comply": "mahkemenin uyarı ve emri",
    "sharia court session": "şer‘î mahkeme oturumu", "solemn sharia court session": "şer‘î mahkeme oturumu",
    "noble sharia court session": "şer‘î mahkeme oturumu", "court session": "mahkeme oturumu",
    "testamentary guardian": "vasiyetle atanan vasi", "testamentary guardians": "vasiyetle atanan vasiler", "guardian": "vasi",
    "guardianship": "vasilik", "proof by witnesses": "şahitle ispat", "witness proof": "şahitle ispat",
    "beyyine [proof by witnesses]": "şahitle ispat", "legal agent": "vekil", "legal agent, proxy": "vekil", "agent, temsilci": "vekil",
    "estate": "miras kalan mallar", "estate of a deceased person; probate inventory": "ölenin malları ve dökümü",
    "double-rent lease": "çift kiralı vakıf kirası", "double-rent lease of waqf property": "çift kiralı vakıf kirası",
    "witnesses present at the session": "oturumda hazır bulunan şahitler", "witnesses present": "hazır bulunan şahitler",
    "attestation witnesses": "oturumda hazır bulunan şahitler", "witness vetting": "şahitlerin güvenilirliğinin araştırılması",
    "vetting of witnesses' probity": "şahitlerin güvenilirliğinin araştırılması", "tax farm": "vergi iltizamı",
    "tax-farm": "vergi iltizamı", "tax farming": "vergi iltizamı", "tax-farmed customs revenue unit": "iltizama verilen gümrük geliri",
    "surety": "kefil", "female slave": "kadın köle", "amicable settlement": "sulh, uzlaşma", "waqf administrator": "vakıf yöneticisi",
    "waqf administration": "vakıf yönetimi", "dower": "mehir", "deferred dower": "ertelenmiş mehir", "mehir [dower]": "mehir",
    "loan": "borç", "loan/debt": "borç", "debt transfer/assignment": "borcun havalesi", "pious endowment": "hayır vakfı",
    "endowment deed": "vakfiye", "silver asper": "gümüş para", "freehold property": "mülk", "deputy judge": "kadı vekili",
    "on-site inspection by a court officer": "mahkeme görevlisinin yerinde incelemesi", "market-rent equivalent": "emsal kira",
    "court summoner/bailiff": "mahkeme mübaşiri", "poll tax": "cizye", "lease": "kira",
}
RX = re.compile(r"\((" + "|".join(re.escape(g) for g in sorted(GLOSS, key=len, reverse=True)) + r")\)")


def main(vols):
    n = 0
    for v in sorted(vols):
        for f in sorted(D.glob(f"{v}-*.json")):
            text = f.read_text(encoding="utf-8")
            if not RX.search(text):
                continue
            d = json.loads(text)
            x, k = d.get("extraction"), 0
            if not x:
                continue
            for o, key in [(x, "translation_tr")] + [(e, "description_tr") for e in x["events"]]:
                if o.get(key):
                    o[key], m = RX.subn(lambda m: f"({GLOSS[m[1]]})", o[key])
                    k += m
            if k:
                n += 1
                f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    print(n, "records with English glosses in the Turkish text")


if __name__ == "__main__":
    main({v for a in sys.argv[1:] for v in a.split(",")})
