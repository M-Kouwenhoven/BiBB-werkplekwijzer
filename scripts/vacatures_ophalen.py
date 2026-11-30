"""Haalt open vacatures op voor de BiBB Werkplekwijzer en schrijft ze naar vacatures.json.

Draait elke nacht via GitHub Actions (.github/workflows/vacatures.yml).
Welke organisatie waar haar vacatures vandaan haalt, staat in bronnen.json.

Bronnen:
- Werken voor Nederland, via de officiële vacature-API als WVN_USER en WVN_PASS
  als secrets zijn ingesteld, anders via de openbare zoekresultaten van de site.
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
MAX_DETAILS = 8          # zoveel TNO-vacaturepagina's bekijken we in detail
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
    for poging in range(3):
        time.sleep(PAUZE * (1 + 8 * poging))
        r = sessie.get(url, timeout=30)
        if r.status_code in (429, 503) and poging < 2:
            continue
        r.raise_for_status()
        return r.text
    return ""


_browser = None


def haal_browser(url: str) -> str:
    """Opent een pagina in een echte (onzichtbare) browser, voor sites die hun lijst met JavaScript opbouwen."""
    global _browser
    if _browser is None:
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        _browser = (pw, pw.chromium.launch())
    ctx = _browser[1].new_context(user_agent=sessie.headers["User-Agent"], locale="nl-NL")
    pg = ctx.new_page()
    try:
        pg.goto(url, timeout=60000, wait_until="networkidle")
        pg.wait_for_timeout(2500)
        return pg.content()
    finally:
        ctx.close()


def sluit_browser() -> None:
    if _browser:
        _browser[1].close()
        _browser[0].stop()


def titel_uit_link(u: str) -> str:
    delen = [d for d in urlparse(u).path.split("/") if "-" in d and not re.fullmatch(r"[\d-]+", d)]
    if not delen:
        return ""
    t = max(delen, key=len).replace("-", " ")
    return t[:1].upper() + t[1:]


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

PER_PAGINA = 20          # zoveel resultaten geeft werkenvoornederland.nl per pagina
_wvn: dict | None = None


def wvn_basis() -> dict:
    """Leest eenmalig de zoekpagina: de code per werkgever en de link naar de resultatenlijst."""
    global _wvn
    if _wvn is not None:
        return _wvn
    html = haal(f"{WVN}/vacatures")
    soup = BeautifulSoup(html, "html.parser")
    codes: dict[str, str] = {}
    for inp in soup.find_all("input", id=re.compile(r"^werkgever_")):
        lab = soup.find("label", attrs={"for": inp["id"]})
        if lab:
            codes[slug(lab.get_text(" ", strip=True))] = inp["id"].split("_", 1)[1]
    # De resultaten worden los geladen via een "component-rendering"-adres; daar staat een verwijzing (ref) in.
    refs = re.findall(r"_hn:type=component-rendering&(?:amp;)?_hn:ref=([\w]+)", html)
    if not codes or not refs:
        raise RuntimeError("zoekpagina van werkenvoornederland.nl heeft een onbekende opbouw")
    _wvn = {"codes": codes, "ref": refs[0]}
    log(f"- Werken voor Nederland: {len(codes)} werkgevers gevonden.")
    return _wvn


def wvn_code(namen: str) -> list[str]:
    """Zet 'Naam A|Naam B' (alternatieven) en 'Naam A+Naam B' (samenvoegen) om in werkgevercodes."""
    codes = wvn_basis()["codes"]
    gevonden = []
    for deel in namen.split("+"):
        for alternatief in deel.split("|"):
            c = codes.get(slug(alternatief))
            if c:
                gevonden.append(c)
                break
    return gevonden


def wvn_lees(html: str) -> tuple[list[dict], int | None]:
    soup = BeautifulSoup(html, "html.parser")
    totaal = None
    m = re.search(r"(\d+)\s*(?:<[^>]+>\s*)*zoekresulta(?:ten|at)", html)
    if m:
        totaal = int(m.group(1))
    lijst = []
    for sec in soup.select("section.vacancy"):
        a = sec.select_one(".vacancy__title a")
        if not a:
            continue

        def veld(titel: str) -> str | None:
            ico = sec.find(attrs={"title": titel})
            if not ico:
                return None
            waarde = ico.find_next(class_=re.compile("job-short-info__value"))
            return " ".join(waarde.get_text(" ", strip=True).split()) if waarde else None

        salaris = veld("Salaris") or ""
        schaal = re.search(r"[Ss]chaal (\d{1,2})", salaris)
        sluit = sec.select_one(".vacancy-publication-end")
        geplaatst = sec.select_one(".job-short-info__top")
        soort = (sec.select_one(".vacancy-type").get_text(strip=True) if sec.select_one(".vacancy-type") else "Vacature")
        werkgever = sec.select_one(".vacancy__employer")
        niveau = (veld("Niveau") or "").lower()
        plaats = (veld("Locatie") or "").lstrip("= ").strip()
        plaats = {"'s-Gravenhage": "Den Haag", "Woonplaats": "standplaats in overleg"}.get(plaats, plaats)
        meta = [plaats or None, niveau or None, f"schaal {schaal.group(1)}" if schaal else None]
        if soort.lower() != "vacature":
            meta.append(soort.lower())
        lijst.append({
            "t": a.get_text(" ", strip=True),
            "url": urljoin(WVN, a["href"]),
            "meta": " · ".join(x for x in meta if x),
            "sluit": nl_datum(sluit.get_text(" ", strip=True)) if sluit else None,
            "geplaatst": nl_datum(geplaatst.get_text(" ", strip=True)) if geplaatst else None,
            "werkgever": werkgever.get_text(" ", strip=True) if werkgever else "",
            "tekst": (sec.select_one(".vacancy__description").get_text(" ", strip=True)
                      if sec.select_one(".vacancy__description") else ""),
        })
    if totaal is None and len(lijst) < PER_PAGINA:
        totaal = len(lijst)   # alles past op één pagina, dus dit is het totaal
    return lijst, totaal


def wvn(namen: str, alleen: str | None = None) -> dict:
    codes = wvn_code(namen)
    if not codes:
        raise LookupError(f"'{namen}' staat niet in de werkgeverslijst van werkenvoornederland.nl")
    basis = wvn_basis()
    code = ",".join(codes)
    adres = f"{WVN}/vacatures?_hn:type=component-rendering&_hn:ref={basis['ref']}&werkgever={code}"
    lijst, totaal = wvn_lees(haal(adres))
    if alleen:
        # Alleen vacatures van een bepaald onderdeel: alle pagina's doorlopen en filteren.
        patroon = re.compile(alleen, re.I)
        paginas = min(8, -(-(totaal or 0) // PER_PAGINA))
        for p in range(2, paginas + 1):
            meer, _ = wvn_lees(haal(f"{adres}&pagina={p}"))
            lijst += meer
        lijst = [v for v in lijst if patroon.search(v["werkgever"])]
        totaal = len(lijst) if paginas < 8 else None
    lijst = actueel(lijst)
    lijst.sort(key=lambda v: v.get("geplaatst") or "", reverse=True)
    for v in lijst:
        v.pop("werkgever", None)
        v.pop("tekst", None)
    return {"totaal": totaal, "alle": f"{WVN}/vacatures?werkgever={code}", "lijst": lijst[:MAX_TONEN]}


def wvn_zoek(term: str, alleen: str) -> dict:
    """Zoekt op een trefwoord, voor organisaties die onder een ministerie werven (zoals adviesraden)."""
    from urllib.parse import quote
    basis = wvn_basis()
    adres = f"{WVN}/vacatures?_hn:type=component-rendering&_hn:ref={basis['ref']}&term={quote(term)}"
    lijst, totaal = wvn_lees(haal(adres))
    for p in range(2, min(4, -(-(totaal or 0) // PER_PAGINA)) + 1):
        meer, _ = wvn_lees(haal(f"{adres}&pagina={p}"))
        lijst += meer
    patroon = re.compile(alleen, re.I)
    lijst = [v for v in lijst if patroon.search(" ".join([v["t"], v["werkgever"], v["tekst"]]))]
    lijst = actueel(lijst)
    lijst.sort(key=lambda v: v.get("geplaatst") or "", reverse=True)
    for v in lijst:
        v.pop("werkgever", None)
        v.pop("tekst", None)
    return {"totaal": len(lijst), "alle": f"{WVN}/vacatures?term={quote(term)}", "lijst": lijst[:MAX_TONEN]}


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


# ---------------------------------------------------------------- vacaturesystemen met een open lijst

def smartrecruiters(bedrijf: str, alleen: str | None = None, taal: str | None = "en") -> dict:
    """SmartRecruiters heeft een openbare lijst met vacatures per bedrijf."""
    time.sleep(PAUZE)
    r = sessie.get(f"https://api.smartrecruiters.com/v1/companies/{bedrijf}/postings", params={"limit": 100}, timeout=30)
    r.raise_for_status()
    items = r.json().get("content", [])
    if taal:
        items = [i for i in items if (i.get("language") or {}).get("code", taal).startswith(taal)]
    if taal == "en":
        # Sommige organisaties plaatsen elke vacature ook in het Frans; die laten we weg.
        frans = re.compile(r"[éèàçâ·’]|\b(?:de la|des|du|chef|chargé|analystes?|économiste|coordinat\w*|conseill\w*)\b", re.I)
        items = [i for i in items if not frans.search(i.get("name", ""))]
    if alleen:
        pat = re.compile(alleen, re.I)
        items = [i for i in items if pat.search(i.get("name", "") + " " + json.dumps(i.get("department") or {}))]
    items.sort(key=lambda i: i.get("releasedDate") or "", reverse=True)
    lijst = [{
        "t": i.get("name", "Vacature"),
        "url": f"https://jobs.smartrecruiters.com/{bedrijf}/{i.get('id')}",
        "meta": ", ".join(x for x in [(i.get("location") or {}).get("city"), (i.get("location") or {}).get("country", "").upper()] if x),
    } for i in items]
    return {"totaal": len(items), "alle": f"https://careers.smartrecruiters.com/{bedrijf}", "lijst": lijst[:MAX_TONEN]}


def recruitee(bedrijf: str) -> dict:
    """Recruitee heeft een openbare lijst met vacatures per bedrijf."""
    time.sleep(PAUZE)
    r = sessie.get(f"https://{bedrijf}.recruitee.com/api/offers/", timeout=30)
    r.raise_for_status()
    items = [o for o in r.json().get("offers", []) if o.get("status", "published") == "published"]
    items.sort(key=lambda o: o.get("published_at") or "", reverse=True)
    lijst = [{
        "t": o.get("title", "Vacature"),
        "url": o.get("careers_url") or f"https://{bedrijf}.recruitee.com/o/{o.get('slug')}",
        "meta": " · ".join(x for x in [o.get("city"), (o.get("education_code") or "").replace("_", " ") or None] if x),
    } for o in items]
    return {"totaal": len(items), "alle": f"https://{bedrijf}.recruitee.com/", "lijst": lijst[:MAX_TONEN]}


def oracle(host: str, site: str) -> dict:
    """Oracle Recruiting Cloud heeft een openbare lijst met vacatures per site."""
    time.sleep(PAUZE)
    url = (f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true"
           f"&expand=requisitionList&finder=findReqs;siteNumber={site},limit=25,sortBy=POSTING_DATES_DESC")
    r = sessie.get(url, timeout=30)
    r.raise_for_status()
    item = (r.json().get("items") or [{}])[0]
    reqs = item.get("requisitionList") or []
    lijst = [{
        "t": q.get("Title", "Vacature"),
        "url": f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{q.get('Id')}",
        "meta": q.get("PrimaryLocation") or "",
    } for q in reqs]
    return {"totaal": item.get("TotalJobsCount", len(reqs)), "alle": f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/jobs",
            "lijst": lijst[:MAX_TONEN]}


def gasunie() -> dict:
    """werkenbijgasunie.nl heeft een openbare lijst met vacatures."""
    time.sleep(PAUZE)
    r = sessie.get("https://www.werkenbijgasunie.nl/api/vacancy/?sort=created&sortDir=DESC", timeout=30)
    r.raise_for_status()
    items = r.json().get("vacancies", [])
    lijst = []
    for v in items:
        opl = [o.get("value") for o in v.get("option_values", []) if (o.get("option") or {}).get("slug") == "opleiding"]
        lijst.append({"t": v.get("title", "Vacature"),
                      "url": f"https://www.werkenbijgasunie.nl/vacature/{v.get('id')}/{v.get('slug', '')}",
                      "meta": " · ".join(x for x in [v.get("city"), ", ".join(opl) or None] if x)})
    return {"totaal": len(items), "alle": "https://www.werkenbijgasunie.nl/vacatures", "lijst": lijst[:MAX_TONEN]}


# ---------------------------------------------------------------- algemene lezer voor vacaturepagina's

def jobposting(soup: BeautifulSoup) -> dict:
    """Leest schema.org JobPosting-gegevens uit een vacaturepagina, als die er zijn."""
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        for d in (data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []):
            if isinstance(d, dict) and d.get("@type") == "JobPosting":
                return d
    return {}


_detail_cache: dict[str, str] = {}
_pagina_cache: dict[tuple, str] = {}


def lijst_bron(cfg: dict) -> dict:
    """Verzamelt vacaturelinks van een of meer overzichtspagina's en leest de nieuwste in detail.

    cfg: start (lijst van adressen), link (patroon voor vacaturelinks), niet (patroon om links over te slaan),
         volg (patroon voor links naar volgende pagina's), totaal (patroon waarvan groep 1 het totaal is),
         alle (adres voor 'Bekijk alle'), query (true = vraagteken-deel van links bewaren)
    """
    link = re.compile(cfg["link"], re.I)
    niet = re.compile(cfg["niet"], re.I) if cfg.get("niet") else None
    volg = re.compile(cfg["volg"], re.I) if cfg.get("volg") else None
    te_doen = list(cfg["start"])
    gezien: set[str] = set()
    links: dict[str, str] = {}
    totaal = None
    while te_doen and len(gezien) < cfg.get("max_paginas", 6):
        u = te_doen.pop(0)
        if u in gezien:
            continue
        gezien.add(u)
        try:
            sleutel = (u, bool(cfg.get("browser")))
            if sleutel not in _pagina_cache:   # meerdere organisaties kunnen dezelfde lijst gebruiken
                _pagina_cache[sleutel] = haal_browser(u) if cfg.get("browser") else haal(u)
            html = _pagina_cache[sleutel]
        except Exception as e:  # noqa: BLE001
            log(f"  - Pagina {u} niet bereikbaar: {e}")
            continue
        if cfg.get("totaal") and totaal is None:
            m = re.search(cfg["totaal"], html, re.I)
            if m:
                totaal = int(m.group(1).replace(".", ""))
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.find_all("a", href=True):
            vol = urljoin(u, a["href"]).split("#")[0]
            if not vol.startswith("http") or re.search(r"open-sollicitatie|open-application|talent-?pool", vol, re.I):
                continue
            if not cfg.get("query"):
                vol = vol.split("?")[0]
            if link.search(vol) and not (niet and niet.search(vol)):
                tekst = " ".join(a.get_text(" ", strip=True).split())
                if vol not in links or (not links[vol] and tekst):
                    links[vol] = tekst
            elif volg and volg.search(vol) and vol not in gezien:
                te_doen.append(vol)
    filt = re.compile(cfg["detail_filter"], re.I) if cfg.get("detail_filter") else None
    if filt:
        # Alleen vacatures waarvan de detailpagina op het patroon lijkt (bijv. de naam van de instelling).
        gefilterd = {}
        for u, tekst in list(links.items())[: cfg.get("max_details", 120)]:
            html = _detail_cache.get(u)
            if html is None:
                try:
                    html = haal(u)
                except Exception:  # noqa: BLE001
                    html = ""
                _detail_cache[u] = html
            if filt.search(BeautifulSoup(html, "html.parser").get_text(" ")):
                gefilterd[u] = tekst
        links = gefilterd
    lijst = []
    for u, tekst in list(links.items())[:MAX_TONEN]:
        titel, meta, sluit = tekst, "", None
        try:
            html = _detail_cache.get(u)
            if html is None:
                html = _detail_cache[u] = haal(u)
            soup = BeautifulSoup(html, "html.parser")
            jp = jobposting(soup)
            h1 = soup.find("h1")
            titel = (jp.get("title") or (h1.get_text(" ", strip=True) if h1 else "") or tekst).strip()
            plaats = jp.get("jobLocation")
            plaats = plaats[0] if isinstance(plaats, list) and plaats else plaats
            if isinstance(plaats, dict):
                meta = ((plaats.get("address") or {}) if isinstance(plaats.get("address"), dict) else {}).get("addressLocality", "")
            if jp.get("validThrough"):
                sluit = str(jp["validThrough"])[:10]
        except Exception as e:  # noqa: BLE001
            log(f"  - Vacature {u} niet te lezen: {e}")
        titel = titel or titel_uit_link(u)
        if not titel:
            continue
        if re.search(r"\b(stage|internship|traineeship|trainee)\b", titel, re.I):
            meta = (meta + " · stage") if meta else "stage"
        titel = re.sub(r"^(vacature|vacancy)\s*[:\-–]\s*", "", " ".join(titel.split()), flags=re.I)
        lijst.append({"t": titel[:140], "url": u, "meta": meta, "sluit": sluit})
    if cfg.get("geen_totaal") or (cfg.get("totaal") and totaal is None):
        totaal = None   # geen betrouwbaar totaal: dan tonen we geen aantal
    elif totaal is None:
        totaal = len(links)
    return {"totaal": totaal, "alle": cfg.get("alle") or cfg["start"][0],
            "lijst": actueel(lijst)}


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
        log("- Geen inloggegevens voor de vacature-API; we gebruiken de openbare zoekresultaten.")

    nu = datetime.now(timezone.utc).isoformat(timespec="minutes")
    resultaat: dict[str, dict] = {}
    gelukt = mislukt = 0
    for naam, bron in bronnen.items():
        try:
            data = None
            if bron.get("tno"):
                data = tno()
                data["bron"] = "tno.nl"
            elif bron.get("smartrecruiters"):
                data = smartrecruiters(bron["smartrecruiters"], bron.get("alleen"))
                data["bron"] = "smartrecruiters"
            elif bron.get("recruitee"):
                data = recruitee(bron["recruitee"])
                data["bron"] = "recruitee"
            elif bron.get("gasunie"):
                data = gasunie()
                data["bron"] = "werkenbijgasunie.nl"
            elif bron.get("oracle"):
                data = oracle(bron["oracle"], bron.get("site", "CX_1"))
                data["bron"] = "oracle"
            elif bron.get("lijst"):
                data = lijst_bron(bron["lijst"])
                data["bron"] = urlparse(bron["lijst"]["start"][0]).netloc
            elif bron.get("wvn_zoek"):
                data = wvn_zoek(bron["wvn_zoek"], bron.get("alleen") or re.escape(bron["wvn_zoek"]))
                data["bron"] = "werkenvoornederland.nl (zoeken)"
            elif bron.get("wvn"):
                if api and not bron.get("alleen"):
                    data = api.vacatures(bron["wvn"], None)
                    if data:
                        data["bron"] = "vacature-API"
                if not data:
                    data = wvn(bron["wvn"], bron.get("alleen"))
                    data["bron"] = "werkenvoornederland.nl"
            if data is None:
                continue
            if (bron.get("alleen") or bron.get("lijst") or bron.get("wvn_zoek")) and not data["lijst"]:
                # Bij deze bronnen weten we niet zeker of de organisatie ook elders werft.
                data["geen_gevonden"] = True
                log(f"- --  {naam}: nu geen vacatures gevonden.")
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

    sluit_browser()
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
