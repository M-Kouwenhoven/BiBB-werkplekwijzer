"""Haalt open vacatures op voor de BiBB Werkplekwijzer en schrijft ze naar vacatures.json.

Draait elke nacht via GitHub Actions (.github/workflows/vacatures.yml).
Welke organisatie waar haar vacatures vandaan haalt, staat in bronnen.json.

Bronnen:
- Werken voor Nederland, via de officiële vacature-API als WVN_USER en WVN_PASS
  als secrets zijn ingesteld, anders via de openbare organisatiepagina's.
- De vacaturesite van TNO.

Gaat een bron mis, dan blijven de vacatures van de vorige run staan (gemarkeerd
als verouderd), zodat de tool nooit ineens leeg is. Alles wat er gebeurt, komt
in vacatures-log.md, zodat je kunt zien welke bronnen werken.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
BRONNEN = ROOT / "bronnen.json"
UITVOER = ROOT / "vacatures.json"
LOG = ROOT / "vacatures-log.md"

WVN = "https://www.werkenvoornederland.nl"
MAX_DETAILS = 8          # zoveel vacaturepagina's per organisatie bekijken we in detail
MAX_TONEN = 6            # zoveel bewaren we per organisatie (de tool toont er 5)
PAUZE = 0.6              # seconden tussen verzoeken, om sites niet te belasten

sessie = requests.Session()
sessie.headers.update({
    "User-Agent": "BiBB-Werkplekwijzer/1.0 (+https://github.com/m-kouwenhoven/bibb-werkplekwijzer)",
    "Accept-Language": "nl,en;q=0.8",
})

log_regels: list[str] = []


def log(tekst: str) -> None:
    print(tekst)
    log_regels.append(tekst)


def haal(url: str) -> str:
    time.sleep(PAUZE)
    r = sessie.get(url, timeout=30)
    r.raise_for_status()
    return r.text


def slug(t: str) -> str:
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    t = t.replace("&", "en")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


MAANDEN = {m: i + 1 for i, m in enumerate(
    ["januari", "februari", "maart", "april", "mei", "juni", "juli",
     "augustus", "september", "oktober", "november", "december"])}


def nl_datum(t: str | None) -> str | None:
    if not t:
        return None
    m = re.search(r"(\d{1,2})\s+([a-z]+)\s+(\d{4})", t.lower())
    if not m or m.group(2) not in MAANDEN:
        return None
    return date(int(m.group(3)), MAANDEN[m.group(2)], int(m.group(1))).isoformat()


def regels(soup: BeautifulSoup) -> list[str]:
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return [r.strip() for r in soup.get_text("\n").split("\n") if r.strip()]


# ---------------------------------------------------------------- Werken voor Nederland

NIVEAUS = ["gepromoveerd", "universitair master", "universitair bachelor", "wo", "hbo", "mbo"]


def wvn_detail(url: str) -> dict:
    """Leest één vacaturepagina op werkenvoornederland.nl."""
    soup = BeautifulSoup(haal(url), "html.parser")
    h1 = soup.find("h1")
    titel = h1.get_text(" ", strip=True) if h1 else None
    if not titel:
        og = soup.find("meta", property="og:title")
        titel = (og.get("content", "") if og else "").replace("De Rijksoverheid zoekt:", "").strip()
    tekst = regels(soup)
    alles = "\n".join(tekst)

    plaats = None
    for i, r in enumerate(tekst):
        if r.lower() in ("route", "- route", "-  route") and i > 0:
            vorige = tekst[i - 1].strip(" -")
            plaats = vorige or (tekst[i - 2] if i > 1 else None)
            break
    niveau = None
    for r in tekst[:80]:
        delen = [d.strip().lower() for d in r.split(",")]
        if delen and all(d in NIVEAUS for d in delen):
            niveau = r.lower()
            break
    schaal = re.search(r"[Ss]chaal (\d{1,2})", alles)
    sluit = re.search(r"Solliciteer voor ([^\n]+)", alles)
    geplaatst = re.search(r"Plaatsingsdatum:?\s*([^\n,]+)", alles)

    meta = " · ".join(x for x in [plaats, niveau, f"schaal {schaal.group(1)}" if schaal else None] if x)
    if "stage" in (titel or "").lower():
        meta = (meta + " · stage") if meta else "stage"
    return {
        "t": titel or url,
        "url": url,
        "meta": meta,
        "sluit": nl_datum(sluit.group(1)) if sluit else None,
        "geplaatst": nl_datum(geplaatst.group(1)) if geplaatst else None,
    }


_wvn_paginas: dict[str, str] | None = None


def wvn_organisatiepaginas() -> dict[str, str]:
    """Zoekt alle organisatiepagina's op werkenvoornederland.nl op (laatste stuk van de link -> link)."""
    global _wvn_paginas
    if _wvn_paginas is not None:
        return _wvn_paginas
    gevonden: dict[str, str] = {}
    te_doen = [f"{WVN}/sitemap.xml"]
    gezien = set()
    while te_doen and len(gezien) < 40:
        u = te_doen.pop(0)
        if u in gezien:
            continue
        gezien.add(u)
        try:
            xml = haal(u)
        except Exception as e:  # noqa: BLE001
            log(f"- Sitemap {u} niet bereikbaar: {e}")
            continue
        for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml):
            if loc.endswith(".xml") or "sitemap" in loc.split("/")[-1]:
                te_doen.append(loc)
            elif "/organisaties/" in loc:
                pad = urlparse(loc).path.rstrip("/")
                delen = pad.split("/")
                # alleen /organisaties/x en /organisaties/x/y, geen artikelen dieper
                if 3 <= len(delen) <= 4:
                    gevonden.setdefault(delen[-1], loc)
    if not gevonden:
        # terugvaloptie: de overzichtspagina met organisaties
        try:
            soup = BeautifulSoup(haal(f"{WVN}/organisaties"), "html.parser")
            for a in soup.find_all("a", href=True):
                pad = urlparse(urljoin(WVN, a["href"])).path.rstrip("/")
                delen = pad.split("/")
                if pad.startswith("/organisaties/") and 3 <= len(delen) <= 4:
                    gevonden.setdefault(delen[-1], urljoin(WVN, pad))
        except Exception as e:  # noqa: BLE001
            log(f"- Overzicht van organisaties niet bereikbaar: {e}")
    log(f"- Werken voor Nederland: {len(gevonden)} organisatiepagina's gevonden.")
    _wvn_paginas = gevonden
    return gevonden


