"""Lit data/donnees.json, vérifie que les matchs joués redonnent exactement le classement
officiel, puis génère site/index.html et des CSV (site/classement.csv, site/matchs.csv).

Toutes les données viennent du site football-loisir-amateur.fr : rien n'est inventé.
Les seuls calculs sont des dérivés simples (projection = points par match × 26, etc.).
"""
import csv
import json
import sys
from datetime import datetime, timedelta
from html import escape as e
from pathlib import Path
from zoneinfo import ZoneInfo

RACINE = Path(__file__).resolve().parent.parent
PARIS = ZoneInfo("Europe/Paris")
NB_MATCHS_SAISON = 26
NB_MONTEES = 5
PTS = {"V": 4, "N": 2, "D": 1, "F": 0}
JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def dt(m):
    return datetime.fromisoformat(m["date"]) if m.get("date") else None


def fdate(d, heure=True):
    if d is None:
        return "date inconnue"
    s = f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"
    return s + (f" · {d.hour}h{d.minute:02d}" if heure else "")


def fnum(x, dec=2):
    return f"{x:.{dec}f}".replace(".", ",")


def signe(x):
    return f"+{x}" if x > 0 else str(x)


def resultat(m, tid):
    """V, N, D ou F (défaite par forfait) du point de vue de l'équipe tid."""
    pour, contre = (m["score_dom"], m["score_ext"]) if m["dom_id"] == tid else (m["score_ext"], m["score_dom"])
    if pour > contre:
        return "V"
    if pour < contre:
        return "F" if m.get("forfait") else "D"
    return "N"


def buts(m, tid):
    return (m["score_dom"], m["score_ext"]) if m["dom_id"] == tid else (m["score_ext"], m["score_dom"])


def adversaire(m, tid):
    return (m["ext_id"], m["ext"]) if m["dom_id"] == tid else (m["dom_id"], m["dom"])


