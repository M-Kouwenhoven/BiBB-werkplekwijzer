"""Eenmalige diagnose: de asynchroon geladen resultatenlijst."""
import re, sys, html as H
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import vacatures_ophalen as v
out = Path(v.ROOT) / "diagnose"; out.mkdir(exist_ok=True)
pagina = v.haal(f"{v.WVN}/vacatures?type=vacature&werkgever=01940")
ids = [H.unescape(x) for x in re.findall(r'id="(/vacatures\?_hn:type=component-rendering[^"]+)"', pagina)]
(out / "async-ids.txt").write_text("\n".join(ids), encoding="utf-8")
for i, pad in enumerate(ids[:3]):
    try:
        (out / f"async-{i}-rivm.html").write_text(v.haal(v.WVN + pad), encoding="utf-8")
    except Exception as e:
        (out / f"async-{i}.fout").write_text(str(e))
if ids:
    nvwa = ids[0].replace("werkgever=01940", "werkgever=")
    # code NVWA uit werkgeverslijst
    m = re.search(r'id="werkgever_(\d+)"[^>]*>[\s\S]{0,600}?NVWA', pagina)
    code = m.group(1) if m else ""
    (out / "nvwa-code.txt").write_text(code)
    if code:
        (out / "async-0-nvwa.html").write_text(v.haal(v.WVN + nvwa + code), encoding="utf-8")
        (out / "async-0-nvwa-p2.html").write_text(v.haal(v.WVN + nvwa + code + "&pagina=2"), encoding="utf-8")
