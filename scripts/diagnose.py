"""Eenmalige controle: hoe staat de instelling op een EU Careers-vacature?"""
import json, re, time
from pathlib import Path
import requests
from bs4 import BeautifulSoup
OUT = Path(__file__).resolve().parent.parent / "diagnose"; OUT.mkdir(exist_ok=True)
S = requests.Session(); S.headers.update({"User-Agent": "BiBB-Werkplekwijzer/1.0"})
d = json.load(open(Path(__file__).resolve().parent.parent / "vacatures.json"))["organisaties"]
urls = [v["url"] for k in ["Europese Commissie", "Europees Parlement", "Europol", "Joint Research Centre (JRC)"] for v in d.get(k, {}).get("lijst", [])[:2]]
r = {}
for u in urls:
    time.sleep(1)
    soup = BeautifulSoup(S.get(u, timeout=30).text, "html.parser")
    for t in soup(["script", "style"]): t.decompose()
    regels = [x.strip() for x in soup.get_text("\n").split("\n") if x.strip()]
    r[u] = {"treffers": [(i, x) for i, x in enumerate(regels) if re.search(r"commission|parliament|europol|research centre|institution|agency|directorate|organis|DG ", x, re.I)][:40],
            "begin": regels[:120]}
g = S.get("https://www.werkenbijgasunie.nl/api/vacancy/?sort=created&sortDir=DESC", timeout=30)
r["gasunie"] = {"status": g.status_code, "begin": g.text[:3000]}
(OUT / "controle.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