def main():
    d = json.loads((RACINE / "data" / "donnees.json").read_text(encoding="utf-8"))
    moi = d["mon_equipe"]
    noms = {int(k): v for k, v in d["equipes"].items()}
    officiel = d["classement"]
    for l in officiel:
        if l["id"] is not None:
            noms.setdefault(l["id"], l["equipe"])
    off = {l["id"]: l for l in officiel}
    matchs = sorted(d["matchs"], key=lambda m: (m.get("date") or "9999", m["id"]))
    joues = [m for m in matchs if m["joue"]]
    maintenant = datetime.fromisoformat(d["genere_le"])

    # ------------------------------------------------------------ recalcul et vérification
    calc = {tid: dict(J=0, G=0, N=0, P=0, BP=0, BC=0, Pts=0) for tid in noms}
    for m in joues:
        for tid in (m["dom_id"], m["ext_id"]):
            c = calc.setdefault(tid, dict(J=0, G=0, N=0, P=0, BP=0, BC=0, Pts=0))
            r = resultat(m, tid)
            p, cn = buts(m, tid)
            c["J"] += 1
            c["BP"] += p
            c["BC"] += cn
            c["G" if r == "V" else "N" if r == "N" else "P"] += 1
            c["Pts"] += PTS[r]
    ecarts = []
    for tid, l in off.items():
        c = calc.get(tid)
        if c is None:
            ecarts.append(f"{l['equipe']} : aucun match lu")
            continue
        o = dict(J=l["joues"], G=l["gagnes"], N=l["nuls"], P=l["perdus"], BP=l["bp"], BC=l["bc"], Pts=l["points"])
        diff = [f"{k} {c[k]} au lieu de {o[k]}" for k in o if o[k] is not None and c[k] != o[k]]
        if diff:
            ecarts.append(f"{l['equipe']} : " + ", ".join(diff))
    alertes = list(d.get("alertes_lecture", [])) + ecarts

    # ------------------------------------------------------------ données utiles
    def forme(tid, n=5):
        ms = [m for m in joues if tid in (m["dom_id"], m["ext_id"])]
        return [(resultat(m, tid), m) for m in ms[-n:]]

    def pastilles(tid, n=5):
        out = []
        for r, m in forme(tid, n):
            p, c = buts(m, tid)
            _, adv = adversaire(m, tid)
            out.append(f'<span class="f f{r}" title="{e(f"{p}-{c} contre {adv}")}">{"V" if r == "V" else "N" if r == "N" else "D"}</span>')
        return "".join(out) or '<span class="muted">—</span>'

    mes_matchs = [m for m in matchs if moi in (m["dom_id"], m["ext_id"])]
    mes_joues = [m for m in mes_matchs if m["joue"]]
    a_venir = [m for m in matchs if not m["joue"]]
    mon = off.get(moi, {})
    rang, points, j = mon.get("rang"), mon.get("points") or 0, mon.get("joues") or 0
    ppm = points / j if j else 0
    restants = NB_MATCHS_SAISON - j
    projection = round(ppm * NB_MATCHS_SAISON)
    maximum = points + 4 * restants

    def nom_court(tid):
        return e(noms.get(tid, str(tid)))

    def cls_moi(tid):
        return ' class="moi"' if tid == moi else ""

    # ------------------------------------------------------------ graphique points par match
    lignes_ppm = sorted(
        [(l["points"] / l["joues"] if l["joues"] else 0, l) for l in officiel],
        key=lambda x: (-x[0], x[1]["rang"] or 99),
    )
    max_ppm = 4.0
    h_barre, larg_nom, larg = 22, 0, 100
    svg = [f'<svg class="graph" viewBox="0 0 340 {len(lignes_ppm) * h_barre + 42}" role="img" aria-label="Points par match de chaque équipe">']
    for i, (v, l) in enumerate(lignes_ppm):
        y = 20 + i * h_barre + (14 if i >= NB_MONTEES else 0)
        w = 180 * v / max_ppm
        couleur = "var(--moi)" if l["id"] == moi else "var(--barre)"
        svg.append(f'<text x="128" y="{y + 14}" text-anchor="end" class="gt{" gmoi" if l["id"] == moi else ""}">{e(l["equipe"][:20])}</text>')
        svg.append(f'<rect x="134" y="{y + 3}" width="{w:.1f}" height="15" rx="3" fill="{couleur}"/>')
        svg.append(f'<text x="{138 + w:.1f}" y="{y + 15}" class="gv">{fnum(v)}</text>')
        if i == NB_MONTEES - 1:
            ly = y + h_barre + 2
            svg.append(f'<line x1="0" x2="340" y1="{ly}" y2="{ly}" class="gl"/>')
            svg.append(f'<text x="338" y="{ly + 10}" text-anchor="end" class="glt">▲ zone de montée ({NB_MONTEES} places)</text>')
    for k in range(5):
        x = 134 + 180 * k / max_ppm
        svg.append(f'<text x="{x:.1f}" y="12" text-anchor="middle" class="ga">{k}</text>')
    svg.append("</svg>")
    graphique_ppm = "".join(svg)

    # ------------------------------------------------------------ bandeau
    bilan = f"{mon.get('gagnes', 0)}V {mon.get('nuls', 0)}N {mon.get('perdus', 0)}D"
    bandeau = f"""
<header class="bandeau">
  <div class="titre"><span class="maillot" aria-hidden="true"></span><div><h1>{e(noms.get(moi, ''))}</h1>
  <p>Foot à 7 semaine · 6ème division · saison 2026-2027</p></div></div>
  <div class="chiffres">
    <div><b>{rang if rang else '—'}<small>{'er' if rang == 1 else 'e'}</small></b><span>rang</span></div>
    <div><b>{points}</b><span>points</span></div>
    <div><b>{bilan}</b><span>bilan ({j} joués)</span></div>
    <div><b>{signe(mon.get('diff') or 0)}</b><span>diff. de buts</span></div>
    <div><b>{projection}</b><span>projection fin de saison<br>({fnum(ppm)} pts/match × {NB_MATCHS_SAISON})</span></div>
    <div><b>{maximum}</b><span>maximum possible<br>({restants} matchs restants)</span></div>
  </div>
  <div class="carte-noire"><h2>Points par match, toutes les équipes</h2>{graphique_ppm}</div>
</header>"""

    # ------------------------------------------------------------ prochain match
    prochains = [m for m in mes_matchs if not m["joue"] and dt(m) and dt(m) >= maintenant - timedelta(hours=3)]
    en_attente = [m for m in mes_matchs if not m["joue"] and dt(m) and dt(m) < maintenant - timedelta(hours=3)]
    if prochains:
        m = prochains[0]
        adv_id, adv = adversaire(m, moi)
        lieu = "Domicile" if m["dom_id"] == moi else "Extérieur"
        o = off.get(adv_id, {})
        info_adv = f"{o.get('rang')}e, {o.get('points')} pts, forme {pastilles(adv_id)}" if o else ""
        jours = (dt(m).date() - maintenant.date()).days
        quand = "aujourd'hui" if jours == 0 else "demain" if jours == 1 else f"dans {jours} jours"
        bloc_prochain = f"""<section class="carte"><h2>Prochain match</h2>
<p class="gros">{e(noms[moi])} <span class="vs">contre</span> {e(adv)}</p>
<p><b>{fdate(dt(m))}</b> ({quand}) · {lieu} · journée {m['journee']}</p>
<p class="muted">{e(m.get('lieu') or '')}</p>
<p>Adversaire : {info_adv}</p></section>"""
    else:
        bloc_prochain = '<section class="carte"><h2>Prochain match</h2><p class="muted">Aucun match à venir trouvé sur le site.</p></section>'
    if en_attente:
        bloc_prochain += '<section class="carte"><h2>Résultat pas encore publié</h2><ul class="liste">' + "".join(
            f"<li>{fdate(dt(m))} · J{m['journee']} · {e(m['dom'])} – {e(m['ext'])}</li>" for m in en_attente) + "</ul></section>"

    # ------------------------------------------------------------ forme
    lignes_forme = []
    for r, m in reversed(forme(moi)):
        p, c = buts(m, moi)
        _, adv = adversaire(m, moi)
        lignes_forme.append(f'<li><span class="f f{r}">{"V" if r == "V" else "N" if r == "N" else "D"}</span> <b>{p}-{c}</b> contre {e(adv)} <span class="muted">· {fdate(dt(m), False)} · {"dom." if m["dom_id"] == moi else "ext."}</span></li>')
    bloc_forme = f'<section class="carte"><h2>Forme : 5 derniers matchs</h2><ul class="liste">{"".join(lignes_forme) or "<li class=muted>Aucun match joué</li>"}</ul></section>'

    # ------------------------------------------------------------ 7 prochains jours
    semaine = [m for m in a_venir if dt(m) and maintenant - timedelta(hours=3) <= dt(m) <= maintenant + timedelta(days=7)]
    bloc_semaine = '<section class="carte"><h2>Matchs des 7 prochains jours</h2>' + (
        '<ul class="liste">' + "".join(
            f'<li{cls_moi(moi) if moi in (m["dom_id"], m["ext_id"]) else ""}><b>{fdate(dt(m))}</b> · J{m["journee"]}<br>{e(m["dom"])} – {e(m["ext"])}<br><span class="muted">{e(m.get("lieu") or "")}</span></li>'
            for m in semaine) + "</ul>" if semaine else '<p class="muted">Aucun match prévu.</p>') + "</section>"

    # ------------------------------------------------------------ stats division
    total_buts = sum(m["score_dom"] + m["score_ext"] for m in joues)
    v_dom = sum(1 for m in joues if m["score_dom"] > m["score_ext"])
    v_ext = sum(1 for m in joues if m["score_dom"] < m["score_ext"])
    nuls = len(joues) - v_dom - v_ext
    if joues:
        large = max(joues, key=lambda m: (abs(m["score_dom"] - m["score_ext"]), m["score_dom"] + m["score_ext"]))
        prolifique = max(joues, key=lambda m: (m["score_dom"] + m["score_ext"]))
    attaque = max(officiel, key=lambda l: l["bp"] or 0)
    defense = min([l for l in officiel if l["joues"]] or officiel, key=lambda l: (l["bc"] or 0) / (l["joues"] or 1))
    bloc_stats = f"""<section class="carte"><h2>Statistiques de la division</h2>
<div class="kpis">
<div><b>{len(joues)}/{len(matchs)}</b><span>matchs joués</span></div>
<div><b>{total_buts}</b><span>buts</span></div>
<div><b>{fnum(total_buts / len(joues), 1) if joues else '—'}</b><span>buts par match</span></div>
<div><b>{v_dom} / {nuls} / {v_ext}</b><span>victoires dom. / nuls / victoires ext.</span></div>
</div>
<ul class="liste">
{f"<li>Plus large écart : {e(large['dom'])} {large['score_dom']}-{large['score_ext']} {e(large['ext'])} <span class=muted>(J{large['journee']})</span></li>" if joues else ''}
{f"<li>Match le plus prolifique : {e(prolifique['dom'])} {prolifique['score_dom']}-{prolifique['score_ext']} {e(prolifique['ext'])} <span class=muted>(J{prolifique['journee']})</span></li>" if joues else ''}
<li>Meilleure attaque : {e(attaque['equipe'])} ({attaque['bp']} buts)</li>
<li>Meilleure défense (par match) : {e(defense['equipe'])} ({defense['bc']} encaissés en {defense['joues']} matchs)</li>
</ul></section>"""

    # ------------------------------------------------------------ classement complet
    lignes = []
    for l in officiel:
        monte = " monte" if (l["rang"] or 99) <= NB_MONTEES else ""
        lignes.append(
            f'<tr class="{"moi" if l["id"] == moi else ""}{monte}"><td>{l["rang"]}</td><td class="eq">{e(l["equipe"])}</td>'
            f'<td><b>{l["points"]}</b></td><td>{l["joues"]}</td><td>{fnum(l["points"] / l["joues"]) if l["joues"] else "—"}</td>'
            f'<td class="opt">{l["gagnes"]}</td><td class="opt">{l["nuls"]}</td><td class="opt">{l["perdus"]}</td>'
            f'<td class="opt">{l["bp"]}</td><td class="opt">{l["bc"]}</td><td>{signe(l["diff"] or 0)}</td>'
            f'<td class="forme">{pastilles(l["id"])}</td></tr>')
    bloc_classement = f"""<section class="carte large"><h2>Classement</h2>
<div class="defile"><table class="tab"><thead><tr><th>#</th><th class="eq">Équipe</th><th>Pts</th><th>J</th><th>Pts/M</th>
<th class="opt">G</th><th class="opt">N</th><th class="opt">P</th><th class="opt">BP</th><th class="opt">BC</th><th>Diff</th><th>Forme</th></tr></thead>
<tbody>{"".join(lignes)}</tbody></table></div>
<p class="muted">Classement officiel du site. Les {NB_MONTEES} premiers (fond vert) montent. Victoire 4 pts, nul 2, défaite 1, forfait 0.</p></section>"""

    # ------------------------------------------------------------ course à la montée
    lignes = []
    tous_max = {l["id"]: (l["points"] or 0) + 4 * (NB_MATCHS_SAISON - (l["joues"] or 0)) for l in officiel}
    pts_5e = sorted([l["points"] or 0 for l in officiel], reverse=True)[NB_MONTEES - 1] if len(officiel) >= NB_MONTEES else 0
    for l in officiel:
        p = l["points"] or 0
        rest = NB_MATCHS_SAISON - (l["joues"] or 0)
        proj = round(p / l["joues"] * NB_MATCHS_SAISON) if l["joues"] else 0
        menaces = sum(1 for tid, mx in tous_max.items() if tid != l["id"] and mx >= p)
        if menaces < NB_MONTEES:
            etat = '<span class="tag ok">montée assurée</span>'
        elif tous_max[l["id"]] < pts_5e:
            etat = '<span class="tag non">ne peut plus monter</span>'
        else:
            etat = '<span class="tag">en course</span>'
        lignes.append(f'<tr{cls_moi(l["id"])}><td>{l["rang"]}</td><td class="eq">{e(l["equipe"])}</td><td>{p}</td><td>{rest}</td>'
                      f'<td>{tous_max[l["id"]]}</td><td>{proj}</td><td>{signe(p - pts_5e)}</td><td>{etat}</td></tr>')
    bloc_course = f"""<section class="carte large"><h2>Course à la montée</h2>
<div class="defile"><table class="tab"><thead><tr><th>#</th><th class="eq">Équipe</th><th>Pts</th><th>Matchs restants</th><th>Max possible</th><th>Projection</th><th>Écart avec le 5e</th><th>État</th></tr></thead>
<tbody>{"".join(lignes)}</tbody></table></div>
<p class="muted">Projection = points par match × {NB_MATCHS_SAISON}. Max possible = points actuels + 4 × matchs restants.
« Montée assurée » : moins de {NB_MONTEES} autres équipes peuvent encore atteindre ce total. Les équipes n'ont pas toutes joué le même nombre de matchs.</p></section>"""

    # ------------------------------------------------------------ buts match par match
    if mes_joues:
        mx = max(max(buts(m, moi)) for m in mes_joues) or 1
        n = len(mes_joues)
        larg_col = max(18, 300 // n)
        w = n * larg_col + 30
        g = [f'<svg class="graph" viewBox="0 0 {w} 170" role="img" aria-label="Buts marqués et encaissés par match">',
             '<line x1="24" x2="100%" y1="80" y2="80" class="gl0"/>']
        for i, m in enumerate(mes_joues):
            p, c = buts(m, moi)
            x = 28 + i * larg_col
            hp, hc = 70 * p / mx, 70 * c / mx
            bw = larg_col - 6
            g.append(f'<rect x="{x}" y="{80 - hp:.1f}" width="{bw}" height="{hp:.1f}" rx="2" fill="var(--pour)"><title>{p} marqués contre {e(adversaire(m, moi)[1])}</title></rect>')
            g.append(f'<rect x="{x}" y="80" width="{bw}" height="{hc:.1f}" rx="2" fill="var(--contre)"><title>{c} encaissés contre {e(adversaire(m, moi)[1])}</title></rect>')
            g.append(f'<text x="{x + bw / 2:.1f}" y="{78 - hp:.1f}" text-anchor="middle" class="gv">{p}</text>')
            g.append(f'<text x="{x + bw / 2:.1f}" y="{92 + hc:.1f}" text-anchor="middle" class="gv">{c}</text>')
            g.append(f'<text x="{x + bw / 2:.1f}" y="166" text-anchor="middle" class="ga">J{m["journee"]}</text>')
        g.append("</svg>")
        graphique_buts = "".join(g)
    else:
        graphique_buts = '<p class="muted">Aucun match joué.</p>'
    bloc_buts = f"""<section class="carte"><h2>Buts marqués et encaissés, match par match</h2>
<p class="legende"><span class="pt" style="background:var(--pour)"></span> marqués <span class="pt" style="background:var(--contre)"></span> encaissés · dans l'ordre des dates</p>
{graphique_buts}</section>"""

    # ------------------------------------------------------------ domicile / extérieur
    def bilan_liste(ms):
        r = [resultat(m, moi) for m in ms]
        bp = sum(buts(m, moi)[0] for m in ms)
        bc = sum(buts(m, moi)[1] for m in ms)
        pts = sum(PTS[x] for x in r)
        return len(ms), r.count("V"), r.count("N"), r.count("D") + r.count("F"), bp, bc, pts

    def ligne_bilan(titre, ms):
        nb, v, n_, dd, bp, bc, pts = bilan_liste(ms)
        return f"<tr><td class=eq>{titre}</td><td>{nb}</td><td>{v}</td><td>{n_}</td><td>{dd}</td><td>{bp}-{bc}</td><td>{pts}</td><td>{fnum(pts / nb) if nb else '—'}</td></tr>"

    dom = [m for m in mes_joues if m["dom_id"] == moi]
    ext = [m for m in mes_joues if m["ext_id"] == moi]
    bloc_domext = f"""<section class="carte"><h2>Bilan domicile et extérieur</h2>
<div class="defile"><table class="tab"><thead><tr><th class="eq"></th><th>J</th><th>V</th><th>N</th><th>D</th><th>Buts</th><th>Pts</th><th>Pts/M</th></tr></thead>
<tbody>{ligne_bilan("Domicile", dom)}{ligne_bilan("Extérieur", ext)}</tbody></table></div>
<p class="muted">Domicile = équipe citée en premier sur le site.</p></section>"""

    # ------------------------------------------------------------ contre le haut de tableau
    top = [l["id"] for l in officiel if l["id"] != moi][:NB_MONTEES]
    lignes = []
    for m in mes_matchs:
        adv_id, adv = adversaire(m, moi)
        if adv_id not in top:
            continue
        if m["joue"]:
            r = resultat(m, moi)
            p, c = buts(m, moi)
            res = f'<span class="f f{r}">{"V" if r == "V" else "N" if r == "N" else "D"}</span> <b>{p}-{c}</b>'
        else:
            res = '<span class="muted">à venir</span>'
        lignes.append(f"<li>{res} contre {e(adv)} <span class=muted>({off.get(adv_id, {}).get('rang')}e) · {fdate(dt(m), False)} · {'dom.' if m['dom_id'] == moi else 'ext.'}</span></li>")
    nb, v, n_, dd, bp, bc, pts = bilan_liste([m for m in mes_joues if adversaire(m, moi)[0] in top])
    bloc_top = f"""<section class="carte"><h2>Contre le haut de tableau</h2>
<p>Contre les {NB_MONTEES} autres premiers actuels : <b>{v}V {n_}N {dd}D</b>, buts {bp}-{bc}, {pts} pts en {nb} matchs.</p>
<ul class="liste">{"".join(lignes)}</ul></section>"""

    # ------------------------------------------------------------ résultats et calendrier SWU
    lignes = []
    for m in mes_matchs:
        adv_id, adv = adversaire(m, moi)
        if m["joue"]:
            r = resultat(m, moi)
            p, c = buts(m, moi)
            res = f'<span class="f f{r}">{"V" if r == "V" else "N" if r == "N" else "D"}</span> {p}-{c}'
        else:
            res = '<span class="muted">' + ("en attente" if dt(m) and dt(m) < maintenant else "à venir") + "</span>"
        lignes.append(f"<tr><td>{fdate(dt(m))}</td><td>J{m['journee']}</td><td>{'Dom.' if m['dom_id'] == moi else 'Ext.'}</td>"
                      f"<td class=eq>{e(adv)}</td><td>{res}</td></tr>")
    bloc_cal = f"""<section class="carte large"><h2>Nos résultats et notre calendrier</h2>
<div class="defile"><table class="tab"><thead><tr><th>Date</th><th>J</th><th></th><th class="eq">Adversaire</th><th>Résultat</th></tr></thead>
<tbody>{"".join(lignes)}</tbody></table></div>
<p class="muted">Classé par date : certaines journées ont été jouées en avance ou sont reportées.</p></section>"""

    # ------------------------------------------------------------ tous les résultats
    options = "".join(f'<option value="{l["id"]}">{e(l["equipe"])}</option>' for l in sorted(officiel, key=lambda l: l["equipe"]))
    lignes = []
    for m in matchs:
        score = f"<b>{m['score_dom']}-{m['score_ext']}</b>" if m["joue"] else '<span class="muted">' + e(m.get("statut") or "à venir") + "</span>"
        moi_cls = ' class="moi"' if moi in (m["dom_id"], m["ext_id"]) else ""
        lignes.append(f'<tr data-e="{m["dom_id"]} {m["ext_id"]}" data-j="{1 if m["joue"] else 0}"{moi_cls}><td>{fdate(dt(m))}</td><td>J{m["journee"]}</td>'
                      f'<td class="eq r">{e(m["dom"])}</td><td>{score}</td><td class="eq">{e(m["ext"])}</td></tr>')
    bloc_tous = f"""<section class="carte large"><h2>Tous les matchs de la division</h2>
<div class="filtres"><label>Équipe <select id="filtre-eq"><option value="">Toutes</option>{options}</select></label>
<label>Afficher <select id="filtre-j"><option value="">Tous</option><option value="1">Joués</option><option value="0">À venir</option></select></label></div>
<div class="defile"><table class="tab" id="tous"><thead><tr><th>Date</th><th>J</th><th class="eq r">Domicile</th><th>Score</th><th class="eq">Extérieur</th></tr></thead>
<tbody>{"".join(lignes)}</tbody></table></div></section>"""

    # ------------------------------------------------------------ alertes
    bloc_alerte = ""
    if alertes:
        bloc_alerte = ('<section class="alerte"><h2>⚠ Attention : données à vérifier</h2>'
                       "<p>Les matchs lus sur le site ne redonnent pas exactement le classement officiel, ou une page n'a pas pu être lue. "
                       'Le classement affiché reste celui du site. Détails : <a href="debug/resume.txt">debug/resume.txt</a></p><ul>'
                       + "".join(f"<li>{e(a)}</li>" for a in alertes) + "</ul></section>")
    else:
        bloc_verif = f"Vérifié : les {len(joues)} matchs joués redonnent exactement le classement officiel."

    maj = datetime.fromisoformat(d["genere_le"])
    page = f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{e(noms.get(moi, 'SWU'))} · suivi de la saison</title>
<style>{CSS}</style></head>
<body>
{bandeau}
<main>
{bloc_alerte}
<div class="grille">
{bloc_prochain}
{bloc_forme}
{bloc_semaine}
{bloc_stats}
</div>
{bloc_classement}
{bloc_course}
<div class="grille">
{bloc_buts}
{bloc_domext}
{bloc_top}
</div>
{bloc_cal}
{bloc_tous}
</main>
<footer>
<p>Mis à jour le {fdate(maj)} (heure de Paris). {'' if alertes else bloc_verif}</p>
<p>Source : <a href="{e(d['url_classement'])}">football-loisir-amateur.fr</a> · Données : <a href="classement.csv">classement.csv</a> · <a href="matchs.csv">matchs.csv</a> · <a href="debug/resume.txt">diagnostic</a></p>
</footer>
<script>{JS}</script>
</body></html>"""
    site = RACINE / "site"
    site.mkdir(exist_ok=True)
    (site / "index.html").write_text(page, encoding="utf-8")

    with open(site / "classement.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Rang", "Équipe", "Points", "J", "G", "N", "P", "BP", "BC", "Diff", "Forfaits", "Pts/M", "Projection", "Max possible"])
        for l in officiel:
            w.writerow([l["rang"], l["equipe"], l["points"], l["joues"], l["gagnes"], l["nuls"], l["perdus"], l["bp"], l["bc"], l["diff"],
                        l["forfaits"], fnum(l["points"] / l["joues"]) if l["joues"] else "",
                        round(l["points"] / l["joues"] * NB_MATCHS_SAISON) if l["joues"] else "", tous_max[l["id"]]])
    with open(site / "matchs.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Journée", "Date", "Heure", "Domicile", "Extérieur", "Buts domicile", "Buts extérieur", "Statut", "Lieu"])
        for m in matchs:
            dd = dt(m)
            w.writerow([m["journee"], dd.strftime("%d/%m/%Y") if dd else "", dd.strftime("%H:%M") if dd else "", m["dom"], m["ext"],
                        "" if m["score_dom"] is None else m["score_dom"], "" if m["score_ext"] is None else m["score_ext"],
                        m.get("statut", ""), m.get("lieu", "")])

    resume = RACINE / "site" / "debug" / "resume.txt"
    resume.parent.mkdir(parents=True, exist_ok=True)
    texte = resume.read_text(encoding="utf-8") if resume.exists() else ""
    texte += "\nVérification du classement :\n" + ("\n".join(ecarts) if ecarts else f"OK, les {len(joues)} matchs joués redonnent le classement officiel") + "\n"
    resume.write_text(texte, encoding="utf-8")
    print("Vérification :", "OK" if not ecarts else f"{len(ecarts)} écart(s)")
    for a in ecarts:
        print(" -", a)
    print("Page générée :", site / "index.html")


CSS = """
:root{--fond:#f4f5f7;--carte:#fff;--texte:#14161a;--muted:#6b7280;--bord:#e3e5e8;--barre:#9aa3ad;--moi:#111;--pour:#16a34a;--contre:#dc2626;--vert:#e7f6ec;--accent:#facc15}
@media (prefers-color-scheme:dark){:root{--fond:#0d0f12;--carte:#171a1f;--texte:#e8eaed;--muted:#9aa1ab;--bord:#2a2f36;--barre:#59616b;--moi:#facc15;--pour:#22c55e;--contre:#ef4444;--vert:#11301d}}
*{box-sizing:border-box}
body{margin:0;font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--fond);color:var(--texte)}
a{color:inherit}
.bandeau{background:#000;color:#fff;padding:18px 14px 14px}
.bandeau .titre{display:flex;gap:12px;align-items:center;max-width:1100px;margin:0 auto}
.maillot{width:38px;height:38px;border-radius:9px;background:#000;border:2px solid #444;flex:none;position:relative}
.maillot:after{content:"7";position:absolute;inset:0;display:grid;place-items:center;font-weight:800;color:#facc15}
.bandeau h1{margin:0;font-size:1.25rem;letter-spacing:.02em}
.bandeau p{margin:2px 0 0;color:#b6bcc4;font-size:.85rem}
.chiffres{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;max-width:1100px;margin:14px auto 0}
.chiffres div{background:#16181c;border-radius:10px;padding:10px}
.chiffres b{display:block;font-size:1.45rem;color:#facc15;line-height:1.1}
.chiffres small{font-size:.7em}
.chiffres span{font-size:.75rem;color:#b6bcc4}
.carte-noire{max-width:1100px;margin:10px auto 0;background:#16181c;border-radius:10px;padding:10px}
.carte-noire h2{font-size:.95rem;margin:0 0 4px;color:#fff}
.carte-noire .gt{fill:#d4d8dd}.carte-noire .gmoi{fill:#facc15;font-weight:700}.carte-noire .gv,.carte-noire .ga{fill:#b6bcc4}
.carte-noire rect[fill="var(--barre)"]{fill:#59616b}.carte-noire rect[fill="var(--moi)"]{fill:#facc15}
.carte-noire .gl{stroke:#facc15}.carte-noire .glt{fill:#facc15}
main{max-width:1100px;margin:0 auto;padding:12px}
.grille{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}
.carte,.alerte{background:var(--carte);border:1px solid var(--bord);border-radius:12px;padding:14px;margin:0 0 12px}
.grille .carte{margin:0}
.grille{margin-bottom:12px}
.carte h2,.alerte h2{font-size:1.02rem;margin:0 0 8px}
.alerte{border-color:#f59e0b;background:#fff7e6;color:#5b3b00}
@media (prefers-color-scheme:dark){.alerte{background:#2d2205;color:#fde7b0}}
.muted{color:var(--muted)}
.gros{font-size:1.15rem;font-weight:700;margin:0 0 4px}
.vs{font-weight:400;color:var(--muted);font-size:.9rem}
.liste{list-style:none;margin:0;padding:0}
.liste li{padding:6px 0;border-bottom:1px solid var(--bord)}
.liste li:last-child{border-bottom:0}
.liste li.moi{font-weight:600}
.kpis{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-bottom:8px}
.kpis div{background:var(--fond);border-radius:8px;padding:8px}
.kpis b{display:block;font-size:1.15rem}.kpis span{font-size:.75rem;color:var(--muted)}
.f{display:inline-grid;place-items:center;width:20px;height:20px;border-radius:5px;font-size:.7rem;font-weight:700;color:#fff;margin-right:2px;vertical-align:middle}
.fV{background:#16a34a}.fN{background:#9ca3af}.fD,.fF{background:#dc2626}
.defile{overflow-x:auto;-webkit-overflow-scrolling:touch}
.tab{border-collapse:collapse;width:100%;font-size:.88rem;white-space:nowrap}
.tab th,.tab td{padding:6px 6px;text-align:center;border-bottom:1px solid var(--bord)}
.tab th{font-size:.75rem;color:var(--muted);font-weight:600}
.tab .eq{text-align:left;white-space:normal;min-width:120px}
.tab .r{text-align:right}
.tab tr.monte td{background:var(--vert)}
.tab tr.moi td{font-weight:700}
.tab tr.moi td.eq:before{content:"● "}
.tab .forme{text-align:left}
@media (max-width:600px){.tab .opt{display:none}.tab .eq{min-width:100px}}
.tag{font-size:.72rem;padding:2px 7px;border-radius:99px;background:var(--fond);border:1px solid var(--bord)}
.tag.ok{background:#16a34a;color:#fff;border-color:#16a34a}.tag.non{color:var(--muted)}
.graph{width:100%;height:auto;display:block}
.gt{font-size:10px;fill:var(--texte)}.gmoi{font-weight:700}
.gv{font-size:9px;fill:var(--muted)}.ga{font-size:9px;fill:var(--muted)}
.gl{stroke:var(--accent);stroke-dasharray:4 3}.glt{font-size:9px;fill:var(--accent)}
.gl0{stroke:var(--bord)}
.legende{font-size:.8rem;color:var(--muted);margin:0 0 6px}
.pt{display:inline-block;width:10px;height:10px;border-radius:2px;vertical-align:middle;margin:0 3px 0 6px}
.filtres{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px}
select{font:inherit;padding:6px 8px;border-radius:8px;border:1px solid var(--bord);background:var(--carte);color:var(--texte);max-width:100%}
footer{max-width:1100px;margin:0 auto;padding:6px 14px 30px;font-size:.8rem;color:var(--muted)}
"""

JS = """
(function(){var e=document.getElementById('filtre-eq'),j=document.getElementById('filtre-j');
function f(){var a=e.value,b=j.value;document.querySelectorAll('#tous tbody tr').forEach(function(r){
var ok=(!a||(' '+r.dataset.e+' ').indexOf(' '+a+' ')>=0)&&(!b||r.dataset.j===b);r.style.display=ok?'':'none';});}
e.addEventListener('change',f);j.addEventListener('change',f);})();
"""

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("ERREUR build :", exc, file=sys.stderr)
        raise