def wvn_pagina(naam_of_namen: str) -> str | None:
    paginas = wvn_organisatiepaginas()
    for naam in naam_of_namen.split("|"):
        s = slug(naam)
        if s in paginas:
            return paginas[s]
    return None


def wvn_via_pagina(org_url: str) -> dict:
    soup = BeautifulSoup(haal(org_url), "html.parser")
    links: list[str] = []
    for a in soup.find_all("a", href=True):
        u = urljoin(WVN, a["href"]).split("?")[0].split("#")[0]
        if re.search(r"/vacatures/[a-z0-9-]+-\d{4}-\d{3,5}$", u, re.I) and u not in links:
            links.append(u)
    lijst = []
    for u in links[:MAX_DETAILS]:
        try:
            lijst.append(wvn_detail(u))
        except Exception as e:  # noqa: BLE001
            log(f"  - Vacature {u} niet te lezen: {e}")
    lijst = actueel(lijst)
    lijst.sort(key=lambda v: v.get("geplaatst") or "", reverse=True)
    # De organisatiepagina toont mogelijk niet alles; bij veel vacatures weten we het totaal niet zeker.
    totaal = len(links) if len(links) < 12 else None
    return {"totaal": totaal, "alle": org_url, "lijst": lijst[:MAX_TONEN]}


# ---------------------------------------------------------------- Werken voor Nederland: API

