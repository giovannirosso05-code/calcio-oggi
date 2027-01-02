"""Allenatori attuali dei campionati principali, presi dalla tabella "Allenatori" della pagina di stagione su it.wikipedia.
(Wikidata resta indietro di mesi sui cambi di panchina.) Una sola richiesta per tutti i campionati.
Se una squadra non si abbina con certezza, resta senza nome: meglio niente che un nome sbagliato."""
import json
import re
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(__file__).parent / "data"
TITOLI = {"ita.1": "Serie A {s}", "ita.2": "Serie B {s}", "eng.1": "Premier League {s}", "esp.1": "Primera División {s} (Spagna)",
          "ger.1": "Fußball-Bundesliga {s}", "fra.1": "Ligue 1 {s}"}
# nome su Wikipedia (normalizzato) -> nome ESPN (normalizzato), solo dove non basta il confronto diretto
ALIAS = {"inter": "internazionale", "verona": "hellas verona", "betis": "real betis", "siviglia": "sevilla", "barcellona": "barcelona",
         "athletic bilbao": "athletic", "deportivo a coruna": "deportivo", "maiorca": "mallorca", "colonia": "cologne", "bayern monaco": "bayern munich",
         "friburgo": "freiburg", "amburgo": "hamburg", "magonza": "mainz", "stoccarda": "stuttgart", "lipsia": "leipzig", "rb lipsia": "leipzig",
         "union berlino": "union berlin", "augusta": "augsburg", "werder brema": "werder bremen", "eintracht francoforte": "eintracht frankfurt",
         "borussia m gladbach": "borussia monchengladbach", "b monchengladbach": "borussia monchengladbach", "b dortmund": "borussia dortmund",
         "bayer leverkusen": "bayer leverkusen", "hoffenheim": "hoffenheim", "marsiglia": "marseille", "lione": "lyon", "lilla": "lille", "olympique lione": "lyon", "olympique marsiglia": "marseille", "nizza": "nice",
         "strasburgo": "strasbourg", "tolosa": "toulouse", "rennes": "stade rennais", "paris sg": "paris saint germain", "psg": "paris saint germain",
         "leeds utd": "leeds united", "manchester utd": "manchester united", "newcastle utd": "newcastle united", "tottenham": "tottenham hotspur",
         "brighton": "brighton hove albion", "brighton hove": "brighton hove albion", "wolverhampton": "wolverhampton wanderers", "west ham utd": "west ham united"}
SIGLE = {"ac", "as", "us", "fc", "afc", "sc", "sv", "tsg", "vfb", "vfl", "rb", "aj", "1", "07", "04", "club", "cf", "ssc", "calcio"}


def norma(nome):
    nome = unicodedata.normalize("NFKD", nome.replace("ß", "ss").replace("ø", "o")).encode("ascii", "ignore").decode().lower()
    return " ".join(p for p in re.sub(r"[^a-z0-9]+", " ", nome).split() if p not in SIGLE)


def testo(s):
    """toglie riferimenti, bandierine e link del wikitesto"""
    s = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"<small>.*?</small>", "", s, flags=re.S)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\(\d+ª[^)]*\)", "", s)          # "(12ª-)": giornate in carica, a volte scritte senza <small>
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    return re.sub(r"'{2,}", "", s)


def tabella(pagina):
    """[(squadra, allenatore attuale)] dalla prima tabella con la colonna Allenatore: in ogni cella l'ultimo nome è quello in carica"""
    for tab in re.findall(r"\{\|.*?\n\|\}", pagina, flags=re.S):
        if not re.search(r"^!.*Allenatore", tab, flags=re.M):
            continue
        tab = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", tab, flags=re.S)
        esce = []
        for riga in re.split(r"\n\|-[^\n]*", tab)[1:]:
            celle = [re.sub(r"^[^|\[{]*\|(?!\|)", "", c) if re.match(r"\s*\w+=", c) else c for c in re.split(r"(?:^|\n)\|(?!\})|\|\|", riga) if c.strip()]
            if len(celle) < 2:
                continue
            nomi = [n.strip() for n in re.split(r"<br\s*/?>", testo(celle[1])) if re.sub(r"<[^>]+>", "", n).strip()]
            if nomi:
                esce.append((testo(celle[0]).strip(), re.sub(r"<[^>]+>", "", nomi[-1]).strip()))
        if esce:
            return esce
    return []


def main():
    ora = datetime.now(timezone.utc)
    anno = ora.year if ora.month >= 7 else ora.year - 1
    titoli = {t.format(s=f"{anno}-{anno + 1}"): lega for lega, t in TITOLI.items()}
    url = "https://it.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "format": "json", "formatversion": 2, "titles": "|".join(titoli)})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
        pagine = json.load(r)["query"]["pages"]
    file = DATA / "allenatori_attuali.json"
    try:
        nomi = json.loads(file.read_text(encoding="utf-8"))["nomi"]
    except (OSError, ValueError, KeyError):
        nomi = {}
    for p in pagine:
        lega = titoli.get(p["title"])
        righe = tabella(p["revisions"][0]["slots"]["main"]["content"]) if lega and p.get("revisions") else []
        squadre = {norma(s["nome"]): s["id"] for s in json.loads((DATA / "squadre" / f"{lega}.json").read_text(encoding="utf-8"))["squadre"]} if lega else {}
        nuovi, fuori = {}, []
        for sq, all_ in righe:
            n = norma(sq)
            i = squadre.get(n) or squadre.get(norma(ALIAS.get(n, "")))
            if i and re.fullmatch(r"[^\W\d_][\w .'’\-]{3,40}", all_):
                nuovi[i] = all_
            else:
                fuori.append((sq, all_))
        for i in squadre.values():            # chi non si abbina più perde il nome vecchio, ma solo se la pagina è stata letta davvero
            if len(nuovi) >= len(squadre) * 0.7:
                nomi.pop(i, None)
        nomi.update(nuovi)
        print(p["title"], f"{len(nuovi)}/{len(squadre)}", "non abbinati:", fuori, "senza:", [k for k, v in squadre.items() if v not in nuovi])
    file.write_text(json.dumps({"generato": ora.isoformat(), "fonte": "it.wikipedia.org", "nomi": nomi}, ensure_ascii=False, indent=0), encoding="utf-8")


if __name__ == "__main__":
    main()
