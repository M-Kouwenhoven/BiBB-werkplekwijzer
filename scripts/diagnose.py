"""Eenmalige verkenning: welke vacaturesystemen gebruiken de organisaties zonder bron?"""
import json, re, sys, time
from pathlib import Path
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "diagnose"; OUT.mkdir(exist_ok=True)
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (BiBB-Werkplekwijzer verkenning)", "Accept-Language": "nl,en;q=0.8"})

KANDIDATEN = {
 "Deltares": ["https://www.deltares.nl/en/working-at-deltares/vacancies", "https://www.deltares.nl/werken-bij-deltares/vacatures", "https://www.deltares.nl"],
 "Rathenau Instituut": ["https://www.rathenau.nl/nl/over-ons/vacatures", "https://www.rathenau.nl"],
 "Sociaal-Economische Raad (SER)": ["https://www.ser.nl/nl/ser/werken-bij-de-ser", "https://www.ser.nl"],
 "De Nederlandsche Bank (DNB)": ["https://www.werkenbijdnb.nl/vacatures", "https://www.dnb.nl/werken-bij-dnb/"],
 "NWO": ["https://www.nwo.nl/vacatures", "https://www.nwo.nl/werken-bij-nwo"],
 "Netherlands Space Office (NSO)": ["https://www.spaceoffice.nl/nl/over-nso/vacatures/", "https://www.spaceoffice.nl"],
 "TenneT": ["https://careers.tennet.eu/", "https://www.tennet.eu/careers"],
 "EU (EPSO open vacancies)": ["https://eu-careers.europa.eu/en/job-opportunities/open-vacancies"],
 "European Space Agency (ESA/ESTEC)": ["https://jobs.esa.int/", "https://www.esa.int/About_Us/Careers_at_ESA"],
 "Science Europe": ["https://www.scienceeurope.org/about-us/vacancies/", "https://www.scienceeurope.org"],
 "Neth-ER": ["https://www.neth-er.eu/vacatures", "https://www.neth-er.eu"],
 "Bruegel": ["https://www.bruegel.org/about/careers", "https://www.bruegel.org"],
 "CEPS": ["https://www.ceps.eu/about-ceps/careers/", "https://www.ceps.eu"],
 "ACER (Europese energietoezichthouders)": ["https://www.acer.europa.eu/the-agency/careers/vacancies", "https://www.acer.europa.eu"],
 "Europees Milieuagentschap (EEA)": ["https://jobs.eea.europa.eu/", "https://www.eea.europa.eu/en/about/careers"],
 "Europees Geneesmiddelenbureau (EMA)": ["https://careers.ema.europa.eu/", "https://www.ema.europa.eu/en/about-us/careers"],
 "ECDC (ziektepreventie en -bestrijding)": ["https://www.ecdc.europa.eu/en/about-us/work-with-us/vacancies", "https://www.ecdc.europa.eu/en/about-us/work-with-us"],
 "Europees Agentschap voor chemische stoffen (ECHA)": ["https://jobs.echa.europa.eu/", "https://echa.europa.eu/about-us/jobs"],
 "Europese Autoriteit voor Voedselveiligheid (EFSA)": ["https://careers.efsa.europa.eu/", "https://www.efsa.europa.eu/en/careers"],
 "ENISA (Europees cybersecurity-agentschap)": ["https://www.enisa.europa.eu/recruitment/vacancies", "https://www.enisa.europa.eu/careers"],
 "EUSPA (Europees ruimtevaartprogramma)": ["https://www.euspa.europa.eu/opportunities/careers", "https://www.euspa.europa.eu"],
 "Fusion for Energy (F4E)": ["https://fusionforenergy.europa.eu/careers/", "https://fusionforenergy.europa.eu"],
 "ECMWF": ["https://jobs.ecmwf.int/", "https://www.ecmwf.int/en/about/jobs"],
 "Europese Centrale Bank (ECB)": ["https://talent.ecb.europa.eu/careers", "https://www.ecb.europa.eu/careers/"],
 "Europol": ["https://www.europol.europa.eu/careers-procurement/vacancies", "https://www.europol.europa.eu/careers-procurement"],
 "Europees Octrooibureau (EPO)": ["https://jobs.epo.org/", "https://www.epo.org/en/about-us/jobs"],
 "OESO": ["https://careers.smartrecruiters.com/OECD", "https://www.oecd.org/en/about/careers.html"],
 "Internationaal Energieagentschap (IEA)": ["https://www.iea.org/careers", "https://www.iea.org/about/careers"],
 "Internationaal Atoomenergieagentschap (IAEA)": ["https://www.iaea.org/about/employment", "https://www.iaea.org/about/employment/job-opportunities"],
 "OPCW": ["https://www.opcw.org/about/careers", "https://www.opcw.org/about/careers/vacancies"],
 "NAVO (o.a. wetenschap en innovatie)": ["https://www.ncia.nato.int/about-us/careers", "https://www.nato.int/cps/en/natolive/recruit-wide.htm"],
 "KNAW": ["https://www.knaw.nl/vacatures", "https://www.knaw.nl/over-ons/werken-bij-de-knaw"],
 "Universiteiten van Nederland (UNL)": ["https://www.universiteitenvannederland.nl/vacatures", "https://www.universiteitenvannederland.nl"],
 "Kadaster": ["https://www.werkenbijhetkadaster.nl/vacatures", "https://www.kadaster.nl/werken-bij"],
 "Gasunie": ["https://www.werkenbijgasunie.nl/vacatures", "https://www.gasunie.nl/werken-bij"],
 "Energie Beheer Nederland (EBN)": ["https://www.ebn.nl/werken-bij-ebn/vacatures/", "https://www.ebn.nl/werken-bij-ebn/"],
 "Invest-NL": ["https://www.invest-nl.nl/careers", "https://www.invest-nl.nl/nl/werken-bij"],
 "NLR (lucht- en ruimtevaartcentrum)": ["https://www.werkenbijnlr.nl/vacatures", "https://www.nlr.org/careers/"],
 "Wageningen Research": ["https://www.wur.nl/en/vacancies.htm", "https://www.wur.nl/nl/werken-bij.htm"],
 "Clingendael": ["https://www.clingendael.org/about-us/vacancies", "https://www.clingendael.org"],
 "HCSS": ["https://hcss.nl/careers/", "https://hcss.nl"],
 "Vereniging van Nederlandse Gemeenten (VNG)": ["https://www.werkenbijdevng.nl/vacatures", "https://vng.nl/werken-bij-de-vng"],
 "Europees Parlement": ["https://apply4ep.gestmax.eu/search/index", "https://www.europarl.europa.eu/at-your-service/en/work-with-us"],
 "Permanente Vertegenwoordiging van Nederland bij de EU": ["https://www.permanentrepresentations.nl/permanent-representations/pr-eu-brussels/working-at-the-permanent-representation"],
 "Academic Transfer (kennisinstellingen)": ["https://www.academictransfer.com/en/jobs/"],
}
ATS = {
 "workday": r"myworkdayjobs\.com/[^\"'\s<]+", "smartrecruiters": r"(?:careers|jobs)\.smartrecruiters\.com/[^\"'\s<]+", "recruitee": r"[a-z0-9-]+\.recruitee\.com",
 "greenhouse": r"boards(?:-api)?\.greenhouse\.io/[^\"'\s<]+", "lever": r"jobs\.lever\.co/[^\"'\s<]+", "teamtailor": r"[a-z0-9-]+\.teamtailor\.com",
 "homerun": r"[a-z0-9-]+\.homerun\.co", "personio": r"[a-z0-9-]+\.jobs\.personio\.(?:de|com)", "successfactors": r"(?:career[0-9]*\.successfactors\.(?:eu|com)|jobs\.sap\.com)[^\"'\s<]*",
 "taleo": r"[a-z0-9-]+\.taleo\.net[^\"'\s<]*", "oracle": r"[a-z0-9.-]+oraclecloud\.com/hcmUI[^\"'\s<]*", "afas": r"[a-z0-9.-]+afasinsite\.nl|afas[a-z]*\.nl/[^\"'\s<]*", "academictransfer": r"academictransfer\.com/[^\"'\s<]+",
 "werkenvoornederland": r"werkenvoornederland\.nl/[^\"'\s<]*", "gestmax": r"[a-z0-9-]+\.gestmax\.eu", "jobs2web": r"jobs2web", "cornerstone": r"csod\.com[^\"'\s<]*", "talentsoft": r"talent-soft\.com|talentsoft", "join": r"join\.com/companies/[^\"'\s<]+",
 "eu-careers": r"eu-careers\.europa\.eu[^\"'\s<]*", "erecruitment": r"[a-z0-9.-]*erecruitment[^\"'\s<]*",
}
KEY = re.compile(r"vacat|vacanc|career|carri|jobs?\b|job-|werken-bij|werkenbij|work-with-us|recruit|employment|opportunit", re.I)

