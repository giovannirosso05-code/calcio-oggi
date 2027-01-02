"""Probabili formazioni della Serie A dalla pagina pubblica di SOS Fanta (fonte citata e collegata nel sito).
Si prendono solo i fatti: modulo, undici, percentuali, ballottaggi. Una lettura all'ora al massimo.
Se la pagina cambia o una squadra non torna (11 nomi e modulo da 10), quella partita resta senza probabili: niente dati inventati."""
import html
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fetch_allenatori import ALIAS, norma

DATA = Path(__file__).parent / "data"
URL = "https://www.sosfanta.com/lista-formazioni/probabili-formazioni-serie-a/"
LEGA = "ita.1"


def pulito(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def voci(ul):
    """[(nome, percentuale)] di una colonna"""
    esce = []
    for li in re.findall(r"<li\b.*?</li>", ul, flags=re.S):
        m = re.match(r"(?:(\d+)% )?(.+)", pulito(li))
        if m:
            esce.append((m.group(2), int(m.group(1)) if m.group(1) else None))
    return esce


def trova(nome, rosa):
    """giocatore della rosa con quel cognome; l'eventuale iniziale ("Rodriguez Ju.") serve a distinguere gli omonimi. None se resta un dubbio."""
    parti = nome.split()
    iniz = norma(parti.pop().rstrip(".")) if len(parti) > 1 and parti[-1].endswith(".") else ""
    cerca = norma(" ".join(parti))
    if not cerca:
        return None
    giusti = [g for g in rosa if norma(g["nome"]) == cerca] or [g for g in rosa if (" " + norma(g["nome"])).endswith(" " + cerca)] \
        or [g for g in rosa if f" {cerca} " in f" {norma(g['nome'])} "]
    if iniz and len(giusti) > 1:
        giusti = [g for g in giusti if norma(g["nome"]).startswith(iniz)]
    return giusti[0] if len(giusti) == 1 else None


def squadra(modulo, titolari, ballottaggi, rosa):
    righe = [int(x) for x in modulo.split("-")]
    if len(titolari) != 11 or sum(righe) != 10:
        return None
    gioc = []
    for nome, pct in titolari:
        g = trova(nome, rosa) or {}
        gioc.append({"id": g.get("id"), "nome": g.get("nome") or nome, "breve": nome, "num": g.get("num") or "", "pct": pct})
    # la fonte elenca portiere, poi ogni reparto da destra a sinistra; il sito disegna da sinistra a destra
    campo, i = [[gioc[0]]], 1
    for n in righe:
        campo.append(gioc[i:i + n][::-1])
        i += n
    return {"modulo": modulo, "righe": campo, "ballottaggi": [re.sub(r"(\d+)% - (\d+)% (.+?) - (.+)", r"\3 \1% - \4 \2%", b) for b in ballottaggi]}


def main():
    ora = datetime.now(timezone.utc)
    file = DATA / "probabili.json"
    try:                                     # avviato a mano da GitHub: rilegge subito
        vecchio = json.loads(file.read_text(encoding="utf-8"))
        if os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch" and ora - datetime.fromisoformat(vecchio["generato"]) < timedelta(minutes=55):
            return print("probabili.json: letto da meno di un'ora, salto")
    except (OSError, ValueError, KeyError):
        pass
    with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        pagina = r.read().decode("utf-8", "ignore")
    squadre = json.loads((DATA / "squadre" / f"{LEGA}.json").read_text(encoding="utf-8"))["squadre"]
    per_nome = {norma(s["nome"]): s for s in squadre}
    partite = [p for p in json.loads((DATA / "partite.json").read_text(encoding="utf-8"))["partite"] if p["lega"] == LEGA]
    esce, senza = {}, []
    for a in re.findall(r"<article\b[^>]*data-match-id=.*?</article>", pagina, flags=re.S):
        nomi = [pulito(x) for x in re.findall(r"<h2\b.*?</h2>", a, flags=re.S)]
        quando = re.search(r'datetime="([^"]+)"', a)
        moduli = re.findall(r">\s*(\d(?:-\d)+)\s*<", a)
        sq = [per_nome.get(norma(n)) or per_nome.get(norma(ALIAS.get(norma(n), ""))) for n in nomi]
        if len(nomi) != 2 or not quando or len(moduli) != 2 or not all(sq):
            print("saltata:", nomi, moduli)
            continue
        inizio = datetime.fromisoformat(quando.group(1).replace("Z", "+00:00"))
        # stessa partita e stessa giornata: una pagina rimasta indietro non deve finire sulla gara di ritorno
        p = next((p for p in partite if str(p["casa"]["id"]) == str(sq[0]["id"]) and str(p["ospite"]["id"]) == str(sq[1]["id"])
                  and abs(datetime.fromisoformat(p["data"].replace("Z", "+00:00")) - inizio) < timedelta(days=2)), None)
        if not p:
            continue
        sezioni = {pulito(re.search(r"<h3\b.*?</h3>", s, flags=re.S).group(0)): re.findall(r"<ul\b.*?</ul>", s, flags=re.S)
                   for s in re.findall(r"<section\b.*?</section>", a, flags=re.S) if "<h3" in s}
        tit = sezioni.get("Titolari", [])
        ball = [[pulito(li) for li in re.findall(r"<li\b.*?</li>", u, flags=re.S)] for u in sezioni.get("Ballottaggi", [])]
        if len(tit) != 2:
            continue
        ball = ball if len(ball) == 2 else [[], []]
        due = [squadra(moduli[k], voci(tit[k]), ball[k], sq[k]["giocatori"]) for k in (0, 1)]
        if all(due):
            esce[p["id"]] = {"casa": due[0], "ospite": due[1]}
            senza += [(sq[k]["nome"], g["nome"]) for k in (0, 1) for r in due[k]["righe"] for g in r if not g["id"]]
        else:
            print("incompleta:", nomi, moduli)
    if not esce:
        raise SystemExit("Nessuna probabile letta: il file precedente resta.")
    file.write_text(json.dumps({"generato": ora.isoformat(), "fonte": "SOS Fanta", "url": URL, "partite": esce}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"probabili.json: {len(esce)} partite; giocatori non abbinati alla rosa: {senza}")


if __name__ == "__main__":
    main()
