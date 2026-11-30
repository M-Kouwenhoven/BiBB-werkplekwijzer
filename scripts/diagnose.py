"""Eenmalige verkenning met een echte browser: welke links en achterliggende lijsten hebben deze sites?"""
import json, re
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT = Path(__file__).resolve().parent.parent / "diagnose"; OUT.mkdir(exist_ok=True)
P = {
 "EBN": "https://www.ebn.nl/werken-bij-ebn/vacatures/", "Gasunie": "https://www.werkenbijgasunie.nl/vacatures",
 "Deltares": "https://careers.deltares.nl/nl/vacatures", "WUR": "https://www.wur.nl/en/jobs/jobs-wageningen-university-research",
 "EPO": "https://jobs.epo.org/search/?q=&sortColumn=referencedate&sortDirection=desc", "F4E": "https://fusionforenergy.europa.eu/vacancies/",
 "ECMWF": "https://jobs.ecmwf.int/Home/Job", "Europol": "https://www.europol.europa.eu/work-with-us/careers/open-vacancies",
 "ECHA": "https://jobs.echa.europa.eu/", "EUSPA": "https://vacancies.euspa.europa.eu/", "ScienceEurope": "https://www.scienceeurope.org/about-us/vacancies/",
 "EUCareers": "https://eu-careers.europa.eu/en/job-opportunities/open-vacancies", "EP": "https://apply4ep.gestmax.eu/search/index",
 "ACER": "https://iaaltu.fa.ocs.oraclecloud.eu/hcmUI/CandidateExperience/en/sites/CX_1/jobs", "KNAW": "https://vacatures.knaw.nl/",
 "NATO": "https://www.nato.int/en/work-with-us/careers/vacancies", "CEPS": "https://www.ceps.eu/about-ceps/career-opportunities/",
 "InvestNL": "https://www.invest-nl.nl/en/careers", "HCSS": "https://hcss.nl/about-us/careers/",
}
skip = re.compile(r"linkedin|facebook|twitter|instagram|youtube|x\.com/|mailto:|cookie|privacy|whatsapp|\.pdf$", re.I)
rapport = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36 BiBB-Werkplekwijzer", locale="nl-NL")
    for k, u in P.items():
        pg = ctx.new_page()
        jsons = []
        pg.on("response", lambda r, j=jsons: j.append(r.url) if "json" in (r.headers.get("content-type") or "") else None)
        try:
            pg.goto(u, timeout=45000, wait_until="networkidle")
            pg.wait_for_timeout(2500)
            for t in ["Accept", "Accepteren", "Alle cookies accepteren", "Accept all", "Akkoord", "I accept"]:
                try:
                    pg.get_by_role("button", name=t).first.click(timeout=800); pg.wait_for_timeout(1500); break
                except Exception:
                    pass
            links = pg.eval_on_selector_all("a[href]", "els => els.map(e => [e.href, (e.innerText||'').trim().replace(/\\s+/g,' ').slice(0,70)])")
            links = [l for l in links if not skip.search(l[0])]
            uniq = []
            for l in links:
                if l not in uniq: uniq.append(l)
            tekst = pg.inner_text("body")[:3000]
            rapport[k] = {"url": pg.url, "titel": pg.title(), "links": uniq[:160], "json": sorted(set(jsons))[:40], "tekst": tekst}
        except Exception as e:
            rapport[k] = {"fout": str(e)[:300], "json": sorted(set(jsons))[:40]}
        pg.close()
    b.close()
(OUT / "browser.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