class WvnApi:
    """Officiële CSO Vacature-API. Wordt alleen gebruikt als WVN_USER en WVN_PASS bestaan."""

    BASIS = "https://api.cso20.net/v1/JobAPI/"

    def __init__(self, gebruiker: str, wachtwoord: str):
        self.sleutel = self._roep("getApiKey", {"username": gebruiker, "password": wachtwoord})
        self.organisaties = {
            slug(o.get("name", "")): o for o in self._roep("getOrganisations", {"apiKey": self.sleutel}) or []
        }
        log(f"- Vacature-API: ingelogd, {len(self.organisaties)} organisaties bekend.")

    def _roep(self, methode: str, body: dict):
        r = sessie.post(self.BASIS + methode + ".json", json=body, timeout=60)
        if r.status_code != 200:
            raise RuntimeError(f"{methode}: HTTP {r.status_code} {r.text[:200]}")
        return r.json().get("result")

    def vacatures(self, naam_of_namen: str, alle_url: str | None) -> dict | None:
        org = None
        for naam in naam_of_namen.split("|"):
            org = self.organisaties.get(slug(naam))
            if org:
                break
        if not org:
            return None
        filt = {"__type__": "RemoteJobFilter", "organisations": [org["code"]],
                "filterMetadata": {"__type__": "FilterMetadata", "maxRows": MAX_TONEN, "startRow": 0,
                                   "orderBy": [{"orderBy": "publication.publicationSets.datePublished",
                                                "descending": True}]}}
        velden = {"__type__": "RemoteJobFieldSelection", "jobContent": True, "publication": True,
                  "features": True}
        # De documentatie gebruikt twee namen voor dezelfde parameters; we proberen beide.
        try:
            banen = self._roep("getJobs", {"apiKey": self.sleutel, "remoteJobFilter": filt,
                                           "remoteJobFieldSelection": velden})
        except RuntimeError:
            banen = self._roep("getJobs", {"apiKey": self.sleutel, "filter": filt, "fieldSelection": velden})
        try:
            totaal = self._roep("getJobCount", {"apiKey": self.sleutel, "remoteJobFilter": filt})
        except RuntimeError:
            totaal = None
        lijst = []
        for b in banen or []:
            inhoud = b.get("jobContent") or b.get("content") or {}
            titel = inhoud.get("name") or "Vacature"
            plaats = ((inhoud.get("locationData") or {}).get("city")) or ""
            sluit = None
            for p in ((b.get("publication") or {}).get("publicationSets") or []):
                if p.get("dateEnd"):
                    sluit = datetime.fromtimestamp(p["dateEnd"] / 1000, timezone.utc).date().isoformat()
            lijst.append({
                "t": titel,
                "url": f"{WVN}/vacatures/{slug(titel)}-{b.get('code', '')}" if not alle_url else alle_url,
                "meta": plaats,
                "sluit": sluit,
            })
        return {"totaal": totaal, "alle": alle_url or f"{WVN}/vacatures", "lijst": actueel(lijst)}


# ---------------------------------------------------------------- TNO

TNO = "https://www.tno.nl"
TNO_START = [f"{TNO}/nl/werken-bij-tno/vacatures/", f"{TNO}/en/careers/"]
TNO_VAC = re.compile(r"/(?:nl/werken-bij-tno/vacatures|en/careers/vacancies)/(\d{4})/(\d{2})/([a-z0-9-]+)/?$", re.I)


def tno() -> dict:
    vacs: dict[str, tuple[str, str]] = {}   # sleutel jjjj/mm/slug -> (url, sorteer)
    paginas = list(TNO_START)
    gezien = set()
    while paginas and len(gezien) < 30:
        p = paginas.pop(0)
        if p in gezien:
            continue
        gezien.add(p)
        try:
            soup = BeautifulSoup(haal(p), "html.parser")
        except Exception as e:  # noqa: BLE001
            log(f"  - TNO-pagina {p} niet bereikbaar: {e}")
            continue
        for a in soup.find_all("a", href=True):
            u = urljoin(TNO, a["href"]).split("?")[0].split("#")[0]
            m = TNO_VAC.search(urlparse(u).path)
            if m:
                sleutel = f"{m.group(1)}/{m.group(2)}/{m.group(3)}"
                # liever de Nederlandse link
                if sleutel not in vacs or "/nl/" in u:
                    vacs[sleutel] = (u, f"{m.group(1)}{m.group(2)}")
            elif urlparse(u).netloc.endswith("tno.nl"):
                pad = urlparse(u).path
                # vakgebiedpagina's met vacaturelijsten, één niveau diep
                if (re.match(r"^/en/careers/[a-z0-9-]+/?$", pad) or re.match(r"^/nl/werken-bij-tno/[a-z0-9-]+/?$", pad)) \
                        and p in TNO_START and u not in gezien:
                    paginas.append(u)
    log(f"  - TNO: {len(vacs)} vacatures gevonden op {len(gezien)} pagina's.")
    nieuwste = sorted(vacs.values(), key=lambda x: x[1], reverse=True)[:MAX_DETAILS]
    lijst = []
    for u, _ in nieuwste:
        try:
            soup = BeautifulSoup(haal(u), "html.parser")
            h1 = soup.find("h1")
            tekst = "\n".join(regels(soup))
            loc = re.search(r"(?:Locatie|werklocatie|Location):\*?\*?\s*\n?\s*([^\n]+)", tekst, re.I)
            niv = re.search(r"Opleidingsniveau:\*?\*?\s*\n?\s*([^\n]+)", tekst, re.I)
            meta = " · ".join(x.strip() for x in [loc.group(1) if loc else "", niv.group(1).lower() if niv else ""] if x)
            titel = h1.get_text(" ", strip=True) if h1 else u.rstrip("/").split("/")[-1].replace("-", " ")
            if "intern" in titel.lower() or "stage" in titel.lower():
                meta = (meta + " · stage") if meta else "stage"
            lijst.append({"t": titel, "url": u, "meta": meta})
        except Exception as e:  # noqa: BLE001
            log(f"  - TNO-vacature {u} niet te lezen: {e}")
    return {"totaal": len(vacs) or None, "alle": f"{TNO}/nl/werken-bij-tno/vacatures/", "lijst": lijst[:MAX_TONEN]}


