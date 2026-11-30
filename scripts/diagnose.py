"""Eenmalige diagnose: haalt de JavaScript van de vacaturezoekpagina op om het gebruikte endpoint te vinden."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import vacatures_ophalen as v
out = Path(v.ROOT) / "diagnose"; out.mkdir(exist_ok=True)
for f in ["vacanciesFilter.min.js", "chainOnloadOverview.min.js", "vacanciesSearchbar.min.js", "vacancies/vacanciesFavoriteJobs.min.js"]:
    try:
        (out / f.replace("/", "_")).write_text(v.haal(f"{v.WVN}/webfiles/1793902298499/js/{f}"), encoding="utf-8")
    except Exception as e:
        (out / (f.replace("/", "_") + ".fout")).write_text(str(e))
html = v.haal(f"{v.WVN}/organisaties/ministerie-van-landbouw-visserij-voedselzekerheid-en-natuur/nederlandse-voedsel-en-warenautoriteit")
i = html.find('data-govan-action="view-vacancies"')
(out / "nvwa-fragment.html").write_text(html[max(0, i-3000):i+3000], encoding="utf-8")
