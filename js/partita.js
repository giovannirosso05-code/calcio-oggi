import { aggiornatoIl, fetchJSON, esc, montaPagina, nomeIt, centroPartita } from "./common.js?v=26";
import { param, errore, stemma, linkSquadra, linkGiocatore , caricaFoto, paginaFoto } from "./schede.js?v=26";

montaPagina("partite.html");
const box = document.getElementById("scheda"), id = param("id");

// Disposizione in campo: portiere vicino alla propria porta, poi le file del modulo (es. 4-3-3); dentro ogni fila dall'alto in basso.
// La squadra di casa attacca verso destra, quella ospite verso sinistra (come nelle pagine delle probabili formazioni dei giornali).
// Posti di ESPN (formationPlace) per ogni modulo: file dalla difesa all'attacco, ognuna da sinistra a destra. Il portiere è sempre l'1.
// I numeri NON vanno in ordine dal fondo (nel 4-3-3 i centrali sono 6 e 5, il 4 è un mediano): la mappa è ricavata dai ruoli scritti nei dati.
const POSTI = {
  "4-2-3-1": [[3, 6, 5, 2], [4, 8], [11, 10, 7], [9]], "4-3-3": [[3, 6, 5, 2], [8, 4, 7], [11, 9, 10]], "4-4-2": [[3, 6, 5, 2], [11, 8, 4, 7], [9, 10]],
  "4-1-4-1": [[3, 6, 5, 2], [4], [11, 10, 8, 7], [9]], "4-4-1-1": [[3, 6, 5, 2], [11, 8, 4, 7], [10], [9]], "4-1-3-2": [[3, 6, 5, 2], [4], [11, 8, 7], [10, 9]],
  "4-3-1-2": [[3, 6, 5, 2], [11, 4, 7], [8], [10, 9]], "4-5-1": [[3, 6, 5, 2], [11, 8, 10, 4, 7], [9]], "4-2-2-2": [[3, 6, 5, 2], [8, 4], [11, 7], [9, 10]],
  "3-4-2-1": [[4, 5, 6], [3, 8, 7, 2], [11, 10], [9]], "3-5-2": [[4, 5, 6], [3, 8, 11, 7, 2], [9, 10]], "3-4-1-2": [[4, 5, 6], [3, 8, 7, 2], [9], [11, 10]],
  "3-4-3": [[4, 5, 6], [3, 8, 7, 2], [11, 9, 10]], "3-1-4-2": [[6, 4, 5], [8], [3, 11, 7, 2], [10, 9]], "3-5-1-1": [[4, 5, 6], [3, 8, 11, 7, 2], [10], [9]],
  "5-3-2": [[3, 4, 5, 6, 2], [11, 8, 7], [9, 10]], "5-4-1": [[3, 4, 5, 6, 2], [11, 10, 8, 7], [9]],
};
// null = modulo sconosciuto o posti mancanti: si mostra l'elenco, non posizioni inventate
function file(giocatori, modulo) {
  const righe = POSTI[modulo], per = new Map(giocatori.filter((p) => p.tit).map((p) => [Number(p.posto), p]));
  if (!righe || per.size !== 11 || ![...per.keys()].every((n) => n >= 1 && n <= 11)) return null;
  return [[1], ...righe].map((fila) => fila.map((n) => per.get(n)));
}
function disegna(righe, casa, sq) {
  const n = righe.length;
  return righe.map((fila, i) => fila.map((p, j) => {
    const x = (casa ? 6 : 94) + (casa ? 1 : -1) * (i * (40 / (n - 1)));            // 6%..46% per la casa, 94%..54% per gli ospiti
    const y0 = ((j + 0.5) / fila.length) * 100;
    const y = casa ? y0 : 100 - y0;                                                  // chi attacca a sinistra ha destra e sinistra invertite
    return `<a class="gioc ${casa ? "casa" : "ospite"}${p.fuori ? " fuori" : ""}"${p.fuori ? ' title="Espulso nell\'ultima partita: probabilmente squalificato"' : ""} style="--x:${x.toFixed(1)}%;--y:${y.toFixed(1)}%;--yv:${(100 - y).toFixed(1)}%" ${p.id ? `href="giocatore.html?id=${encodeURIComponent(p.id)}&squadra=${encodeURIComponent(sq)}"` : ""}><i>${esc(p.num || "")}</i><span>${p.fuori ? "⛔ " : ""}${esc(p.breve || p.nome).replace(/^(\S{1,3}\.) /, '<u class="ini">$1 </u>')}</span>${p.pct && p.pct < 90 ? `<em class="vp dubbio">${p.pct}%</em>` : ""}${p.min != null ? `<em class="vp${p.v == null ? " sv" : ""}">${p.v == null ? "S.V." : vt(p.v)}</em>` : ""}</a>`;
  }).join("")).join("");
}
const campoDoppio = (r1, r2, c1, c2) => `<div class="campo-scroll"><div class="campo-o">
  <div class="c-linee"><i class="c-centro"></i><i class="c-area sx"></i><i class="c-area dx"></i><i class="c-porta sx"></i><i class="c-porta dx"></i></div>
  ${disegna(r1, true, c1.id)}${disegna(r2, false, c2.id)}
  <b class="c-modulo sx">${esc(c1.modulo || "")}</b><b class="c-modulo dx">${esc(c2.modulo || "")}</b></div></div>`;
