import { coloreZona, fetchJSON, esc, montaPagina, partiteLive, giornoRoma, oggiRoma, dataLunga, dataBreve, aggiornatoIl, messaggioErrore,
  elencoPerLega, logoSq, spostaGiorno, nomeIt, sospensione, centroPartita, marcatori } from "./common.js?v=25";

montaPagina("index.html");

const MAX_RECENTI = 12;
let tutteRecenti = false;

let classifiche = [];
let altriAperti = false;   // "Altri campionati" resta come l'hai lasciato anche quando i punteggi si aggiornano

// campionati che interessano di più a chi legge in Italia: gli altri stanno chiusi sotto
const GRANDI = new Set(["eng.1", "esp.1", "ger.1", "fra.1"]);
const primoPiano = (l) => ["Italia", "Coppe europee"].includes(l?.gruppo) || GRANDI.has(l?.id) || /^(fifa\.world|uefa\.(euro|nations))/.test(l?.id || "");

function conAltri(partite, leghe) {
  const info = new Map(leghe.map((l) => [l.id, l]));
  const su = partite.filter((p) => primoPiano(info.get(p.lega))), giu = partite.filter((p) => !primoPiano(info.get(p.lega)));
  if (!su.length || !giu.length) return elencoPerLega(partite, leghe);
  return `${elencoPerLega(su, leghe)}<details class="altri-campionati"${altriAperti ? " open" : ""}><summary>Altri campionati: ${giu.length} ${giu.length === 1 ? "partita" : "partite"}</summary>${elencoPerLega(giu, leghe)}</details>`;
}

// Partita principale: il campionato più importante di oggi e, lì dentro, le due squadre messe meglio in classifica
function disegnaBig(deOggi, leghe) {
  const box = document.getElementById("big");
  const info = new Map(leghe.map((l, i) => [l.id, { ...l, i }]));
  const posto = (p, s) => classifiche.find((c) => c.lega === p.lega)?.gruppi.flatMap((g) => g.righe).find((r) => String(r.squadra.id) === String(s.id));
  const somma = (p) => (posto(p, p.casa)?.pos ?? 50) + (posto(p, p.ospite)?.pos ?? 50);
  const turno = { in: 0, pre: 1, post: 2 };
  const buone = deOggi.filter((p) => primoPiano(info.get(p.lega)) && !sospensione(p));
  const p = buone.sort((a, b) => (info.get(a.lega).i - info.get(b.lega).i) || (turno[a.stato] - turno[b.stato]) || (somma(a) - somma(b)))[0];
  box.hidden = !p;
  if (!p) return null;
  const c = centroPartita(p);
  const lato = (s) => { const r = posto(p, s); return `<div class="big-sq">${s.logo ? `<img src="${esc(s.logo)}" alt="" width="76" height="76">` : ""}<b>${esc(nomeIt(s))}</b>${r ? `<small>${r.pos}ª, ${r.pt} ${r.pt === 1 ? "punto" : "punti"}</small>` : ""}</div>`; };
  box.innerHTML = `<a class="big${p.stato === "in" ? " live" : ""}" href="partita.html?id=${encodeURIComponent(p.id)}&lega=${encodeURIComponent(p.lega)}">
    <div class="big-lega">${esc(info.get(p.lega).nome)}${p.stadio ? `, ${esc(p.stadio)}` : ""}</div>
    <div class="big-riga">${lato(p.casa)}<div class="big-centro"><b>${esc(c.testo)}</b><small>${esc(c.sotto || "oggi")}</small></div>${lato(p.ospite)}</div>
    ${p.stato !== "pre" ? marcatori(p) : ""}</a>`;
  return p;
}

