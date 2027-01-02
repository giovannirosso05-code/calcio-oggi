// Funzioni comuni: dati, date in ora italiana, header/footer, scheda partita e aggiornamento in diretta.
const FUSO = "Europe/Rome";
const SCOREBOARD = (lega, giorno) => `https://site.api.espn.com/apis/site/v2/sports/soccer/${lega}/scoreboard?dates=${giorno}`;

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export async function fetchJSON(percorso) {
  const r = await fetch(percorso, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${percorso}: ${r.status}`);
  return r.json();
}

// ---------- Date (sempre ora italiana) ----------
const fmtGiorno = new Intl.DateTimeFormat("sv-SE", { timeZone: FUSO }); // AAAA-MM-GG
export const giornoRoma = (iso) => fmtGiorno.format(new Date(iso));
export const oggiRoma = () => fmtGiorno.format(new Date());
export const oraRoma = (iso) => new Intl.DateTimeFormat("it-IT", { timeZone: FUSO, hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
export const dataSolo = (g) => new Date(`${g}T12:00:00Z`);
export const dataLunga = (iso) => new Intl.DateTimeFormat("it-IT", { timeZone: FUSO, weekday: "long", day: "numeric", month: "long" }).format(new Date(iso));
export const dataBreve = (iso) => new Intl.DateTimeFormat("it-IT", { timeZone: FUSO, day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
export const aggiornatoIl = (iso) => (iso ? `Aggiornato alle ${oraRoma(iso)} · ${new Intl.DateTimeFormat("it-IT", { timeZone: FUSO, day: "numeric", month: "long" }).format(new Date(iso))}` : "");
export const spostaGiorno = (g, n) => { const d = dataSolo(g); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };

// ---------- Pagina: header, footer, tema ----------
const PAGINE = [["index.html", "Oggi"], ["partite.html", "Partite"], ["classifiche.html", "Classifiche"], ["squadre.html", "Squadre"], ["notizie.html", "Notizie"], ["giochi.html", "Giochi"]];

function applicaTema(t) { document.documentElement.dataset.tema = t; }

export function montaPagina(corrente) {
  const h = document.getElementById("site-header");
  if (h) {
    h.innerHTML = `<div class="container"><a class="logo" href="index.html" aria-label="Calcio Oggi, home"><img src="img/logo-orizzontale.svg" alt="Calcio Oggi" width="131" height="44"></a>
      <nav class="nav" aria-label="Sezioni">${PAGINE.map(([u, t]) => `<a href="${u}"${u === corrente ? ' aria-current="page"' : ""}>${t}</a>`).join("")}</nav>
      <button type="button" class="tema-btn" id="tema-btn" aria-label="Cambia tema chiaro o scuro" title="Tema"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 3v18" /><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/></svg></button></div>`;
    document.getElementById("tema-btn").addEventListener("click", () => {
      const nuovo = document.documentElement.dataset.tema === "scuro" ? "chiaro" : "scuro";
      applicaTema(nuovo);
      try { localStorage.setItem("tema", nuovo); } catch (e) { /* il tema resta solo per questa visita */ }
    });
  }
  const f = document.getElementById("site-footer");
  if (f) {
    f.innerHTML = `<div class="container"><img src="img/logo-orizzontale.svg" alt="Calcio Oggi" width="89" height="30">
      <p>Partite, risultati, classifiche e notizie del calcio, in italiano. Mai quote né pronostici.</p>
      <p>Dati partite e classifiche: ESPN. Le notizie sono titoli con link alla fonte originale: gli articoli restano sui siti che li pubblicano.</p></div>`;
  }
  if ("serviceWorker" in navigator && location.protocol.startsWith("http")) navigator.serviceWorker.register("sw.js").catch(() => {});
}

export function messaggioErrore(el) {
  el.innerHTML = `<div class="vuoto">Non riesco a caricare i dati in questo momento. Riprova tra poco.</div>`;
}

