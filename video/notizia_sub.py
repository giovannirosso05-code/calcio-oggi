"""Video "ULTIM'ORA" di Calcio Oggi, lo stesso sistema di GP Oggi e MMA Oggi: la notizia si racconta (non si legge la fonte),
con la foto del protagonista a tutto schermo, striscia col titolo, etichetta col nome, sottotitoli a pezzetti sincronizzati
parola per parola e domanda finale per i commenti.

Uso:  python -m video.notizia_sub spec.json uscita.mp4

spec.json:
{ "serie": "Serie A", "titolo_breve": "…", "fonte": "TMW", "velocita": "+38%",
  "scene": [ {"foto": "Lautaro Martinez", "testo": "…", "nome": "LAUTARO MARTINEZ" (opzionale), "hook": true, "hook_titolo": "…" (solo la prima)}, … ],
  "finale": {"foto": "Inter", "domanda": "…?"} }
Per spostare la foto nel riquadro: "pos": "0%" (0% = parte alta della foto) in una scena.
Nel testo: *parole* = gialle, [parole] = nel colore del marchio (nomi). Ogni fatto deve venire dall'articolo, con parole proprie.
Le foto sono solo di calciatori, allenatori, arbitri e squadre verificati su Wikidata, con licenza libera e credito nel video (video/foto.py).
"""
import asyncio
import base64
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from video.immagini import componi
from video.voce import crea_audio_con_tempi

QUI = Path(__file__).resolve().parent
FONT = QUI / "fonts"
LOGO = QUI.parent / "img" / "logo-orizzontale.png"
LOGO_Q = QUI.parent / "img" / "logo-quadrato.png"   # il logo del profilo (pallone nella porta), in alto in tutti i video
W, H = 1080, 1920
COL, TXT, NOM, GIALLO = "#2bd96b", "#14171c", "#7ff0a8", "#ffd21f"   # colore del marchio, testo sui box, nomi, parole chiave
RALLENTA = 0.97   # tutte le voci 3% più lente, come in GP Oggi
b64 = lambda p: base64.b64encode(Path(p).read_bytes()).decode()
esc = html.escape


class NessunaFoto(Exception):
    """Nessuna scena ha una foto pertinente: il video non si fa (mai una faccia a caso)."""


# Come la voce deve dire alcuni nomi e sigle (i sottotitoli restano scritti giusti). Si allunga col tempo.
PRONUNCIA = {"Marseille": "Marsiglia", "Lyon": "Lione", "Nice": "Nizza", "Crystal": "Crìstal", "Palace": "Pàlis", "Bournemouth": "Bornmuth", "Brighton": "Braiton", "Leeds": "Lìds", "Auxerre": "Osèr", "Rennes": "Rèn", "Lorient": "Lorià", "Angers": "Anjè", "Hoffenheim": "Hòffenhaim", "Freiburg": "Fraiburg", "Gladbach": "Gladbac", "Leverkusen": "Lèverkusen", "Havre": "Avr", "Krösche": "Krèusce", "Krosche": "Krèusce", "Kroesche": "Krèusce", "Peque": "Pèke", "Gonçalo": "Gonsàlo", "Como": "Còmo", "VAR": "Var", "UEFA": "Uefa", "FIGC": "F I G C", "Kvaratskhelia": "Kvaratskèlia", "Dumfries": "Dumfrìs", "PSG": "Pi Esse Gi", "Bodø": "Bòdo", "Slovan": "Slòvan", "Fenerbahçe": "Fenerbàce"}


def pronuncia(parola):
    nuda = parola.strip(".,:;!?'\"…«»")
    return parola.replace(nuda, PRONUNCIA[nuda]) if nuda in PRONUNCIA else parola


def token(testo):
    """[(parola, 'g'|'s'|'')] da un testo con *gialle* e [nomi]; il testo da pronunciare è senza segni."""
    testo = re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", " a ", testo)   # «1-0» la voce lo legge «uno trattino zero»: «1 a 0» diventa «uno a zero»
    out = []
    for m in re.finditer(r"\*(.+?)\*|\[(.+?)\]|([^*\[\]]+)", testo):
        if m.group(1):
            out += [(w, "g") for w in m.group(1).split()]
        elif m.group(2):
            out += [(w, "s") for w in m.group(2).split()]
        else:
            out += [(w, "") for w in m.group(3).split()]
    # un segno di punteggiatura da solo non è una parola: va attaccato a quella prima, altrimenti i sottotitoli scalano di un posto
    res = []
    for w, fl in out:
        if res and not any(c.isalnum() for c in w):
            res[-1] = (res[-1][0] + w, res[-1][1])
        else:
            res.append((w, fl))
    return res


def durata(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout)


def rallenta(velocita):
    pct = int(re.sub(r"[^\d-]", "", str(velocita)) or 0)
    return f"{round((1 + pct / 100) * RALLENTA * 100 - 100):+d}%"


