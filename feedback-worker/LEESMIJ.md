# Feedbackbalk instellen

Berichten uit de feedbackbalk komen als losse bestanden in een privé-repository op GitHub terecht. Een webpagina kan dat niet zelf, want de GitHub-sleutel zou dan voor iedereen zichtbaar zijn. Daarom loopt het via een klein doorgeefprogramma (`worker.js`) op Cloudflare Workers. Dat is gratis voor tot 100.000 berichten per dag.

Je hoeft dit maar één keer te doen. Reken op een kwartier.

## 1. Maak een privé-repository voor de feedback

1. Ga op GitHub naar **+** → **New repository**.
2. Noem hem `bibb-feedback`, kies **Private** en vink **Add a README file** aan.

Privé, omdat berichten namen of e-mailadressen kunnen bevatten.

## 2. Maak een sleutel (token) die alleen bij die repository kan

1. Ga naar **Settings** (van je account) → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. Naam: `bibb-feedback`. Vervaldatum: bijvoorbeeld een jaar (zet een herinnering in je agenda om hem te vernieuwen).
3. **Repository access**: *Only select repositories* → `bibb-feedback`.
4. **Permissions** → **Repository permissions** → **Contents**: *Read and write*. De rest laat je op *No access*.
5. Klik op **Generate token** en kopieer de sleutel. Je ziet hem maar één keer. Deel hem met niemand, ook niet in een chat.

## 3. Zet het doorgeefprogramma op Cloudflare

1. Maak een gratis account op dash.cloudflare.com.
2. Ga naar **Workers & Pages** → **Create** → **Create Worker** (of *Start with Hello World*). Noem hem `bibb-feedback` en klik op **Deploy**.
3. Klik op **Edit code**, vervang alle code door de inhoud van `worker.js` uit deze map en klik op **Deploy**.
4. Ga naar **Settings** → **Variables and Secrets** en voeg toe:
   - `GITHUB_TOKEN`, type **Secret**: de sleutel uit stap 2.
   - `REPO`, type **Text**: `m-kouwenhoven/bibb-feedback`
   - `TOEGESTAAN`, type **Text**: `https://m-kouwenhoven.github.io` (komt de tool later ook op jullie eigen site, zet dat adres erachter, gescheiden door een komma, bijvoorbeeld `https://m-kouwenhoven.github.io,https://www.betainbestuurenbeleid.nl`)
5. Klik op **Deploy**. Bovenaan staat nu het adres van het programma, bijvoorbeeld `https://bibb-feedback.jouwnaam.workers.dev`.

## 4. Koppel de tool aan het programma

Zet dat adres in `index.html` bij `const FEEDBACK_URL = "";` (bovenin het script), of geef het aan Claude om het te laten doen.

## Feedback lezen

Elk bericht komt als bestand in `bibb-feedback/feedback/<jaar>/<maand>/`. Bovenaan staan de datum, het e-mailadres (als iemand dat heeft ingevuld) en op welk tabblad iemand zat.