// ---------- Scheda partita ----------
// nomi all'italiana (ESPN usa l'inglese): solo quelli sicuri
const NOMI_IT = { "Internazionale": "Inter", "Inter Milan": "Inter", "AS Roma": "Roma", "Saudi Arabia": "Arabia Saudita", "Sudtirol": "Südtirol", "Mumbai City ": "Mumbai City" };
export const nomeIt = (s) => { const n = s.breve || s.nome; return NOMI_IT[n] || n; };
// Stemma in due versioni: normale e per fondo scuro (ESPN la pubblica in /500-dark/). Il CSS mostra quella giusta; se la scura non esiste si torna alla normale.
export const stemmaDoppio = (logo, dim, stile = "") => {
  const img = (src, classe, extra = "") => `<img class="${classe}" src="${esc(src)}" alt="" width="${dim}" height="${dim}" loading="lazy"${stile ? ` style="${stile}"` : ""}${extra}>`;
  const scuro = String(logo).replace("/soccer/500/", "/soccer/500-dark/");
  return scuro === logo ? img(logo, "st") : img(logo, "st st-chiaro") + img(scuro, "st st-scuro", ` data-norm="${esc(logo)}" onerror="this.onerror=null;this.src=this.dataset.norm"`);
};
const logoSq = (s) => (s.logo ? stemmaDoppio(s.logo, 22) : `<span class="logo-sq-vuoto"></span>`);

// partita che non si è giocata (ESPN la dà "post" ma con dettaglio Canceled/Postponed/Abandoned…)
export function sospensione(p) {
  const d = String(p.dettaglio || "").toLowerCase();
  if (/cancel/.test(d)) return "annullata";
  if (/postpon|delay/.test(d)) return "rinviata";
  if (/abandon|suspend/.test(d)) return "sospesa";
  return "";
}
function giornoLabel(iso) {
  const diff = Math.round((dataSolo(giornoRoma(iso)) - dataSolo(oggiRoma())) / 864e5);
  if (diff === 0) return "oggi";
  if (diff === -1) return "ieri";
  if (diff === 1) return "domani";
  return new Intl.DateTimeFormat("it-IT", { timeZone: FUSO, day: "numeric", month: "short" }).format(new Date(iso));
}

export function marcatori(p) {
  if (!p.gol?.length) return "";
  // un marcatore per riga, con tutti i suoi minuti: "Servais 15', 23' rig."
  const righe = (lista) => {
    const per = new Map();
    lista.forEach((g) => { const m = `${esc(g.minuto)}${g.rigore ? " rig." : ""}${g.autogol ? " aut." : ""}`; per.set(g.marcatore, [...(per.get(g.marcatore) || []), m]); });
    return [...per].map(([nome, min]) => `<span class="mg">${esc(nome)} ${min.map((m, i) => `<small>${m}${i < min.length - 1 ? "," : ""}</small>`).join(" ")}</span>`).join("");
  };
  // i gol sono divisi per squadra (l'autogol conta per l'avversario, ESPN lo assegna già così)
  const di = (s) => p.gol.filter((g) => String(g.squadra) === String(s.id));
  const l1 = di(p.casa), l2 = di(p.ospite);
  if (l1.length + l2.length !== p.gol.length) return `<div class="marcatori"><div class="m-col">${righe(p.gol)}</div></div>`;
  return `<div class="marcatori"><div class="m-col">${righe(l1)}</div><div class="m-col">${righe(l2)}</div></div>`;
}


// stemma + nome insieme: cliccando su uno dei due si apre la rosa della squadra
const sqLink = (s) => (s.id ? `<a class="nome-sq sq-link" href="squadra.html?id=${encodeURIComponent(s.id)}">${logoSq(s)}<span>${esc(nomeIt(s))}</span></a>` : `${logoSq(s)}<span>${esc(nomeIt(s))}</span>`);

// quello che sta al centro della riga: orario, punteggio o motivo per cui non si è giocata
export function centroPartita(p) {
  const stop = sospensione(p);
  if (stop) return { testo: "–", sotto: stop };
  if (p.stato === "pre") return { testo: oraRoma(p.data), sotto: "" };
  const testo = `${p.casa.gol ?? 0}–${p.ospite.gol ?? 0}`;
  if (p.stato === "in") return { testo, sotto: p.minuto || "in corso" };
  return { testo, sotto: p.casa.rigori != null && p.ospite.rigori != null ? `${p.casa.rigori}–${p.ospite.rigori} ai rigori` : "finita" };
}