function disegna(partite, leghe) {
  const oggi = oggiRoma();
  const deOggi = partite.filter((p) => p.stato === "in" || giornoRoma(p.data) === oggi);
  const inCorso = partite.filter((p) => p.stato === "in");

  const n = deOggi.length;
  document.getElementById("conteggio").textContent = n ? `${n === 1 ? "Una partita" : `${n} partite`} oggi${inCorso.length ? `, ${inCorso.length} in corso adesso` : ""}.` : "Oggi non si gioca.";
  const big = disegnaBig(deOggi, leghe);

  const boxLive = document.getElementById("blocco-live");
  const altreLive = inCorso.filter((p) => p.id !== big?.id);   // quella principale è già in cima
  boxLive.hidden = !altreLive.length;
  document.getElementById("live").innerHTML = altreLive.length ? elencoPerLega(altreLive, leghe) : "";

  // Partite di oggi; se oggi non c'è niente, il primo giorno con partite
  const boxOggi = document.getElementById("oggi");
  const titolo = document.getElementById("titolo-oggi");
  const daGiocare = deOggi.filter((p) => p.stato !== "in");
  if (deOggi.length) {
    titolo.textContent = "Partite di oggi";
    boxOggi.innerHTML = daGiocare.length ? conAltri(daGiocare, leghe) : `<div class="vuoto">Le partite di oggi sono tutte in campo: le trovi qui sopra.</div>`;
  } else {
    const prossime = partite.filter((p) => p.stato === "pre").sort((a, b) => (a.data < b.data ? -1 : 1));
    if (prossime.length) {
      const g = giornoRoma(prossime[0].data);
      titolo.textContent = `Prossime partite · ${dataLunga(prossime[0].data)}`;
      boxOggi.innerHTML = conAltri(prossime.filter((p) => giornoRoma(p.data) === g), leghe);
    } else boxOggi.innerHTML = `<div class="vuoto">Nessuna partita nei dati disponibili.</div>`;
  }

  // Risultati degli ultimi 2 giorni (esclusi quelli di oggi già sopra)
  const da = spostaGiorno(oggi, -2);
  const idOggi = new Set(deOggi.map((p) => p.id));
  const recenti = partite.filter((p) => p.stato === "post" && giornoRoma(p.data) >= da && giornoRoma(p.data) <= oggi && !/cancel|postpon/i.test(p.dettaglio || "") && !idOggi.has(p.id)).sort((a, b) => (a.data < b.data ? 1 : -1));
  // i 12 in vista sono i più importanti per un pubblico italiano (ordine delle competizioni nei dati), poi i più recenti
  const peso = new Map(leghe.map((l, i) => [l.id, i]));
  const perImportanza = [...recenti].sort((a, b) => ((peso.get(a.lega) ?? 999) - (peso.get(b.lega) ?? 999)) || (a.data < b.data ? 1 : -1));
  const mostra = tutteRecenti ? recenti : perImportanza.slice(0, MAX_RECENTI);
  const box = document.getElementById("recenti");
  box.innerHTML = recenti.length
    ? elencoPerLega(mostra, leghe, { conGiorno: true }) + (recenti.length > MAX_RECENTI ? `<p><button type="button" class="pill" id="piu">${tutteRecenti ? "Mostra meno" : `Mostra tutti (${recenti.length})`}</button></p>` : "")
    : `<div class="vuoto">Nessun risultato recente.</div>`;
  document.getElementById("piu")?.addEventListener("click", () => { tutteRecenti = !tutteRecenti; disegna(partite, leghe); });
}

async function avvia() {
  let leghe = [];
  let ultime = [];
  const ridisegna = () => disegna(ultime, leghe);
  const { partite, leghe: l, generato } = await partiteLive((agg) => { ultime = agg; if (leghe.length) ridisegna(); });
  leghe = l; ultime = ultime.length ? ultime : partite;
  document.getElementById("oggi").addEventListener("toggle", (e) => { if (e.target.matches(".altri-campionati")) altriAperti = e.target.open; }, true);
  document.getElementById("agg").textContent = aggiornatoIl(generato);
  ridisegna();

  // Box laterali: errori qui non devono rompere la home
  fetchJSON("data/classifiche.json").then((d) => {
    classifiche = d.classifiche;
    ridisegna();
    const sa = classifiche.find((c) => c.lega === "ita.1");
    const righe = sa?.gruppi[0]?.righe || [];
    document.getElementById("mini-serie-a").innerHTML = righe.length ? righe.map((r) => `<a class="riga-mini" href="squadra.html?id=${encodeURIComponent(r.squadra.id)}"${coloreZona(r.zona) ? ` style="--zona:${coloreZona(r.zona)}"` : ""}><span class="pos">${r.pos}</span>${logoSq(r.squadra)}<span>${esc(nomeIt(r.squadra))}</span><span class="pt">${r.pt}</span></a>`).join("") : `<div class="vuoto" style="margin:0 16px 8px">Classifica non disponibile.</div>`;
  }).catch(() => messaggioErrore(document.getElementById("mini-serie-a")));

  fetchJSON("data/rassegna.json").then(({ articoli }) => {
    const limite = Date.now() - 72 * 36e5;
    const freschi = articoli.filter((a) => new Date(a.pubblicato).getTime() >= limite).sort((a, b) => (a.pubblicato < b.pubblicato ? 1 : -1)).slice(0, 6);
    document.getElementById("mini-notizie").innerHTML = freschi.length
      ? freschi.map((n) => `<a class="notizia" href="${esc(n.url)}" target="_blank" rel="noopener noreferrer"><b>${esc(n.titolo)}</b><small><span class="fonte">${esc(n.fonte)}</span> · ${esc(dataBreve(n.pubblicato))}</small></a>`).join("")
      : `<div class="vuoto" style="margin-bottom:8px">Nessuna notizia recente.</div>`;
  }).catch(() => messaggioErrore(document.getElementById("mini-notizie")));
}

avvia().catch((e) => { console.error(e); document.querySelectorAll("[data-carica]").forEach((el) => messaggioErrore(el)); });
