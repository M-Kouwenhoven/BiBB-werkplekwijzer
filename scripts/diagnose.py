"""Eenmalige diagnose: de resultatenlijst van de zoekpagina en de codes per werkgever."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import vacatures_ophalen as v
from bs4 import BeautifulSoup
from urllib.parse import urljoin
out = Path(v.ROOT) / "diagnose"; out.mkdir(exist_ok=True)
html = v.haal(f"{v.WVN}/vacatures?type=vacature")
soup = BeautifulSoup(html, "html.parser")
c = soup.find(id="vacancy-results-container")
res = c.get("data-resource") if c else None
regels = [f"data-resource: {res}"]
for inp in soup.find_all("input", id=True):
    if "werkgever" in inp["id"].lower() or "organisatie" in inp["id"].lower():
        lab = soup.find("label", attrs={"for": inp["id"]})
        regels.append(f'{inp["id"]}\t{lab.get_text(" ", strip=True) if lab else ""}')
(out / "werkgevers.txt").write_text("\n".join(regels), encoding="utf-8")
ids = sorted({i["id"].split("_")[0] for i in soup.find_all("input", id=True) if "_" in i["id"]})
(out / "filtersoorten.txt").write_text("\n".join(ids), encoding="utf-8")
if res:
    url = urljoin(v.WVN, res)
    base = url.split("vacancy-results")[0] + "vacancy-results"
    (out / "fragment-url.txt").write_text(base, encoding="utf-8")
    for naam, q in [("rivm", "&werkgever=01940"), ("alles", "")]:
        try:
            (out / f"fragment-{naam}.html").write_text(v.haal(base + q), encoding="utf-8")
        except Exception as e:
            (out / f"fragment-{naam}.fout").write_text(str(e))