# ---------------------------------------------------------------- algemeen

def actueel(lijst: list[dict]) -> list[dict]:
    vandaag = date.today().isoformat()
    return [v for v in lijst if not v.get("sluit") or v["sluit"] >= vandaag]


def main() -> int:
    bronnen = json.loads(BRONNEN.read_text(encoding="utf-8"))["organisaties"]
    oud = {}
    if UITVOER.exists():
        try:
            oud = json.loads(UITVOER.read_text(encoding="utf-8")).get("organisaties", {})
        except json.JSONDecodeError:
            pass

    api = None
    if os.environ.get("WVN_USER") and os.environ.get("WVN_PASS"):
        try:
            api = WvnApi(os.environ["WVN_USER"], os.environ["WVN_PASS"])
        except Exception as e:  # noqa: BLE001
            log(f"- Vacature-API werkt niet, terug naar de openbare pagina's: {e}")
    else:
        log("- Geen inloggegevens voor de vacature-API; we gebruiken de openbare pagina's.")

    nu = datetime.now(timezone.utc).isoformat(timespec="minutes")
    resultaat: dict[str, dict] = {}
    gelukt = mislukt = 0
    for naam, bron in bronnen.items():
        try:
            data = None
            if bron.get("tno"):
                data = tno()
                data["bron"] = "tno.nl"
            elif bron.get("wvn") or bron.get("wvn_url"):
                url = bron.get("wvn_url") or wvn_pagina(bron["wvn"])
                if api and bron.get("wvn"):
                    data = api.vacatures(bron["wvn"], url)
                    if data:
                        data["bron"] = "vacature-API"
                if not data:
                    if not url:
                        raise LookupError(f"geen pagina gevonden op werkenvoornederland.nl voor '{bron['wvn']}'")
                    data = wvn_via_pagina(url)
                    data["bron"] = "werkenvoornederland.nl"
            if data is None:
                continue
            data["opgehaald"] = nu
            resultaat[naam] = data
            gelukt += 1
            log(f"- OK  {naam}: {len(data['lijst'])} getoond, totaal {data['totaal'] if data['totaal'] is not None else 'onbekend'} ({data['bron']})")
        except Exception as e:  # noqa: BLE001
            mislukt += 1
            if naam in oud:
                resultaat[naam] = dict(oud[naam], verouderd=True)
                log(f"- MIS {naam}: {e}. Vorige gegevens blijven staan.")
            else:
                log(f"- MIS {naam}: {e}")

    UITVOER.write_text(json.dumps({"bijgewerkt": nu, "organisaties": resultaat}, ensure_ascii=False, indent=1),
                       encoding="utf-8")
    LOG.write_text(
        f"# Log vacatures ophalen\n\nLaatste run: {nu} (UTC)  \nGelukt: {gelukt}, mislukt: {mislukt}\n\n"
        + "\n".join(log_regels) + "\n",
        encoding="utf-8")
    print(f"Klaar: {gelukt} gelukt, {mislukt} mislukt.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
