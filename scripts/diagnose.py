"""Eenmalige diagnose: hoe haalt de zoekpagina haar resultaten op."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import vacatures_ophalen as v
from urllib.parse import urljoin
out = Path(v.ROOT) / "diagnose"; out.mkdir(exist_ok=True)
html = v.haal(f"{v.WVN}/vacatures?type=vacature&werkgever=01940")
stukken = [html[max(0, m.start()-400):m.end()+400] for m in re.finditer(r"vacancy-results|data-resource|_hn:|resourceid|resource", html)][:12]
(out / "resource-stukken.txt").write_text("\n\n=====\n\n".join(stukken), encoding="utf-8")
kand = set(re.findall(r'(?:data-resource|data-url|href|action)="([^"]*(?:vacancy-results|_hn)[^"]*)"', html))
regels = []
for k in kand:
    u = urljoin(v.WVN, k.replace("&amp;", "&"))
    regels.append(u)
    try:
        t = v.haal(u + ("&" if "?" in u else "?") + "werkgever=01940")
        (out / f"fragment-{len(regels)}.html").write_text(t, encoding="utf-8")
    except Exception as e:
        regels.append(f"  fout: {e}")
(out / "kandidaten.txt").write_text("\n".join(regels) or "geen", encoding="utf-8")