def _tempi_stimati(testo, uscita):
    """Le voci di riserva non danno i tempi delle parole: si stimano in proporzione alla lunghezza."""
    tot = durata(uscita)
    parole = testo.split()
    pesi = [len(w) + (4 if w[-1:] in ",.;:!?" else 0) + 1 for w in parole]
    t, out = 0.0, []
    for w, pe in zip(parole, pesi):
        d = tot * pe / sum(pesi)
        out.append((w, t, t + d)); t += d
    return out


async def voce(testo, velocita, uscita):
    """Scrive l'audio (Azure Speech, poi Edge, poi Google) e restituisce [(parola, inizio, fine)] in secondi."""
    f, tempi, nome = await asyncio.to_thread(crea_audio_con_tempi, testo, uscita, rallenta(velocita))
    print(f"  [voce] usata: {nome}", flush=True)
    return [(p, a, b) for a, b, p in tempi] or _tempi_stimati(testo, uscita)


def pezzi(tok, tempi):
    """Raggruppa le parole in sottotitoli di 2 righe al massimo, spezzando sulla punteggiatura."""
    n = min(len(tok), len(tempi))
    out, cur = [], []
    for i in range(n):
        cur.append(i)
        testo = " ".join(tok[j][0] for j in cur)
        fine = tok[i][0][-1:] in ".!?;:,"
        if (fine and len(cur) >= 3) or len(testo) >= 30 or len(cur) >= 6:
            out.append(cur); cur = []
    if cur:
        if out and len(cur) < 2:
            out[-1] += cur
        else:
            out.append(cur)
    return [(c, tempi[c[0]][1]) for c in out]


_LATIN_EXT = "unicode-range:U+0100-02BA,U+1E00-1E9F,U+1EF2-1EFF,U+2C60-2C7F,U+A720-A7FF"   # š, ł, ř… nei nomi


def _faccia(famiglia, peso, file, extra=""):
    return f"@font-face{{font-family:{famiglia};font-weight:{peso};src:url(data:font/woff2;base64,{b64(FONT / file)});{extra}}}"


# gli stessi caratteri del sito: Cond per titoli, numeri e sottotitoli, Barlow per il testo piccolo
CSS_FONT = (_faccia("Cond", 700, "barlow-condensed-latin-700-normal.woff2") + _faccia("Cond", 700, "barlow-condensed-latin-ext-700-normal.woff2", _LATIN_EXT)
            + _faccia("Barlow", 500, "barlow-latin-500-normal.woff2") + _faccia("Barlow", 500, "barlow-latin-ext-500-normal.woff2", _LATIN_EXT))

INCHIOSTRO, GRIGIO, LINEA = "#14191a", "#55605b", "#dce2de"   # testo, testo secondario e righe sui fogli bianchi
# il campo della home del sito: strisce d'erba scure, riga di metà campo e cerchio
CAMPO = ("background:#0c4426 repeating-linear-gradient(0deg,#0c4426 0 160px,#0f4c2b 160px 320px)", 
         "<div style='position:absolute;left:0;right:0;top:958px;height:4px;background:rgba(255,255,255,.12)'></div>"
         "<div style='position:absolute;left:220px;top:640px;width:640px;height:640px;border:4px solid rgba(255,255,255,.12);border-radius:50%'></div>")


def _base_css(sfondo, avanzamento, barra=COL):
    return f"""<!doctype html><meta charset=utf-8><style>{CSS_FONT}
*{{box-sizing:border-box}} html,body{{margin:0;width:{W}px;height:{H}px;color:#fff;font-family:Barlow,sans-serif;overflow:hidden;position:relative}} html{{{sfondo}}}
.prog{{position:absolute;left:0;top:0;height:10px;width:{avanzamento * 100:.1f}%;background:{barra};z-index:5}}
.logo{{position:absolute;left:50px;top:95px;width:120px;height:120px;border-radius:18px}}
.tag{{position:absolute;left:194px;top:95px;height:120px;display:flex;align-items:center;font:700 44px Cond}}
.cred{{position:absolute;right:40px;bottom:36px;font:500 20px Barlow;color:rgba(255,255,255,.75);max-width:600px;text-align:right}}
.sub{{position:absolute;left:70px;width:940px;text-align:center;font:700 76px/1.1 Cond;text-wrap:balance;-webkit-text-stroke:3px rgba(0,0,0,.85);paint-order:stroke fill;text-shadow:0 4px 18px rgba(0,0,0,.6);z-index:5}}
.sub .g,.sub .s{{color:{NOM}}}
.foglio{{background:#fff;color:{INCHIOSTRO};border-radius:22px;overflow:hidden}}
"""


def _sub(sub, top):
    if not sub:
        return ""
    return f'<div class=sub style="top:{top}px">' + " ".join(f'<span class="{fl}">{esc(w)}</span>' for w, fl in sub) + "</div>"


def _testata(etichetta):
    return f'<div class=prog></div><img class=logo src="data:image/png;base64,{b64(LOGO_Q)}"><div class=tag>{esc(etichetta)}</div>'


