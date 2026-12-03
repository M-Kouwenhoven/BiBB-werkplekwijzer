/**
 * Doorgeefprogramma voor de feedbackbalk van de BiBB Werkplekwijzer.
 *
 * Draait gratis op Cloudflare Workers. Het ontvangt een bericht uit de tool en zet het als
 * bestand in een (privé-)repository op GitHub. De GitHub-sleutel staat veilig in Cloudflare
 * en is nooit zichtbaar voor bezoekers.
 *
 * Instellingen in Cloudflare (Settings → Variables and Secrets):
 *   GITHUB_TOKEN  (secret)  fijnmazige token met alleen "Contents: Read and write" op de feedback-repository
 *   REPO          (tekst)   bijvoorbeeld "m-kouwenhoven/bibb-feedback"
 *   TOEGESTAAN    (tekst)   adressen waarvandaan berichten mogen komen, gescheiden door komma's,
 *                           bijvoorbeeld "https://m-kouwenhoven.github.io,https://www.betainbestuurenbeleid.nl"
 */

const MAX_LENGTE = 3000;

export default {
  async fetch(request, env) {
    const herkomst = request.headers.get("Origin") || "";
    const toegestaan = (env.TOEGESTAAN || "").split(",").map(s => s.trim()).filter(Boolean);
    const magHerkomst = toegestaan.length === 0 || toegestaan.includes(herkomst);
    const cors = {
      "Access-Control-Allow-Origin": magHerkomst ? herkomst || "*" : "null",
      "Access-Control-Allow-Methods": "POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
      "Vary": "Origin",
    };
    const antwoord = (status, body) =>
      new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });

    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    if (request.method !== "POST") return antwoord(405, { fout: "Alleen POST" });
    if (!magHerkomst) return antwoord(403, { fout: "Niet toegestaan" });

    let data;
    try {
      data = await request.json();
    } catch {
      return antwoord(400, { fout: "Ongeldig bericht" });
    }
    // Lokvogelveld: echte bezoekers zien het niet, spamrobots vullen het in.
    if (data.website) return antwoord(200, { ok: true });

    const bericht = String(data.bericht || "").trim().slice(0, MAX_LENGTE);
    const email = String(data.email || "").trim().slice(0, 200);
    const context = String(data.context || "").trim().slice(0, 300);
    if (bericht.length < 3) return antwoord(400, { fout: "Bericht is te kort" });

    const nu = new Date();
    const stempel = nu.toISOString().replace(/[:.]/g, "-");
    const pad = `feedback/${nu.getUTCFullYear()}/${String(nu.getUTCMonth() + 1).padStart(2, "0")}/${stempel}-${crypto.randomUUID().slice(0, 6)}.md`;
    const inhoud = [
      "---",
      `datum: ${nu.toISOString()}`,
      `email: ${JSON.stringify(email)}`,
      `context: ${JSON.stringify(context)}`,
      "---",
      "",
      bericht,
      "",
    ].join("\n");

    const r = await fetch(`https://api.github.com/repos/${env.REPO}/contents/${pad}`, {
      method: "PUT",
      headers: {
        "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
        "Accept": "application/vnd.github+json",
        "User-Agent": "bibb-werkplekwijzer-feedback",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        message: `Feedback ${nu.toISOString().slice(0, 16).replace("T", " ")}`,
        content: btoa(unescape(encodeURIComponent(inhoud))),
      }),
    });
    if (!r.ok) return antwoord(502, { fout: "Opslaan mislukt" });
    return antwoord(200, { ok: true });
  },
};
