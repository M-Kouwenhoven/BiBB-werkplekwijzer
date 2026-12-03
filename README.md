# BiBB Werkplekwijzer

Interactieve tool van [Bèta in Bestuur & Beleid](https://www.betainbestuurenbeleid.nl) waarmee early career bèta's ontdekken bij welke organisaties in politiek, bestuur en beleid ze kunnen werken, met actuele vacatures per organisatie.

## Wat staat waar

| Bestand | Wat het is |
|---|---|
| `index.html` | De tool zelf. Organisaties, thema's, teksten en scores staan bovenin het script, in leesbare lijsten. |
| `vacatures.json` | De open vacatures per organisatie. Wordt elke nacht automatisch bijgewerkt; niet met de hand aanpassen. |
| `bronnen.json` | Per organisatie waar de vacatures vandaan komen. Hier voeg je organisaties toe of verwijder je ze. |
| `scripts/vacatures_ophalen.py` | Het script dat de vacatures ophaalt. |
| `.github/workflows/vacatures.yml` | Zorgt dat het script elke nacht draait. |
| `vacatures-log.md` | Verslag van de laatste run: welke bronnen werkten en welke niet. |

## Zo werkt het

1. Elke nacht om ongeveer 04:17 (Nederlandse tijd) start GitHub het script.
2. Het script haalt per organisatie de nieuwste vacatures op, en schrijft ze naar `vacatures.json`.
3. De tool leest dat bestand in en toont per organisatie maximaal 5 vacatures, met "Bekijk alle" als het er meer zijn.

Gaat het ophalen bij een organisatie mis, dan blijven de vacatures van de vorige keer staan. Mislukt de hele run, dan stuurt GitHub een e-mail.

Je kunt het script ook zelf starten: tabblad **Actions** → **Vacatures ophalen** → **Run workflow**.

## Eenmalig instellen

### GitHub Pages aanzetten
Ga naar **Settings** → **Pages**. Kies bij *Source* "Deploy from a branch", bij *Branch* `main` en `/ (root)`, en klik op **Save**. Na een paar minuten staat de tool op
`https://m-kouwenhoven.github.io/bibb-werkplekwijzer/`.

### Inloggegevens voor de vacature-API (optioneel, later)
Zonder deze gegevens leest het script de openbare zoekresultaten van Werken voor Nederland. Dat werkt, maar kan stoppen als de site verandert. Met een account voor de officiële vacature-API wordt het betrouwbaarder.

1. Vraag een account aan via helpdesk@werkenvoornederland.nl.
2. Ga naar **Settings** → **Secrets and variables** → **Actions** → **New repository secret**.
3. Maak twee secrets aan: `WVN_USER` (gebruikersnaam) en `WVN_PASS` (wachtwoord).

Deel deze gegevens nooit in een bestand of bericht; als secret zijn ze afgeschermd.

## Op de website zetten

- **Eigen pagina:** link naar `https://m-kouwenhoven.github.io/bibb-werkplekwijzer/`.
- **In Wix:** voeg een *HTML insluiten*-blok toe, kies *Website-adres* en vul het adres hierboven in. Geef het blok ruim hoogte.

## Een organisatie toevoegen

1. Voeg de organisatie toe aan de lijst `ORGANISATIES` in `index.html`.
2. Wil je ook vacatures tonen, voeg haar dan toe aan `bronnen.json` met precies dezelfde naam. Staat ze op werkenvoornederland.nl, dan is `{ "wvn": "Naam van de werkgever" }` genoeg. Gebruik de naam zoals die in het filter *Werkgever* op werkenvoornederland.nl/vacatures staat. Bovenin `bronnen.json` staat uitgelegd hoe je meerdere werkgevers samenvoegt of alleen een onderdeel toont.
3. Na het opslaan draait het script vanzelf. In `vacatures-log.md` zie je of het gelukt is.
4. Voor de kaart: zet de organisatie in `LOCATIES` in `index.html`, met een of meer plaatsen (`["Utrecht"]`), of `"overal"` / `"online"`. Staat de plaats nog niet in `PLAATSEN`, voeg hem daar toe met breedte- en lengtegraad.

## Feedbackbalk

Bovenin de tool staat een balk waarin bezoekers anoniem tips en ontbrekende organisaties kunnen doorgeven. De berichten gaan naar een Google Formulier, en worden elk uur in `feedback/feedback.md` gezet. Hoe je dat eenmalig instelt, staat in `feedback/LEESMIJ.md`.

## Kaart

Het tabblad *Kaart* toont waar de organisaties zitten, met dezelfde filters als *Ontdek*. De landsgrenzen, kustlijnen en meren komen uit OpenStreetMap (© OpenStreetMap-bijdragers, licentie ODbL, via het pakket geo-maps). Die bronvermelding staat onder de kaart en moet blijven staan. De gegevens zitten in het bestand zelf, dus er wordt niets van buiten geladen.