def pagina(spec, scena, foto_b64, credito, avanzamento, sub=None, nome=False, hook=False, finale=None):
    pos = str(scena.get("pos", "16%")).strip()
    pos = pos if " " in pos else f"center {pos}"
    if finale:
        return (_base_css(CAMPO[0], 1.0) + f""".c{{position:absolute;left:0;right:0;top:470px;text-align:center}} .c img{{width:420px;border-radius:40px}}
.q{{margin:64px 80px 0;font:700 112px/1.0 Cond;text-wrap:balance}}
.cm{{margin:40px 100px 0;font:700 60px/1.1 Cond;color:{NOM}}} .u{{margin-top:20px;font:700 52px Cond;color:rgba(255,255,255,.8)}}
.n{{position:absolute;left:60px;right:60px;bottom:90px;text-align:center;font:500 22px Barlow;color:rgba(255,255,255,.75)}}
</style>{CAMPO[1]}<div class=prog></div><div class=c><img src="data:image/png;base64,{b64(LOGO_Q)}"><div class=q>{esc(finale)}</div><div class=cm>Dimmi la tua nei commenti</div><div class=u>@calciooggi</div></div>
<div class=n>Fonte: {esc(spec['fonte'])} · Sito non ufficiale, non affiliato a Serie A, UEFA, FIGC o ai club. {esc(spec.get('_crediti', ''))}</div>""")
    corpo = _testata(spec.get("etichetta", "Ultim'ora"))
    if hook:
        corpo += f'<div class=gancio>{esc(spec["scene"][0]["hook_titolo"])}</div>'
    else:
        corpo += f'<div class=strip>{esc(spec["titolo_breve"])}</div>'
        if nome and scena.get("nome"):
            corpo += f'<div class=nome>{esc(scena["nome"])}</div>'
        corpo += _sub(sub, scena.get("sub_top", spec.get("sub_top", 1180)))
    return (_base_css("background:#0b0b0e", avanzamento) + f""".bg{{position:absolute;inset:0;background:url(data:image/jpeg;base64,{foto_b64}) {pos}/cover no-repeat}}
.velo{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(5,20,12,.72) 0%,rgba(5,20,12,0) 24%,rgba(5,20,12,0) 42%,rgba(6,30,17,.9) 74%,#082818 100%)}}
.logo{{top:140px}} .tag{{top:140px;text-shadow:0 2px 12px rgba(0,0,0,.7)}}
.strip{{position:absolute;left:50px;top:290px;max-width:920px;background:#fff;color:{INCHIOSTRO};font:700 54px/1.05 Cond;padding:14px 24px 16px;border-radius:14px}}
.nome{{position:absolute;left:50px;top:{spec.get('nome_top', 930)}px;background:{COL};color:{TXT};font:700 46px/1 Cond;padding:10px 20px 12px;border-radius:12px}}
.gancio{{position:absolute;left:60px;right:60px;bottom:400px;font:700 128px/.98 Cond;text-wrap:balance;text-shadow:0 4px 24px rgba(0,0,0,.55)}}
</style><div class=bg></div>{"" if "stemm" in credito.lower() else "<div class=velo></div>"}""" + corpo + f"<div class=cred>{esc(credito)}</div>")


def pagina_ucl(html_, avanzamento, sub=None):
    """Una scheda già pronta (social/champions_stasera.py) con barra di avanzamento e sottotitoli sotto."""
    return html_ + (f"<style>.prog{{position:absolute;left:0;top:0;height:10px;width:{avanzamento * 100:.1f}%;background:#fff;z-index:5}}"
                    f".sub{{position:absolute;left:70px;width:940px;text-align:center;font:700 76px/1.1 Cond;text-wrap:balance;-webkit-text-stroke:3px rgba(0,0,0,.85);"
                    f"paint-order:stroke fill;text-shadow:0 4px 18px rgba(0,0,0,.6);z-index:5}} .sub .g,.sub .s{{color:{NOM}}}</style><div class=prog></div>") + _sub(sub, 1585)


