"""Eenmalige diagnose: welke organisatiepagina's bestaan er en hoe zien grote organisatiepagina's eruit."""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import vacatures_ophalen as v
from bs4 import BeautifulSoup
from urllib.parse import urljoin

out = Path(v.ROOT) / "diagnose"; out.mkdir(exist_ok=True)
pag = v.wvn_organisatiepaginas()
(out / "wvn-organisaties.txt").write_text("\n".join(f"{k}\t{u}" for k, u in sorted(pag.items())), encoding="utf-8")
rapport = []
for naam in ["nederlandse-voedsel-en-warenautoriteit", "rijksdienst-voor-ondernemend-nederland", "rijksinstituut-voor-volksgezondheid-en-milieu", "ministerie-van-volksgezondheid-welzijn-en-sport", "rijkswaterstaat"]:
    u = pag.get(naam)
    if not u:
        rapport.append(f"## {naam}: niet gevonden"); continue
    html = v.haal(u)
    soup = BeautifulSoup(html, "html.parser")
    links = sorted({urljoin(v.WVN, a['href']) for a in soup.find_all('a', href=True)})
    vac = [l for l in links if '/vacatures' in l]
    apis = sorted(set(re.findall(r'["\'](/[a-z0-9_/.-]*(?:api|json|search|zoek)[a-z0-9_/.?=&-]*)["\']', html, re.I)))[:40]
    datas = sorted(set(re.findall(r'data-[a-z-]+="[^"]{0,120}"', html)))[:60]
    rapport.append(f"## {naam}\n{u}\nlengte html: {len(html)}\n### links met /vacatures ({len(vac)})\n" + "\n".join(vac[:60])
                   + "\n### api-achtige paden\n" + "\n".join(apis) + "\n### data-attributen\n" + "\n".join(datas))
(out / "paginas.md").write_text("\n\n".join(rapport), encoding="utf-8")
# Ook de JS-zoekpagina: welke scripts en endpoints?
html = v.haal(f"{v.WVN}/vacatures?type=vacature")
srcs = re.findall(r'<script[^>]+src="([^"]+)"', html)
(out / "zoekpagina.md").write_text("scripts:\n" + "\n".join(srcs) + "\n\napi:\n" + "\n".join(sorted(set(re.findall(r'["\'](/[a-z0-9_/.-]*(?:api|json)[a-z0-9_/.?=&-]*)["\']', html, re.I)))) + "\n\nfragment:\n" + html[html.find('wordt geladen')-1500:html.find('wordt geladen')+500], encoding="utf-8")
# zoek in de JS-bundels naar endpoints
eind = []
for s in srcs[:8]:
    try:
        js = v.haal(urljoin(v.WVN, s))
        eind += re.findall(r'["\'`](/(?:api|_api|rest|search)[^"\'`\s]{0,120})["\'`]', js)
        eind += re.findall(r'["\'`](https?://[^"\'`\s]*(?:api|search)[^"\'`\s]{0,100})["\'`]', js)
    except Exception as e:
        eind.append(f"fout {s}: {e}")
(out / "endpoints.txt").write_text("\n".join(sorted(set(eind))), encoding="utf-8")
print("diagnose klaar")