def get(u):
    time.sleep(0.4)
    r = S.get(u, timeout=25, allow_redirects=True)
    return r

def analyse(u):
    try:
        r = get(u)
    except Exception as e:
        return {"url": u, "fout": str(e)[:150]}
    h = r.text
    soup = BeautifulSoup(h, "html.parser")
    ats = {k: sorted(set(re.findall(p, h, re.I)))[:4] for k, p in ATS.items() if re.search(p, h, re.I)}
    jsonld = len(re.findall(r'"@type"\s*:\s*"JobPosting"', h))
    links = []
    for a in soup.find_all("a", href=True):
        full = urljoin(r.url, a["href"]).split("#")[0]
        t = a.get_text(" ", strip=True)[:80]
        if KEY.search(full) or KEY.search(t):
            links.append((full, t))
    seen = []; uniq = []
    for l in links:
        if l[0] not in seen:
            seen.append(l[0]); uniq.append(l)
    return {"url": u, "eind": r.url, "status": r.status_code, "lengte": len(h), "ats": ats, "jsonld_jobposting": jsonld,
            "titel": (soup.title.get_text(strip=True)[:80] if soup.title else ""), "links": uniq[:40]}

rapport = {}
for org, urls in KANDIDATEN.items():
    res = [analyse(u) for u in urls]
    rapport[org] = res
(OUT / "verkenning.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
print("klaar")
