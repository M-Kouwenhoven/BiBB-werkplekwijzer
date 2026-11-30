"""Eenmalige verkenning van sites waar nog geen vacatures gevonden worden."""
import json, re, time
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
OUT = Path(__file__).resolve().parent.parent / "diagnose"; OUT.mkdir(exist_ok=True)
S = requests.Session(); S.headers.update({"User-Agent": "BiBB-Werkplekwijzer/1.0", "Accept-Language": "nl,en;q=0.8"})
P = {"EBN": "https://www.ebn.nl/werken-bij-ebn/vacatures/", "Gasunie": "https://www.werkenbijgasunie.nl/vacatures",
     "Neth-ER": "https://www.neth-er.eu/nether/vacatures-stage-lopen", "Deltares": "https://careers.deltares.nl/nl/homepagina",
     "Deltares2": "https://careers.deltares.nl/nl/vacatures", "Rathenau": "https://www.rathenau.nl/nl/werken-bij",
     "TenneT": "https://careers.tennet.eu/nl_NL/careers/SearchJobs", "TenneT-NL": "https://www.werkenbijtennet.nl/",
     "EPO": "https://jobs.epo.org/search/?q=&sortColumn=referencedate&sortDirection=desc", "F4E": "https://fusionforenergy.europa.eu/vacancies/",
     "ESA": "https://jobs.esa.int/search/?q=&sortColumn=referencedate&sortDirection=desc", "WUR": "https://www.wur.nl/nl/werken-bij/vacatures-bij-wageningen-university-research",
     "KNAW-AT": "https://www.academictransfer.com/nl/jobs/?q=KNAW", "Clingendael": "https://www.clingendael.org/about-us/vacancies",
     "Science Europe": "https://www.scienceeurope.org/about-us/vacancies/", "EUSPA": "https://vacancies.euspa.europa.eu/"}
rapport = {}
for k, u in P.items():
    time.sleep(1)
    try:
        r = S.get(u, timeout=25)
        soup = BeautifulSoup(r.text, "html.parser")
        links = []
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"])
            t = " ".join(a.get_text(" ", strip=True).split())[:60]
            if (full, t) not in links:
                links.append((full, t))
        tekst = [x.strip() for x in soup.get_text("\n").split("\n") if x.strip()]
        rapport[k] = {"status": r.status_code, "eind": r.url, "lengte": len(r.text), "links": links[:150],
                      "tekst": tekst[:200], "label": re.findall(r"(?s)paginationLabel.{0,200}", r.text)[:2]}
    except Exception as e:
        rapport[k] = {"fout": str(e)[:200]}
(OUT / "verkenning2.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