def pagina_tabella(spec, avanzamento, sub=None):
    """Schermata con tutti i risultati della giornata (spec["tabella"]), come i tabellini del sito: un foglio per campionato. I sottotitoli stanno sotto."""
    t = spec["tabella"]
    n_righe = sum(len(g["righe"]) for g in t["gruppi"])
    riga_h = max(30, min(104, int((1290 - len(t["gruppi"]) * 16) / max(n_righe + len(t["gruppi"]) * 1.1, 1))))
    f = min(int(riga_h * 0.62), 52)
    logo = min(int(riga_h * 0.76), 80)
    corpo = ""
    for g in t["gruppi"]:
        corpo += f'<div class="foglio g"><div class=lega>{esc(g["nome"])}</div>'
        for r in g["righe"]:
            lc = f'<img src="{r["lc"]}">' if r["lc"] else "<i></i>"
            lo = f'<img src="{r["lo"]}">' if r["lo"] else "<i></i>"
            corpo += (f'<div class=r><span class=c>{esc(r["c"])}</span>{lc}<b>{r["gc"]}–{r["go"]}</b>{lo}<span class=o>{esc(r["o"])}</span></div>')
        corpo += "</div>"
    return (_base_css(CAMPO[0], avanzamento) + f""".tit{{position:absolute;left:50px;right:50px;top:240px;font:700 76px/1 Cond}}
.tit small{{font-size:44px;margin-left:18px;color:{NOM}}}
.tab{{position:absolute;left:40px;right:40px;top:340px}} .foglio.g{{margin-bottom:16px}}
.lega{{height:{int(riga_h * 1.1)}px;display:flex;align-items:center;padding:0 24px;font:700 {min(int(riga_h * 0.66), 50)}px Cond;color:#08703a}}
.r{{display:flex;align-items:center;height:{riga_h}px;font:700 {f}px Cond;border-top:2px solid {LINEA}}}
.r .c{{flex:1;min-width:0;text-align:right;padding:0 14px;white-space:nowrap;overflow:hidden}} .r .o{{flex:1;min-width:0;padding:0 14px;white-space:nowrap;overflow:hidden}}
.r img,.r i{{flex:none;width:{logo}px;height:{logo}px;object-fit:contain}}
.r b{{flex:none;width:170px;text-align:center;font-size:{int(f * 1.2)}px}}
</style>{CAMPO[1]}{_testata(spec.get("etichetta", "Riepilogo"))}
<div class=tit>Risultati<small>{esc(t["data"])}</small></div><div class=tab>{corpo}</div>{_sub(sub, 1675)}<div class=cred>Dati: {esc(spec["fonte"])}</div>""")


def _logo(url):
    import io
    import requests
    from PIL import Image
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (compatible; CalcioOggiBot/1.0)"})
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGBA")
    except Exception:
        return None


def _prato(S):
    """Il campo della home del sito: strisce d'erba scure."""
    from PIL import Image, ImageDraw
    bg = Image.new("RGBA", (W * S, H * S), (12, 68, 38, 255))
    d = ImageDraw.Draw(bg)
    for y in range(0, H, 320):
        d.rectangle([0, y * S, W * S, (y + 160) * S - 1], fill=(15, 76, 43, 255))
    return bg, d


