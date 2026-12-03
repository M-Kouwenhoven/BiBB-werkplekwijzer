# Feedbackbalk instellen

De feedbackbalk in de tool stuurt berichten naar een Google Formulier. De antwoorden komen in een Google Sheet. Elk uur haalt GitHub ze daar op en zet ze in `feedback/feedback.md` in deze repository.

Er zijn geen sleutels of wachtwoorden nodig. Je hoeft dit maar één keer te doen.

**Let op:** deze repository is openbaar, dus de berichten zijn voor iedereen te lezen. De balk vraagt daarom geen naam of e-mailadres, en meldt bezoekers dat hun bericht openbaar kan worden.

## 1. Maak het formulier

1. Ga naar forms.google.com en maak een **leeg formulier**. Noem het bijvoorbeeld *Feedback Werkplekwijzer*.
2. Maak twee vragen, allebei niet verplicht:
   - **Bericht**, type *Alinea*
   - **Context**, type *Korte tekst* (hierin zet de tool op welk tabblad iemand zat)
3. Kijk bij **Instellingen** dat *E-mailadressen verzamelen* uit staat, en dat het formulier niet beperkt is tot gebruikers binnen je organisatie.

## 2. Koppel een Google Sheet en publiceer die

1. Ga in het formulier naar het tabblad **Antwoorden** → **Koppelen aan Spreadsheets** → *Nieuwe spreadsheet maken*.
2. Ga in die spreadsheet naar **Bestand** → **Delen** → **Publiceren op internet**.
3. Kies het tabblad met de antwoorden en het formaat **Door komma's gescheiden waarden (.csv)**, en klik op **Publiceren**.
4. Kopieer de link die verschijnt.

## 3. Haal de koppeling voor de tool op

1. Klik in het formulier op de drie puntjes (⋮) → **Vooraf ingevulde link ophalen**.
2. Vul bij *Bericht* `test1` in en bij *Context* `test2`, en klik op **Link ophalen** → **Link kopiëren**.

## 4. Stuur de twee links door

Geef de CSV-link (stap 2) en de vooraf ingevulde link (stap 3) aan Claude. Of doe het zelf:

- Zet de CSV-link in `feedback/bron.txt`.
- Haal uit de vooraf ingevulde link het formulier-adres en de twee `entry.`-nummers, en vul ze in `index.html` in bij `FEEDBACK_FORMULIER`. Het `actie`-adres eindigt op `/formResponse` in plaats van `/viewform`.

## Feedback lezen

- In `feedback/feedback.md` in deze repository (elk uur bijgewerkt, nieuwste bovenaan).
- Direct in de Google Sheet. Daar kun je ook spam verwijderen; die verdwijnt dan bij de volgende run ook uit de repository.
- Wil je een melding bij elk nieuw bericht: ga in het formulier naar **Antwoorden** → ⋮ → **E-mailmeldingen voor nieuwe antwoorden ontvangen**.