// Riga partita: casa | orario o punteggio | ospite. conGiorno aggiunge "ieri", "domani", "4 gen"…
export function cardPartita(p, conGiorno = true) {
  const { casa, ospite } = p;
  const c = centroPartita(p);
  const giorno = conGiorno && p.stato !== "in" ? giornoLabel(p.data) : "";
  const sotto = giorno ? (c.sotto && c.sotto !== "finita" ? `${c.sotto}, ${giorno}` : giorno) : c.sotto;
  const vince = (s) => (p.stato === "post" && s.vince ? " vince" : "");
  return `<div class="partita${p.stato === "in" ? " live" : ""}">
    <div class="p-sq${vince(casa)}">${sqLink(casa)}</div>
    <div class="p-centro${p.stato === "pre" ? " ora" : ""}"><b>${esc(c.testo)}</b>${sotto ? `<small>${esc(sotto)}</small>` : ""}</div>
    <div class="p-sq${vince(ospite)}">${sqLink(ospite)}</div>
    ${p.stato !== "pre" ? marcatori(p) : ""}
    ${p.id && p.lega ? `<a class="partita-link" href="partita.html?id=${encodeURIComponent(p.id)}&lega=${encodeURIComponent(p.lega)}" aria-label="${esc(casa.nome)} – ${esc(ospite.nome)}: formazioni e cronaca"></a>` : ""}
  </div>`;
}

// Elenco raggruppato per competizione (ordine: quello di data/partite.json): un foglio per campionato, righe in ordine d'orario
export function elencoPerLega(partite, leghe, { conGiorno = false, colonne = false } = {}) {
  const ordine = new Map(leghe.map((l, i) => [l.id, i]));
  const info = new Map(leghe.map((l) => [l.id, l]));
  const gruppi = new Map();
  [...partite].sort((a, b) => (ordine.get(a.lega) - ordine.get(b.lega)) || (a.data < b.data ? -1 : 1)).forEach((p) => {
    if (!gruppi.has(p.lega)) gruppi.set(p.lega, []);
    gruppi.get(p.lega).push(p);
  });
  const fogli = [...gruppi].map(([id, lista], i) => ({
    peso: 1 + lista.reduce((n, p) => n + 1 + (p.stato !== "pre" ? (p.gol?.length || 0) * .25 : 0), 0),
    html: `<section class="gruppo-lega" style="order:${i}"><a class="lega-nome" href="campionato.html?lega=${encodeURIComponent(id)}">${logoLega(info.get(id))}<span>${esc(info.get(id)?.nome || id)}</span></a>${lista.map((p) => cardPartita(p, conGiorno)).join("")}</section>`,
  }));
  if (!colonne || fogli.length < 2) return fogli.map((f) => f.html).join("");
  // schermo largo: due colonne riempite alla pari; su telefono tornano una sola, nell'ordine giusto
  const col = [{ n: 0, h: "" }, { n: 0, h: "" }];
  fogli.forEach((f) => { const c = col[1].n < col[0].n ? col[1] : col[0]; c.n += f.peso; c.h += f.html; });
  return `<div class="due-fogli"><div>${col[0].h}</div><div>${col[1].h}</div></div>`;
}