def _porta():
    """Sfondo verde prato come le altre pagine, con una porta e la rete in prospettiva e un pallone. Restituisce (immagine al doppio, penna, scala, funzione coordinate)."""
    import math
    from PIL import Image, ImageDraw
    S = 2   # disegno al doppio e poi si riduce: linee più morbide
    bg, d = _prato(S)
    p = lambda *c: [v * S for v in c]
    rete, bianco, scuro = (92, 138, 110, 255), (255, 255, 255, 255), (8, 40, 24, 255)
    L, R, T, B = 130, 950, 600, 1050          # porta davanti
    l, r_, t, b = 270, 810, 680, 1000         # fondo della rete (più piccolo: prospettiva)
    for x in range(l, r_ + 1, 45):
        d.line(p(x, t, x, b), fill=rete, width=3 * S)
    for y in range(t, b + 1, 40):
        d.line(p(l, y, r_, y), fill=rete, width=3 * S)
    for a, c in (((L, T), (l, t)), ((R, T), (r_, t)), ((L, B), (l, b)), ((R, B), (r_, b))):
        d.line(p(*a, *c), fill=rete, width=3 * S)
    for k in range(1, 6):
        f = k / 6
        d.line(p(L + (l - L) * f, T + (t - T) * f, L + (l - L) * f, B + (b - B) * f), fill=rete, width=2 * S)
        d.line(p(R + (r_ - R) * f, T + (t - T) * f, R + (r_ - R) * f, B + (b - B) * f), fill=rete, width=2 * S)
        d.line(p(L + (l - L) * f, T + (t - T) * f, R + (r_ - R) * f, T + (t - T) * f), fill=rete, width=2 * S)
    for w, col in ((30, scuro), (16, bianco)):   # pali e traversa
        d.line(p(L, B, L, T, R, T, R, B), fill=col, width=w * S, joint="curve")
        for x, y in ((L, T), (R, T), (L, B), (R, B)):
            d.ellipse(p(x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=col)
    d.line(p(60, B + 8, 1020, B + 8), fill=(120, 165, 138, 255), width=4 * S)
    bx, by, br = 880, 1090, 72              # pallone fuori dalla porta (sopra la fascia dei sottotitoli)
    d.ellipse(p(bx - br * 1.2, by + br * 0.85, bx + br * 1.2, by + br * 1.05 + 16), fill=(8, 48, 28, 255))
    d.ellipse(p(bx - br - 7, by - br - 7, bx + br + 7, by + br + 7), fill=bianco)
    d.ellipse(p(bx - br, by - br, bx + br, by + br), fill=bianco, outline=scuro, width=6 * S)
    pen = lambda cx_, cy_, rad, rot: [(cx_ + rad * math.cos(math.radians(rot + 72 * i)), cy_ + rad * math.sin(math.radians(rot + 72 * i))) for i in range(5)]
    d.polygon([(x * S, y * S) for x, y in pen(bx, by, 28, -90)], fill=scuro)
    for i in range(5):
        a_ = math.radians(-90 + 72 * i)
        d.line(p(bx + 28 * math.cos(a_), by + 28 * math.sin(a_), bx + 62 * math.cos(a_), by + 62 * math.sin(a_)), fill=scuro, width=5 * S)
    return bg, d, S, p


def _disco(bg, d, S, p, logo, cx, cy, rr):
    from PIL import Image
    d.ellipse(p(cx - rr, cy - rr, cx + rr, cy + rr), fill=(255, 255, 255, 255))
    lg = logo.copy()
    lg.thumbnail((rr * 2 - 44, rr * 2 - 44), Image.LANCZOS)
    bg.alpha_composite(lg.resize((lg.width * S, lg.height * S), Image.LANCZOS), ((cx - lg.width // 2) * S, (cy - lg.height // 2) * S))


def stemma(url):
    """Un solo stemma dentro la porta (ripiego quando non c'è una foto libera): sfondo prato come le altre pagine."""
    from PIL import Image
    lg = _logo(url)
    if lg is None:
        return None
    bg, d, S, p = _porta()
    _disco(bg, d, S, p, lg, W // 2, 840, 150)
    return bg.resize((W, H), Image.LANCZOS).convert("RGB")


def scheda_multipla(righe):
    """Più partite da giocare: per ognuna i due stemmi, VS e l'ora d'inizio (righe = [{"c": logo, "o": logo, "ora": "18:30"}])."""
    from PIL import Image, ImageDraw, ImageFont
    logos = [(_logo(r["c"]), _logo(r["o"])) for r in righe]
    if any(a is None or b is None for a, b in logos):
        return None
    S = 2
    bg, d = _prato(S)
    p = lambda *c: [v * S for v in c]
    k = len(righe)
    passo = 300 if k <= 2 else 250
    y0 = 840 - (k - 1) * passo // 2
    f_ora = ImageFont.truetype(str(FONT / "BarlowCondensed-Bold.ttf"), 124 * S)
    for i, ((a, b), r) in enumerate(zip(logos, righe)):
        y = y0 + i * passo
        d.rounded_rectangle(p(70, y - 125, 1010, y + 125), radius=28 * S, fill=(255, 255, 255, 255))
        _disco(bg, d, S, p, a, 250, y, 95)
        _disco(bg, d, S, p, b, 830, y, 95)
        d.text((540 * S, y * S), r["ora"], font=f_ora, fill=(20, 25, 26, 255), anchor="mm")
    return bg.resize((W, H), Image.LANCZOS).convert("RGB")


def scheda(url_casa, url_ospite, gc=None, go=None):
    """I due stemmi dentro la porta con il risultato in mezzo (o VS se la partita non è ancora giocata)."""
    from PIL import Image, ImageFont
    a, b = _logo(url_casa), _logo(url_ospite)
    if a is None or b is None:
        return None
    bg, d, S, p = _porta()
    _disco(bg, d, S, p, a, 320, 840, 105)
    _disco(bg, d, S, p, b, 760, 840, 105)
    try:
        f = ImageFont.truetype(str(FONT / "BarlowCondensed-Bold.ttf"), 140 * S)
    except OSError:
        f = ImageFont.load_default()
    testo = "vs" if gc is None else f"{gc}–{go}"
    d.text((540 * S, 840 * S), testo, font=f, fill=(255, 255, 255, 255), anchor="mm", stroke_width=6 * S, stroke_fill=(8, 40, 24, 255))
    return bg.resize((W, H), Image.LANCZOS).convert("RGB")


def pagina_classifica(spec, avanzamento, sub=None):
    """Classifica con partite giocate e punti; * = squadra che ha ancora una partita da giocare in questa giornata."""
    c = spec["classifica"]
    riga_h = min(62, int(1210 / max(len(c["righe"]), 1)))
    f = min(int(riga_h * 0.64), 42)
    logo = int(riga_h * 0.78)
    righe = ""
    for r in c["righe"]:
        zona = {"champions": "#1fae57", "europa": "#4da3ff", "retro": "#d92b3f"}.get(r.get("zona", ""), "transparent")
        lg = f'<img src="{r["logo"]}">' if r["logo"] else "<i></i>"
        var = r.get("var", 0)
        freccia = (f'<span class="v su">▲{var}</span>' if var > 0 else f'<span class="v giu">▼{-var}</span>' if var < 0 else '<span class=v></span>')
        righe += (f'<div class=r style="border-left-color:{zona}"><span class=p>{r["pos"]}</span>{lg}<span class=n>{esc(r["nome"])}{"<sup>*</sup>" if r.get("asterisco") else ""}</span>{freccia}'
                  f'<span class=g>{r["g"]}</span><b>{r["pt"]}</b></div>')
    return (_base_css(CAMPO[0], avanzamento) + f""".tit{{position:absolute;left:50px;right:50px;top:240px;font:700 76px/1 Cond}}
.tit small{{font-size:44px;margin-left:18px;color:{NOM}}}
.tab{{position:absolute;left:40px;right:40px;top:340px}}
.h{{display:flex;align-items:center;height:46px;font:500 24px Barlow;color:{GRIGIO}}}
.h .n{{flex:1;padding-left:{logo + 106}px}} .h .g,.h b{{width:110px;text-align:center;font-weight:500}}
.r{{display:flex;align-items:center;height:{riga_h}px;font:700 {f}px Cond;border-top:2px solid {LINEA};border-left:12px solid transparent}}
.r .p{{width:76px;text-align:center;color:{GRIGIO}}}
.r img,.r i{{flex:none;width:{logo}px;height:{logo}px;object-fit:contain;margin-right:18px}}
.r .v{{flex:none;width:{int(f * 2.6)}px;text-align:center;font-size:{int(f * 0.8)}px}} .r .v.su{{color:#08703a}} .r .v.giu{{color:#d92b3f}}
.r .n{{flex:1;white-space:nowrap;overflow:hidden}} .r sup{{color:#d92b3f;font-size:{int(f * .9)}px;margin-left:4px;line-height:0}}
.r .g{{width:110px;text-align:center;color:{GRIGIO}}} .r b{{width:110px;text-align:center;font-size:{int(f * 1.15)}px}}
.nota{{position:absolute;left:50px;right:50px;top:{340 + 46 + len(c["righe"]) * riga_h + 16}px;font:500 24px Barlow;color:rgba(255,255,255,.85)}}
</style>{CAMPO[1]}{_testata(spec.get("etichetta", "Riepilogo"))}
<div class=tit>Classifica<small>{esc(c.get("titolo", "Serie A"))}</small></div>
<div class="tab foglio"><div class=h><span class=n>Squadra</span><span class=g>Giocate</span><b>Punti</b></div>{righe}</div>
<div class=nota>{esc(c.get("nota", ""))}</div>{_sub(sub, 1695)}<div class=cred>Dati: {esc(spec["fonte"])}</div>""")


def risolvi_foto(spec, banca):
    """Per ogni scena (e per il finale) una immagine pertinente, DIVERSA dalle altre finché ce ne sono.
    Una scena senza immagine propria usa un'altra immagine della storia; se non c'è nessuna immagine il video non si fa.
    Restituisce (lista parallela a scene + finale di (immagine, propria), foglio di controllo)."""
    scene = list(spec["scene"]) + [spec["finale"]]
    usate, scelte = set(), []
    for s in scene:
        nome = s.get("foto", "")
        if s.get("tabella") or s.get("classifica") or s.get("ucl"):   # le schermate coi risultati e con la classifica non hanno un'immagine loro
            scelte.append([None, False])
            continue
        cands = []
        if s.get("solo_scheda"):   # scelta tua: in questa scena niente foto, solo la scheda con gli stemmi
            s = {k: v for k, v in s.items() if k not in ("persona_libera", "cerca", "cerca_prima")}
            s["tipo"] = "squadra"
        if s.get("persona_libera"):   # ritratto della persona (es. l'allenatore di chi ha vinto): prima gli articoli con il suo nome all'inizio del titolo, poi Wikimedia
            cands = [] if s.get("solo_commons") else banca.foto_da_titolo_che_inizia(s["persona_libera"])   # solo_commons: solo la foto libera di Wikimedia, mai foto di articoli
            from video.foto import trova
            try:
                f = None if cands else trova(s["persona_libera"])
            except Exception:
                f = None
            if f:
                cands = [{"id": "wiki:" + str(f["qid"]), "img": Image.open(f["file"]).convert("RGB"), "credito": f["credito"], "origine": f"Wikidata {f['qid']}: {s['persona_libera']}"}]
        if not cands and s.get("cerca"):   # poi le foto di articoli che parlano di quella partita
            cands = banca.candidati_partita(**s["cerca"])
        if not cands and s.get("tipo") != "squadra" and nome:
            cands = banca.candidati(nome, len(nome.split()) == 1)
        c = next((x for x in cands if x["id"] not in usate), None) or (cands[0] if cands else None)
        if c is None and s.get("scheda_multipla"):   # partite ancora da giocare: tutte, con l'ora
            im = scheda_multipla(s["scheda_multipla"])
            if im is not None:
                c = {"id": "scheda-multipla:" + "".join(r["c"] + r["o"] for r in s["scheda_multipla"]), "img": im, "credito": "Stemmi dei club", "origine": "scheda con le partite da giocare e gli orari (dati ESPN)", "stemma": True}
        if c is None and s.get("scheda"):   # nessuna foto libera (o scena su una squadra): i due stemmi col risultato
            sc_ = s["scheda"]
            im = scheda(sc_["c"], sc_["o"], sc_.get("gc"), sc_.get("go"))
            if im is not None:
                c = {"id": "scheda:" + sc_["c"] + sc_["o"], "img": im, "credito": "Stemmi dei club", "origine": "scheda coi due stemmi (dati ESPN): " + (nome or "?"), "stemma": True}
        if c is None and s.get("stemma"):   # nessuna foto libera: lo stemma della squadra, non l'immagine di un'altra scena
            im = stemma(s["stemma"])
            if im is not None:
                c = {"id": "stemma:" + s["stemma"], "img": im, "credito": "Stemma del club", "origine": "stemma (dati ESPN): nessuna foto libera di " + (nome or "?"), "stemma": True}
        if c:
            usate.add(c["id"])
        scelte.append([c, bool(c)])
    storia = banca.tutte()
    for sc, s in zip(scelte, scene):
        if sc[0] is None and storia and not s.get("tabella") and not s.get("classifica") and not s.get("ucl") and not (s.get("scheda") or s.get("stemma")):
            sc[0] = next((x for x in storia if x["id"] not in usate), None) or storia[0]
            usate.add(sc[0]["id"])
    if not any(c for c, _ in scelte) and not any(x.get("ucl") for x in scene):
        raise NessunaFoto("nessuna immagine trovata per i protagonisti: " + ", ".join(sorted({s.get("foto", "?") for s in scene})))
    foglio = []
    for i, (s, (c, propria)) in enumerate(zip(scene, scelte), 1):
        if c is None:
            foglio.append(f"{i}. scheda Champions (nessuna foto)" if s.get("ucl") else f"{i}. schermata {'coi risultati' if s.get('tabella') else 'con la classifica'} (nessuna foto)" if (s.get("tabella") or s.get("classifica")) else f"{i}. {s.get('foto', '?')} → nessuna immagine")
            continue
        foglio.append(f"{i}. {s.get('foto', '?')} → {c['origine']} · {c['credito']}" + ("" if propria else "  [immagine di un'altra scena: non c'è una foto di questo nome]"))
    return scelte, foglio


async def genera(spec, uscita, banca):
    """Crea il video in `uscita`. Restituisce {'copertina': percorso png, 'foglio': [righe], 'durata': secondi}."""
    from playwright.async_api import async_playwright
    vel = spec.get("velocita", "+38%")
    uscita = Path(uscita); uscita.parent.mkdir(parents=True, exist_ok=True)
    scelte, foglio = risolvi_foto(spec, banca)
    anteprime = []   # una miniatura per scena, per farti approvare le foto su Telegram
    cartella = uscita.parent / "anteprima"; cartella.mkdir(exist_ok=True)
    for k, ((c, _), riga) in enumerate(zip(scelte, foglio), 1):
        if c is not None:
            f = cartella / f"{k:02d}.jpg"
            componi(c["img"]).resize((405, 720)).save(f, quality=85)
            anteprime.append((f, riga))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        scene = list(spec["scene"])
        finale = spec["finale"]
        spec["_crediti"] = "Foto: " + ", ".join(sorted({c["credito"].replace("Foto: ", "").split(" · ")[0] for c, _ in scelte if c}))   # crediti reali, per la schermata finale
        for k, sc in enumerate(scene + [finale]):   # immagine scelta (già composta 1080x1920 e salvata) per ogni scena
            c, propria = scelte[k]
            if c is not None:
                f = tmp / f"img{k}.jpg"
                componi(c["img"]).save(f, quality=90)
                sc["_img"] = (f, c["credito"], propria)
        # subito dopo il gancio (la fine non la ascolta nessuno): invito a seguire il canale; "segui": false nello spec lo toglie
        if spec.get("segui", True) and scene and scene[0].get("hook") and not any("Seguici" in x.get("testo", "") for x in scene):
            scene.insert(1, {**{k: v for k, v in scene[0].items() if k in ("foto", "pos", "_img")}, "testo": "*Seguici* per altri contenuti come questo.", "velocita": "+20%"})
        t = 0.0; lavoro = []
        for i, s in enumerate(scene + [dict(finale, testo=finale["domanda"] + " Dimmi la tua nei commenti.", finale=True)]):
            tok = token(s["testo"]); parlato = " ".join(pronuncia(w) for w, _ in tok)
            mp3 = tmp / f"v{i}.mp3"
            tempi = await voce(parlato, s.get("velocita", vel), mp3)
            lead = (tempi[0][1] + 0.03) if tempi else 0
            if lead > 0.05:   # anche il silenzio iniziale si toglie
                tagliato = mp3.with_suffix(".t.mp3")
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{lead:.3f}", "-i", str(mp3), str(tagliato)], check=True)
                tagliato.replace(mp3); tempi = [(w, a - lead, b - lead) for w, a, b in tempi]
            d = durata(mp3)
            if tempi and not s.get("finale"):
                d = min(d, tempi[-1][2] + 0.15)   # il file della voce finisce con un silenzio: si taglia dopo l'ultima parola
            if lavoro and s.get("attacca"):
                prec = lavoro[-1]; prec["dur"] = min(prec["dur"], prec["tempi"][-1][2] + 0.02) if prec["tempi"] else prec["dur"]
                t = prec["ini"] + prec["dur"]
            d = max(d, s.get("durata_min", 0))
            if lavoro and s.get("pausa"):
                t += s["pausa"]
            lavoro.append(dict(s=s, tok=tok, tempi=tempi, ini=t, dur=d, mp3=mp3))
            t += d + 0.1
        totale = t
        quadri = []   # (png, inizio, fine)
        copertina = None
        schede_ucl = {}
        if any(x["s"].get("ucl") for x in lavoro):
            from social.champions_stasera import schede_del_giorno
            schede_ucl = schede_del_giorno(spec["ucl_giorno"])
        async with async_playwright() as p:
            b = await p.chromium.launch(**({"executable_path": "/opt/pw-browsers/chromium"} if Path("/opt/pw-browsers/chromium").exists() else {}), args=["--no-sandbox"])
            pg = await b.new_page(viewport={"width": W, "height": H})
            k = 0
            async def scatta(html_):
                nonlocal k
                await pg.set_content(html_); await pg.wait_for_timeout(120)
                f = tmp / f"q{k}.png"; k += 1
                await pg.screenshot(path=str(f)); return f
            for idx, s in enumerate(lavoro):
                if s["s"].get("ucl"):   # scheda Champions: niente foto, la grafica è già pronta
                    html_ucl = schede_ucl[s["s"]["ucl"]]
                    fine_scena = (lavoro[idx + 1]["ini"] if idx < len(lavoro) - 1 else s["ini"] + s["dur"] + 0.6)
                    copertina = copertina or await scatta(pagina_ucl(html_ucl, 0))
                    gruppi = pezzi(s["tok"], s["tempi"]) if s["tempi"] else [([], 0)]
                    for gi, (ids, t0) in enumerate(gruppi):
                        ini = s["ini"] + (0 if gi == 0 else t0)
                        fine = s["ini"] + gruppi[gi + 1][1] if gi + 1 < len(gruppi) else fine_scena
                        quadri.append((await scatta(pagina_ucl(html_ucl, ini / totale, sub=[s["tok"][j] for j in ids])), ini, fine))
                    continue
                img_f, cred, propria = s["s"].get("_img") or next(x["s"]["_img"] for x in lavoro if x["s"].get("_img"))
                fb = b64(img_f)
                if propria and "stemm" not in cred.lower() and len(s["s"].get("foto", "").split()) >= 2 and not s["s"].get("nome"):
                    s["s"]["nome"] = s["s"]["foto"]   # targhetta col nome, solo se l'immagine è di quella persona (articolo col suo nome nel titolo)
                fine_scena = (lavoro[idx + 1]["ini"] if idx < len(lavoro) - 1 else s["ini"] + s["dur"] + 0.6)
                if s["s"].get("finale"):
                    quadri.append((await scatta(pagina(spec, s["s"], fb, cred, 1.0, finale=s["s"]["domanda"])), s["ini"], fine_scena)); continue
                if s["s"].get("hook"):
                    q = await scatta(pagina(spec, s["s"], fb, cred, s["ini"] / totale, hook=True))
                    copertina = copertina or q
                    quadri.append((q, s["ini"], fine_scena)); continue
                gruppi = pezzi(s["tok"], s["tempi"])
                for gi, (ids, t0) in enumerate(gruppi):
                    ini = s["ini"] + (0 if gi == 0 else t0)
                    fine = s["ini"] + gruppi[gi + 1][1] if gi + 1 < len(gruppi) else fine_scena
                    sub_ = [s["tok"][j] for j in ids]
                    q = await scatta(pagina_tabella(dict(spec, tabella=s["s"].get("tabella_dati") or spec["tabella"]), ini / totale, sub=sub_) if s["s"].get("tabella")
                                     else pagina_classifica(dict(spec, classifica=s["s"].get("classifica_dati") or spec["classifica"]), ini / totale, sub=sub_) if s["s"].get("classifica")
                                     else pagina(spec, s["s"], fb, cred, ini / totale, sub=sub_, nome=(ini - s["ini"]) < 3.0))
                    quadri.append((q, ini, fine))
            await b.close()
        lista = [f"file '{f}'\nduration {fine - ini:.3f}" for f, ini, fine in quadri] + [f"file '{quadri[-1][0]}'"]
        (tmp / "l.txt").write_text("\n".join(lista))
        ins, filtri = [], []
        for i, s in enumerate(lavoro):
            ins += ["-i", str(s["mp3"])]
            filtri.append(f"[{i + 1}:a]adelay={int(s['ini'] * 1000)}:all=1[a{i}]")
        mix = "".join(f"[a{i}]" for i in range(len(lavoro))) + f"amix=inputs={len(lavoro)}:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9[out]"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "l.txt"), *ins, "-filter_complex", ";".join(filtri) + ";" + mix,
                        "-map", "0:v", "-map", "[out]", "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "21", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
                        "-shortest", "-movflags", "+faststart", str(uscita)], check=True)
        cop = uscita.with_name(uscita.stem + "_copertina.png")
        if copertina:
            cop.write_bytes(Path(copertina).read_bytes())
        print(f"Fatto: {uscita} ({totale:.1f} s, {len(quadri)} fotogrammi)")
    return {"copertina": cop, "foglio": foglio, "durata": totale, "anteprime": anteprime}


if __name__ == "__main__":
    asyncio.run(genera(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]))