const elencoPanchina = (r, sq) => {
  const l = r.giocatori.filter((p) => !p.tit);
  return l.length ? `<ul class="liste">${l.map((p) => `<li>${p.num ? `<i class="num">${esc(p.num)}</i>` : ""}${linkGiocatore(p.id, esc(p.nome), sq)}${p.entra ? ' <span class="ev su" title="Entrato">↑</span>' : ""}</li>`).join("")}</ul>` : "";
};
// ---------- voti statistici (non pagelle di giornalisti): calcolati da gol, assist, tiri, parate, cartellini, risultato ----------
const vt = (v) => String(v).replace(".", ",");
function votiHtml(p, r1, r2) {
  const tutti = [[r1, p.casa], [r2, p.ospite]].flatMap(([r, s]) => r.giocatori.map((g) => ({ ...g, sq: s })));
  if (!tutti.some((g) => g.v != null)) return "";
  const con = tutti.filter((g) => g.v != null);
  const ord = [...con].sort((a, b) => b.v - a.v || b.min - a.min);
  const top = ord.slice(0, 2), flop = [...ord].reverse().filter((g) => g.min >= 30 && !top.includes(g)).slice(0, 2);
  const sorpresa = ord.find((g) => !g.tit && g.v >= 6.5 && !top.includes(g));
  const chip = (titolo, g, classe) => (g ? `<a class="voto-chip ${classe}" href="giocatore.html?id=${encodeURIComponent(g.id)}&squadra=${encodeURIComponent(g.sq.id)}"><small>${titolo}</small><b>${esc(g.nome)}</b><span>${vt(g.v)}</span></a>` : "");
  const evidenza = `<div class="voti-evidenza">${top.map((g) => chip("Top", g, "su")).join("")}${flop.map((g) => chip("Flop", g, "giu")).join("")}${chip("Sorpresa", sorpresa, "sorp")}</div>`;
  const colonna = (r, s) => `<div><h3 class="sotto">${esc(nomeIt(s))}</h3><ul class="voti">${[...r.giocatori].filter((g) => g.tit || g.min > 0).map((g) =>
    `<li><span>${g.num ? `<i class="num">${esc(g.num)}</i>` : ""}${linkGiocatore(g.id, esc(g.nome), s.id)}${g.tit ? "" : ' <small class="tenue">(entra)</small>'}${g.corretto ? ' <small class="tenue" title="Voto corretto a mano">✎</small>' : ""}</span><small>${g.min}'</small><b class="${g.v == null ? "sv" : g.v >= 7 ? "alto" : g.v < 6 ? "basso" : ""}">${g.v == null ? "S.V." : vt(g.v)}</b></li>`).join("")}</ul></div>`;
  return `<h2 class="section-title"><span>Voti</span></h2>${evidenza}<div class="due-colonne">${colonna(r1, p.casa)}${colonna(r2, p.ospite)}</div>
    <p class="tenue piccolo"><b>Voto calcolato dal sito</b>, da 4 a 9, con gol, assist, tiri in porta, parate, cartellini, gol subiti dalla difesa, risultato e minuti giocati. Non è la pagella di un giornalista e non vede ciò che le statistiche non registrano (ad esempio gli errori che portano al gol). Chi ha giocato 15 minuti o meno: S.V. (senza voto). ✎ = voto corretto a mano. <b>Voti a scopo divertente, non vogliono offendere nessuno.</b></p>`;
}
const titolariTesto = (r, sq) => `<ul class="liste">${r.giocatori.filter((p) => p.tit).map((p) => `<li>${p.num ? `<i class="num">${esc(p.num)}</i>` : ""}${linkGiocatore(p.id, esc(p.nome), sq)}</li>`).join("")}</ul>`;