// ---------- Dati partite con aggiornamento in diretta da ESPN ----------
// Parte dal file generato dal repo; se oggi ci sono partite in corso o vicine all'inizio,
// chiede i punteggi aggiornati direttamente a ESPN ogni 30 secondi.
function daEvento(e, lega) {
  const comp = (e.competitions || [{}])[0];
  const comps = comp.competitors || [];
  const casa = comps.find((c) => c.homeAway === "home"), ospite = comps.find((c) => c.homeAway === "away");
  if (!casa || !ospite) return null;
  const sq = (c) => ({ id: c.team?.id, nome: c.team?.displayName || "", breve: c.team?.shortDisplayName || c.team?.displayName || "", sigla: c.team?.abbreviation || "", logo: c.team?.logo || "",
    gol: /^\d+$/.test(String(c.score ?? "")) ? Number(c.score) : null, rigori: Number.isInteger(c.shootoutScore) ? c.shootoutScore : null, vince: !!c.winner });
  const stato = e.status?.type?.state || "pre";
  const gol = (comp.details || []).filter((d) => d.scoringPlay && !d.shootout).map((d) => ({ minuto: d.clock?.displayValue || "", marcatore: d.athletesInvolved?.[0]?.displayName || "",
    squadra: d.team?.id, rigore: !!d.penaltyKick, autogol: !!d.ownGoal }));
  return { id: e.id, lega, data: e.date, stato, dettaglio: e.status?.type?.shortDetail || "", minuto: stato === "in" ? e.status?.displayClock || "" : "",
    casa: sq(casa), ospite: sq(ospite), stadio: comp.venue?.fullName || "", gol, link: "" };
}

export async function partiteLive(quandoAggiorna) {
  const dati = await fetchJSON("data/partite.json");
  let partite = dati.partite;
  const unisci = (nuove) => {
    const per = new Map(partite.map((p) => [p.id, p]));
    nuove.forEach((p) => per.set(p.id, p));
    partite = [...per.values()].sort((a, b) => (a.data < b.data ? -1 : 1));
  };
  const ricarica = async () => {
    const giorno = oggiRoma().replaceAll("-", "");
    const attive = dati.leghe.filter((l) => partite.some((p) => p.lega === l.id && giornoRoma(p.data) === oggiRoma()));
    const risposte = await Promise.all(attive.map((l) => fetch(SCOREBOARD(l.id, giorno)).then((r) => (r.ok ? r.json() : null)).catch(() => null)));
    const nuove = risposte.flatMap((d, i) => (d?.events || []).map((e) => daEvento(e, attive[i].id)).filter(Boolean));
    if (nuove.length) { unisci(nuove); quandoAggiorna?.(partite); }
  };
  const vicine = () => partite.some((p) => p.stato === "in" || (p.stato === "pre" && Math.abs(new Date(p.data) - Date.now()) < 3 * 36e5));
  if (quandoAggiorna) {
    const ciclo = () => { if (!document.hidden && vicine()) ricarica(); };
    setInterval(ciclo, 30000);
    document.addEventListener("visibilitychange", ciclo);
    ciclo();
  }
  return { partite, leghe: dati.leghe, generato: dati.generato };
}

