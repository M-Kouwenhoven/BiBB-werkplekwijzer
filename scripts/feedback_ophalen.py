"""Haalt de berichten uit de feedbackbalk op uit Google Sheets en zet ze in feedback/feedback.md.

De balk stuurt berichten naar een Google Formulier; de antwoorden komen in een Google Sheet.
Die Sheet is gepubliceerd als CSV; het adres daarvan staat in feedback/bron.txt.
Draait via .github/workflows/feedback.yml.
"""

import csv
import io
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
BRON = ROOT / "feedback" / "bron.txt"
UIT = ROOT / "feedback" / "feedback.md"


def main() -> int:
    adres = BRON.read_text(encoding="utf-8").strip() if BRON.exists() else ""
    if not adres:
        print("Nog geen bron ingesteld in feedback/bron.txt; niets te doen.")
        return 0
    r = requests.get(adres, timeout=30, headers={"User-Agent": "BiBB-Werkplekwijzer/1.0"})
    r.raise_for_status()
    r.encoding = "utf-8"
    rijen = list(csv.reader(io.StringIO(r.text)))
    if not rijen:
        print("Lege Sheet.")
        return 0
    kop, data = rijen[0], [rij for rij in rijen[1:] if any(c.strip() for c in rij)]
    # Kolommen: tijdstempel, bericht en (als die bestaat) de context
    regels = [
        "# Feedback uit de Werkplekwijzer",
        "",
        f"Automatisch bijgewerkt op {datetime.now(timezone.utc):%d-%m-%Y %H:%M} (UTC). {len(data)} berichten, nieuwste bovenaan.",
        "",
        "Pas dit bestand niet met de hand aan: het wordt elke keer opnieuw gemaakt uit de Google Sheet.",
        "",
    ]
    for rij in reversed(data):
        rij = rij + [""] * (3 - len(rij))
        tijd, bericht, context = rij[0].strip(), rij[1].strip(), rij[2].strip()
        regels.append(f"## {tijd}" + (f" · {context}" if context else ""))
        regels.append("")
        regels.extend("> " + r if r else ">" for r in bericht.splitlines())
        regels.append("")
    UIT.write_text("\n".join(regels), encoding="utf-8")
    print(f"{len(data)} berichten geschreven naar {UIT.relative_to(ROOT)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