(async () => {
  if (!id) return errore(box, "Partita non indicata.");
  const [pa, det] = await Promise.all([fetchJSON("data/partite.json"), fetchJSON("data/dettagli.json").catch(() => null)]);
  const p = pa.partite.find((x) => String(x.id) === String(id));
  if (!p) return errore(box, "Non trovo questa partita: dopo qualche giorno escono dall'archivio del sito.");
  const d = det?.partite?.[id];
  const lega = pa.leghe.find((l) => l.id === p.lega);
  document.title = `${p.casa.nome} – ${p.ospite.nome}: formazioni e cronaca — Calcio Oggi`;

  const lato = (s) => `<div class="m-sq">${stemma(s.logo, 64)}${linkSquadra(s.id, `<b>${esc(nomeIt(s))}</b>`)}</div>`;
  const centro = centroPartita(p);
  const dataTesto = new Intl.DateTimeFormat("it-IT", { timeZone: "Europe/Rome", weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }).format(new Date(p.data));
  const testa = `<div class="match-testa"><p class="tenue">${esc(lega?.nome || "")}${(d?.stadio || p.stadio) ? " · " + esc(d?.stadio || p.stadio) : ""} · ${esc(dataTesto)}</p>
    <div class="match-riga">${lato(p.casa)}<div class="m-punti"><b>${esc(centro.testo)}</b><small>${esc(centro.sotto)}</small></div>${lato(p.ospite)}</div></div>`;

  // cronaca: una colonna per squadra (gol, cartellini, cambi), ognuna con la sua testata
  let cronaca = "";
  const riga = (k) => {
    const t = k.t, a = k.chi?.[0]?.nome || "", b = k.chi?.[1]?.nome || "";
    const classe = /penalty---(missed|saved)/.test(t) ? "errore" : /goal|penalty---scored|own/.test(t) ? "gol" : /yellow/.test(t) ? "giallo" : /red/.test(t) ? "rosso" : "cambio";
    const icona = classe === "errore" ? "❌" : classe === "gol" ? "⚽" : classe === "giallo" ? '<u class="cart g"></u>' : classe === "rosso" ? '<u class="cart r"></u>' : "🔁";
    const testo = classe === "cambio" ? `<b>${esc(a)}</b><small>entra al posto di ${esc(b)}</small>` : `<b>${esc(a)}</b>${classe === "errore" ? `<small>rigore ${/saved/.test(t) ? "parato" : "sbagliato"}</small>` : /own/.test(t) ? "<small>autogol</small>" : /penalty/.test(t) ? "<small>su rigore</small>" : b && classe === "gol" ? `<small>assist ${esc(b)}</small>` : ""}`;
    return `<li class="ev-${classe}"><span class="min">${esc(k.min)}</span><span class="ic">${icona}</span><span class="tx">${testo}</span></li>`;
  };
  const colonna = (s, gol) => {
    const mie = (d?.eventi || []).filter((k) => String(k.sq) === String(s.id));
    return `<section class="cron-sq"><header>${stemma(s.logo, 44)}<div><b>${esc(nomeIt(s))}</b><small>${gol} ${gol === 1 ? "gol" : "gol"}</small></div></header>
      ${mie.length ? `<ul>${mie.map(riga).join("")}</ul>` : `<p class="tenue vuoto-c">Nessun evento.</p>`}</section>`;
  };
  if (d?.eventi?.length) {
    cronaca = `<h2 class="section-title"><span>Cronaca</span></h2><div class="due-colonne cron">${colonna(p.casa, p.casa.gol ?? 0)}${colonna(p.ospite, p.ospite.gol ?? 0)}</div>`;
  } else if (p.gol?.length) {
    cronaca = `<h2 class="section-title"><span>Marcatori</span></h2><ul class="cronaca">${p.gol.map((g) => `<li><span class="min">${esc(g.minuto)}</span><span>⚽</span><span>${esc(g.marcatore)}${g.rigore ? " (rig.)" : ""}${g.autogol ? " (aut.)" : ""}</span><small></small></li>`).join("")}</ul>`;
  }

  // statistiche a confronto
  const NOMI = { possessionPct: "Possesso palla %", totalShots: "Tiri", shotsOnTarget: "Tiri in porta", wonCorners: "Calci d'angolo", foulsCommitted: "Falli", yellowCards: "Gialli", redCards: "Rossi", offsides: "Fuorigioco", saves: "Parate" };
  const s1 = d?.stat?.find((x) => String(x.sq) === String(p.casa.id)), s2 = d?.stat?.find((x) => String(x.sq) === String(p.ospite.id));
  const righeS = s1 && s2 ? Object.entries(NOMI).filter(([n]) => s1[n] != null && s2[n] != null).map(([n, e]) => `<div class="conf"><b>${esc(s1[n])}</b><span>${e}</span><b>${esc(s2[n])}</b></div>`) : [];
  const tuttiZero = s1 && s2 && Object.keys(NOMI).every((n) => !Number(s1[n]) && !Number(s2[n]));   // ESPN a volte manda solo zeri: meglio niente che dati falsi
  const stat = righeS.length && !tuttiZero && p.stato !== "pre" ? `<h2 class="section-title"><span>Statistiche</span></h2><div class="confronti">${righeS.join("")}</div>` : "";

  // formazioni: ufficiali se ci sono, altrimenti le probabili di un sito specializzato (fetch_probabili.py), con fonte e link
  const corr = (await fetchJSON("data/pagella-correzioni.json").catch(() => ({})))[id] || {};
  for (const r of d?.rose || []) for (const g of r.giocatori) if (g.min > 15 && corr[g.id] != null) { g.v = Math.max(4, Math.min(9, Number(corr[g.id]))); g.corretto = true; }
  const uff = d?.rose ? [p.casa, p.ospite].map((s) => d.rose.find((r) => String(r.sq) === String(s.id))) : [];
  const ha = (r) => r && r.giocatori.some((x) => x.tit);
  let forma;
  if (ha(uff[0]) && ha(uff[1])) {
    const [r1, r2] = uff;
    const f1 = file(r1.giocatori, r1.modulo), f2 = file(r2.giocatori, r2.modulo);
    forma = `<div class="forma-testa"><span>${stemma(p.casa.logo, 26)} ${esc(nomeIt(p.casa))} ${r1.modulo ? "· " + esc(r1.modulo) : ""}</span><span>${esc(nomeIt(p.ospite))} ${r2.modulo ? "· " + esc(r2.modulo) : ""} ${stemma(p.ospite.logo, 26)}</span></div>`
      + (f1 && f2 ? campoDoppio(f1, f2, { id: p.casa.id, modulo: r1.modulo }, { id: p.ospite.id, modulo: r2.modulo }) : `<div class="due-colonne"><div>${titolariTesto(r1, p.casa.id)}</div><div>${titolariTesto(r2, p.ospite.id)}</div></div>`)
      + `<div class="due-colonne"><div><h3 class="sotto">Panchina ${esc(nomeIt(p.casa))}</h3>${elencoPanchina(r1, p.casa.id)}</div><div><h3 class="sotto">Panchina ${esc(nomeIt(p.ospite))}</h3>${elencoPanchina(r2, p.ospite.id)}</div></div>`;
  } else {
    const prob = p.stato === "pre" ? await fetchJSON("data/probabili.json").catch(() => null) : null, pr = prob?.partite?.[id];
    if (pr) {
      const ballottaggi = (x, s) => `<div><h3 class="sotto">Ballottaggi ${esc(nomeIt(s))}</h3><ul class="ballottaggi">${x.ballottaggi.length ? x.ballottaggi.map((b) => `<li>${esc(b)}</li>`).join("") : "<li>Nessun dubbio segnalato</li>"}</ul></div>`;
      forma = `<p class="avviso">Le <b>probabili formazioni</b> di <a class="lk" href="${esc(prob.url)}" target="_blank" rel="noopener">${esc(prob.fonte)}</a>, lette ${esc(aggiornatoIl(prob.generato).replace(/^Aggiornato /i, ""))}. In giallo chi è in dubbio, con la percentuale di partire titolare. Le ufficiali arrivano circa un'ora prima della partita.</p>
        <div class="forma-testa"><span>${stemma(p.casa.logo, 26)} ${esc(nomeIt(p.casa))} · ${esc(pr.casa.modulo)}</span><span>${esc(nomeIt(p.ospite))} · ${esc(pr.ospite.modulo)} ${stemma(p.ospite.logo, 26)}</span></div>`
        + campoDoppio(pr.casa.righe, pr.ospite.righe, { id: p.casa.id, modulo: pr.casa.modulo }, { id: p.ospite.id, modulo: pr.ospite.modulo })
        + `<div class="due-colonne">${ballottaggi(pr.casa, p.casa)}${ballottaggi(pr.ospite, p.ospite)}</div>`;
    } else forma = `<div class="vuoto">${p.stato === "pre" ? "Le formazioni ufficiali arrivano circa un'ora prima del calcio d'inizio. Le probabili ci sono solo per la Serie A." : "Per questa partita non ho le formazioni."}</div>`;
  }
  const voti = d && p.stato === "post" && ha(uff[0]) && ha(uff[1]) ? votiHtml(p, uff[0], uff[1]) : "";
  box.innerHTML = testa + cronaca + stat + `<h2 class="section-title"><span>Formazioni</span></h2>` + forma + voti;
})().catch(() => errore(box));