// ---------- Classifiche ----------
// le zone arrivano da ESPN in inglese e con qualche colore scritto male ("##B5E7CE")
const ZONE_IT = {
  "Relegated": "Retrocessione", "Relegation": "Retrocessione", "Relegation playoff": "Spareggio retrocessione", "Relegation playoffs": "Spareggio retrocessione",
  "Promoted": "Promozione", "Promotion": "Promozione", "Promotion playoff": "Playoff promozione", "Promotion playoffs": "Playoff promozione", "Promotion Playoffs": "Playoff promozione",
  "Champions League group stage": "Champions League (fase a gironi)", "Champions League qualifying": "Preliminari di Champions League", "Europa League qualifying": "Preliminari di Europa League",
  "Conference League qualifying": "Preliminari di Conference League", "European playoffs": "Playoff per l'Europa", "Championship playoffs": "Playoff scudetto", "Eliminated": "Eliminate",
  "Qualifies for round of 16": "Ottavi di finale", "Qualifies for Round of 16": "Ottavi di finale", "Knockout phase playoffs - seeded": "Spareggi (teste di serie)", "Knockout phase playoffs - unseeded": "Spareggi (non teste di serie)",
  "Qualifies for KO Playoffs": "Spareggi", "Qualifies for playoffs": "Playoff", "Advances to Playoffs": "Playoff", "Qualifies for Sudamericana KO Playoffs": "Spareggi di Copa Sudamericana",
  "Qualifies for World Cup": "Mondiali", "Qualifies for World Cup playoffs": "Spareggi per i Mondiali", "Inter-confederation playoffs": "Spareggi intercontinentali", "Possible inter-confederation playoffs": "Possibili spareggi intercontinentali",
  "Four best runners-up to playoffs": "Le quattro migliori seconde ai playoff", "AFC playoff": "Spareggio asiatico",
  "Qualifies for MLS Cup Playoffs - Round One Best-of-3 series": "Playoff MLS (primo turno)", "Qualifies for MLS Cup Playoffs - Wild Card Matches": "Playoff MLS (wild card)",
  "Qualifies for playoffs + Concacaf W Champions Cup": "Playoff e Champions Cup femminile", "NWSL Shield; Qualifies for playoffs + Concacaf W Champions Cup": "NWSL Shield, playoff e Champions Cup femminile",
  "A, B: Relegation playoffs": "Lega A e B: spareggio retrocessione", "A, B: Relegation; C: Relegation or playoffs": "Lega A e B: retrocessione; Lega C: retrocessione o spareggio",
  "A: Qualifies for QFs; B-D: Promotion": "Lega A: quarti di finale; B-D: promozione", "A: Qualifies for QFs; B-D: Promotion playoffs": "Lega A: quarti di finale; B-D: playoff promozione",
};
export const coloreZona = (z) => { const c = String(z?.colore || "").replace(/^#+/, ""); return /^[0-9a-f]{6}$/i.test(c) ? "#" + c : ""; };

export function tabellaClassifica(gruppo, completa = true) {
  const zone = new Map(), penalita = [];
  const righe = gruppo.righe.map((r) => {
    const col = coloreZona(r.zona), zona = r.zona?.testo ? ZONE_IT[r.zona.testo] || r.zona.testo : "";
    if (zona && !zone.has(zona)) zone.set(zona, col || "#888");
    const bordo = col ? `style="border-left-color:${col}"` : "";
    // punti in meno di quelli fatti sul campo (3 a vittoria, 1 a pareggio): senza la nota la classifica sembrerebbe sbagliata
    const meno = [r.v, r.n, r.pt].every(Number.isFinite) ? 3 * r.v + r.n - r.pt : 0;
    if (meno > 0) penalita.push(`${esc(nomeIt(r.squadra))} −${meno}`);
    return `<tr><td class="pos" ${bordo}>${r.pos ?? ""}</td><td class="sq"><div class="sq-cella">${sqLink(r.squadra)}</div></td>
      <td>${r.g ?? ""}</td><td class="opz">${r.v ?? ""}</td><td class="opz">${r.n ?? ""}</td><td class="opz">${r.p ?? ""}</td><td class="opz">${r.gf ?? ""}</td><td class="opz">${r.gs ?? ""}</td>
      <td>${r.dr > 0 ? "+" : ""}${r.dr ?? ""}</td><td class="pt">${r.pt ?? ""}${meno > 0 ? "*" : ""}</td></tr>`;
  }).join("");
  const legenda = [...zone].map(([t, c]) => `<span><i style="background:${esc(c)}"></i>${esc(t)}</span>`).join("");
  return `<div class="tabella-wrap"><table class="classifica"><thead><tr><th class="pos">#</th><th class="sq" style="text-align:left">Squadra</th><th>G</th><th class="opz">V</th><th class="opz">N</th><th class="opz">P</th><th class="opz">GF</th><th class="opz">GS</th><th>DR</th><th>Pt</th></tr></thead><tbody>${righe}</tbody></table></div>
    ${completa && legenda ? `<div class="legenda">${legenda}</div>` : ""}${penalita.length ? `<p class="legenda">* Punti in meno di quelli fatti sul campo, di norma per penalizzazione: ${penalita.join(", ")}</p>` : ""}`;
}
// stemma del campionato: due versioni, la scheda giusta si sceglie col tema (vedi .lg-chiaro / .lg-scuro nel CSS)
export const logoLega = (l) => (l?.logo ? `<img class="lg lg-chiaro" src="${esc(l.logo)}" alt="" width="20" height="20" loading="lazy"><img class="lg lg-scuro" src="${esc(l.logo_scuro || l.logo)}" alt="" width="20" height="20" loading="lazy">` : "");
export { logoSq };
