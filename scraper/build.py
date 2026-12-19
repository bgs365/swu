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

    # ------------------------------------------------------------ outils d'affichage
    def nom(tid):
        return e(JOLIS.get(tid) or noms.get(tid, str(tid)))

    def rang_de(tid):
        return off.get(tid, {}).get("rang")

    def forme(tid, n=5):
        ms = [m for m in joues if tid in (m["dom_id"], m["ext_id"])]
        return [(resultat(m, tid), m) for m in ms[-n:]]

    def lettre(r):
        return "V" if r == "V" else "N" if r == "N" else "D"

    def classe(r):
        return "v" if r == "V" else "n" if r == "N" else "d"

    def mini_forme(tid):
        f = forme(tid)
        if not f:
            return '<span class="sub">—</span>'
        return '<span class="fm">' + "".join(
            f'<i class="{classe(r)}" title="{e(score_txt(m, tid))}">{lettre(r)}</i>' for r, m in f) + "</span>"

    def score_txt(m, tid):
        p, c = buts(m, tid)
        return f"{p}–{c} contre {JOLIS.get(adversaire(m, tid)[0]) or adversaire(m, tid)[1]}"

    def dom_ext(m):
        return "Dom" if m["dom_id"] == moi else "Ext"

    def heure(d):
        return f"{d.hour:02d}:{d.minute:02d}" if d else ""

    def jour(d):
        return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}" if d else "date inconnue"

    mes_matchs = [m for m in matchs if moi in (m["dom_id"], m["ext_id"])]
    mes_joues = [m for m in mes_matchs if m["joue"]]
    mon = off.get(moi, {})
    rang, points, j = mon.get("rang"), mon.get("points") or 0, mon.get("joues") or 0
    ppm = points / j if j else 0
    restants = NB_MATCHS_SAISON - j
    projection = round(ppm * NB_MATCHS_SAISON)
    maximum = points + 4 * restants
    nb_eq = len(officiel)

    def proj(l):
        return round(l["points"] / l["joues"] * NB_MATCHS_SAISON) if l["joues"] else 0

    def ppm_de(l):
        return l["points"] / l["joues"] if l["joues"] else 0

    tous_max = {l["id"]: (l["points"] or 0) + 4 * (NB_MATCHS_SAISON - (l["joues"] or 0)) for l in officiel}
    par_ppm = sorted(officiel, key=lambda l: (-ppm_de(l), l["rang"] or 99))
    par_proj = sorted(officiel, key=lambda l: (-proj(l), -(l["points"] or 0)))
    rang_ppm = next((i + 1 for i, l in enumerate(par_ppm) if l["id"] == moi), None)
    rang_proj = next((i + 1 for i, l in enumerate(par_proj) if l["id"] == moi), None)
    menaces = sum(1 for tid, mx in tous_max.items() if tid != moi and mx >= points)
    pts_5e = sorted([l["points"] or 0 for l in officiel], reverse=True)[NB_MONTEES - 1] if nb_eq >= NB_MONTEES else 0

    # ------------------------------------------------------------ titre et chapeau (tirés des chiffres)
    if menaces < NB_MONTEES:
        suite = "la montée est assurée"
    elif maximum < pts_5e:
        suite = "la montée n'est plus possible"
    else:
        suite = "la montée encore à jouer"
    place = "en tête" if rang == 1 else f"{rang}e" if rang else ""
    titre = f"{'En tête' if rang == 1 else place}, {suite}"
    if rang == 1 and nb_eq > 1:
        ecart = points - (officiel[1]["points"] or 0)
        rel = f"{signe(ecart)} sur le 2e"
    elif rang and rang > 1:
        ecart = (officiel[0]["points"] or 0) - points
        rel = f"à {ecart} point{'s' if ecart > 1 else ''} du 1er"
    else:
        rel = ""
    chapeau = f"{rang}{'ers' if rang == 1 else 'es'} avec {points} points en {j} matchs, {rel}. "
    if rang_ppm:
        chapeau += f"Aux points par match ({fnum(ppm)}), l'équipe est {rang_ppm}{'re' if rang_ppm == 1 else 'e'}. "
    if rang_proj:
        dedans = "dans les places de montée" if rang_proj <= NB_MONTEES else "hors des places de montée"
        chapeau += f"À ce rythme, elle finirait {rang_proj}{'re' if rang_proj == 1 else 'e'} avec {projection} points, {dedans}."

    # ------------------------------------------------------------ graphique points par match
    lignes = []
    for i, l in enumerate(par_ppm):
        v = ppm_de(l)
        us = " us" if l["id"] == moi else ""
        lignes.append(f'<div class="row{us}"><span class="t">{nom(l["id"])}</span><span class="bar"><i style="width:{v / 4 * 100:.1f}%;animation-delay:{i * 40}ms"></i></span><span class="v">{fnum(v)}</span></div>')
        if i == NB_MONTEES - 1:
            lignes.append(f'<div class="cut"><span>{NB_MONTEES} places de montée</span></div>')

    if nb_eq > 1 and rang == 1:
        note_pts = f"{signe(points - (officiel[1]['points'] or 0))} sur {nom(officiel[1]['id'])}"
    elif rang and rang > 1:
        note_pts = f"{(officiel[0]['points'] or 0) - points} de retard sur {nom(officiel[0]['id'])}"
    else:
        note_pts = ""
    tete = f"""<header class="tete">
<p class="eyebrow">Foot à 7 · 6ème division · 2026-2027</p>
<p class="equipe">{nom(moi)}</p>
<h1>{titre}</h1>
<p class="lead">{e(chapeau)}</p>
<div class="kpis">
<div class="kpi"><div class="l">Classement</div><div class="big">{rang or '—'}<small> / {nb_eq}</small></div><div class="n">Les {NB_MONTEES} premiers montent</div></div>
<div class="kpi"><div class="l">Points</div><div class="big">{points}</div><div class="n">{note_pts}</div></div>
<div class="kpi"><div class="l">Bilan G · N · P</div><div class="big">{mon.get('gagnes', 0)}·{mon.get('nuls', 0)}·{mon.get('perdus', 0)}</div><div class="n">V 4 pts, N 2, D 1</div></div>
<div class="kpi"><div class="l">Diff. de buts</div><div class="big">{signe(mon.get('diff') or 0)}</div><div class="n">{mon.get('bp', 0)} marqués · {mon.get('bc', 0)} encaissés</div></div>
<div class="kpi"><div class="l">Projection</div><div class="big">{projection}<small> pts</small></div><div class="n">au rythme actuel, sur {NB_MATCHS_SAISON}</div></div>
<div class="kpi"><div class="l">Maximum</div><div class="big">{maximum}<small> pts</small></div><div class="n">{restants} matchs restants</div></div>
</div></header>"""
    bloc_ppm = f"""<div class="card"><h2>Points par match</h2><p class="sub">La mesure qui compte quand les équipes n'ont pas joué autant de matchs</p>
{"".join(lignes)}
</div>"""

    # ------------------------------------------------------------ alerte
    bloc_alerte = ""
    if alertes:
        bloc_alerte = ('<div class="card alerte wide"><h2>Données à vérifier</h2>'
                       "<p>Les matchs lus sur le site ne redonnent pas exactement le classement officiel, ou une page n'a pas pu être lue. "
                       'Le classement affiché reste celui du site. Détails : <a href="debug/resume.txt">diagnostic</a>.</p><ul>'
                       + "".join(f"<li>{e(a)}</li>" for a in alertes) + "</ul></div>")

    # ------------------------------------------------------------ prochain match et forme
    prochains = [m for m in mes_matchs if not m["joue"] and dt(m) and dt(m) >= maintenant - timedelta(hours=3)]
    en_attente = [m for m in mes_matchs if not m["joue"] and dt(m) and dt(m) < maintenant - timedelta(hours=3)]
    if prochains:
        m = prochains[0]
        adv_id, _ = adversaire(m, moi)
        o = off.get(adv_id, {})
        info = f"Adversaire {o.get('rang')}e sur {nb_eq}, {o.get('points')} pts en {o.get('joues')} matchs, forme {mini_forme(adv_id)}" if o else ""
        bloc_prochain = f"""<div class="card nxt"><h2>Prochain match</h2><div class="d">{jour(dt(m))} · {heure(dt(m))} · journée {m['journee']}</div>
<div class="big">contre {nom(adv_id)}</div>
<div class="m">{"À domicile" if m["dom_id"] == moi else "À l'extérieur"} · {e(lieu_court(m.get('lieu')))}</div>
<div class="m">{info}</div></div>"""
    else:
        bloc_prochain = '<div class="card nxt"><h2>Prochain match</h2><p class="sub">Aucun match à venir trouvé sur le site.</p></div>'
    if en_attente:
        bloc_prochain += ('<div class="card"><h2>Résultat pas encore publié</h2><p class="sub">Match passé dont le score n\'est pas encore sur le site</p><ul class="plain">'
                          + "".join(f"<li>{jour(dt(m))} · J{m['journee']} · contre {nom(adversaire(m, moi)[0])}</li>" for m in en_attente) + "</ul></div>")

    f5 = forme(moi)
    bloc_forme = ('<div class="card"><h2>Forme</h2><p class="sub">5 derniers matchs, du plus ancien au plus récent</p><div class="pills">'
                  + "".join(f'<b class="{classe(r)}" title="{e(score_txt(m, moi))}">{lettre(r)}</b>' for r, m in f5)
                  + f'</div><p class="sub" style="margin-top:12px">{" · ".join(e(score_txt(m, moi).replace(" contre ", " ")) for r, m in f5) or "Aucun match joué"}</p></div>')

    semaine = [m for m in matchs if not m["joue"] and dt(m) and maintenant - timedelta(hours=3) <= dt(m) <= maintenant + timedelta(days=7)]
    if semaine:
        lignes = "".join(
            f'<tr{" class=us" if moi in (m["dom_id"], m["ext_id"]) else ""}><td>{jour(dt(m))}</td><td>{heure(dt(m))}</td>'
            f'<td class="r">{nom(m["dom_id"])}</td><td class="c">{rang_de(m["dom_id"]) or "–"} – {rang_de(m["ext_id"]) or "–"}</td><td>{nom(m["ext_id"])}</td></tr>'
            for m in semaine)
        bloc_semaine = f"""<div class="card wide"><h2>Les 7 prochains jours</h2><p class="sub">Les matchs de la division d'ici 7 jours, avec le rang actuel de chaque équipe</p><div class="scroll"><table><thead><tr><th>Date</th><th>Heure</th><th class="r">Domicile</th><th class="c">Rangs</th><th>Extérieur</th></tr></thead><tbody>
{lignes}</tbody></table></div></div>"""
    else:
        bloc_semaine = '<div class="card wide"><h2>Les 7 prochains jours</h2><p class="sub">Aucun match prévu dans la division d\'ici 7 jours.</p></div>'

    # ------------------------------------------------------------ la division
    total_buts = sum(m["score_dom"] + m["score_ext"] for m in joues)
    cartes = [f'<div class="card"><div class="sub" style="margin:0">Matchs joués</div><div class="big" style="font-size:40px">{len(joues)}</div><div class="sub" style="margin:0">sur {len(matchs)}</div></div>']
    if joues:
        cartes.append(f'<div class="card"><div class="sub" style="margin:0">Buts par match</div><div class="big" style="font-size:40px">{fnum(total_buts / len(joues), 1)}</div><div class="sub" style="margin:0">{total_buts} buts au total</div></div>')
    attaque = max(officiel, key=lambda l: l["bp"] or 0)
    defense = min([l for l in officiel if l["joues"]] or officiel, key=lambda l: ((l["bc"] or 0) / (l["joues"] or 1), l["bc"] or 0))
    cartes.append(f'<div class="card"><div class="sub" style="margin:0">Meilleure attaque</div><div class="big" style="font-size:26px">{nom(attaque["id"])}</div><div class="sub" style="margin:0">{attaque["bp"]} buts marqués</div></div>')
    cartes.append(f'<div class="card"><div class="sub" style="margin:0">Meilleure défense</div><div class="big" style="font-size:26px">{nom(defense["id"])}</div><div class="sub" style="margin:0">{defense["bc"]} buts encaissés en {defense["joues"]} matchs</div></div>')
    if joues:
        large = max(joues, key=lambda m: (abs(m["score_dom"] - m["score_ext"]), m["score_dom"] + m["score_ext"]))
        cartes.append(f'<div class="card"><div class="sub" style="margin:0">Plus large score</div><div class="big" style="font-size:40px">{large["score_dom"]}–{large["score_ext"]}</div><div class="sub" style="margin:0">{nom(large["dom_id"])} – {nom(large["ext_id"])}</div></div>')

    lignes = []
    for l in officiel:
        cls = []
        if l["id"] == moi:
            cls.append("us")
        if l["rang"] == NB_MONTEES:
            cls.append("cut")
        lignes.append(
            f'<tr class="{" ".join(cls)}" data-t="{l["id"]}"><td>{l["rang"]}</td><td>{nom(l["id"])}</td><td class="r w">{l["points"]}</td><td class="r">{l["joues"]}</td>'
            f'<td class="r">{l["gagnes"]}</td><td class="r">{l["nuls"]}</td><td class="r">{l["perdus"]}</td><td class="r">{l["bp"]}</td><td class="r">{l["bc"]}</td>'
            f'<td class="r">{signe(l["diff"] or 0)}</td><td class="r">{l["forfaits"] or 0}</td><td class="r">{fnum(ppm_de(l))}</td><td>{mini_forme(l["id"])}</td></tr>')
    bloc_classement = f"""<div class="card wide"><h2>Classement</h2><p class="sub">Trait pointillé : limite des {NB_MONTEES} places de montée. Forme : le plus récent à droite. Touchez une équipe pour sa fiche.</p><div class="scroll"><table><thead><tr><th>#</th><th>Équipe</th><th class="r">Pts</th><th class="r">J</th><th class="r">G</th><th class="r">N</th><th class="r">P</th><th class="r">BP</th><th class="r">BC</th><th class="r">Diff</th><th class="r" title="Forfaits">Forf.</th><th class="r">Pts/M</th><th>Forme</th></tr></thead><tbody>
{"".join(lignes)}</tbody></table></div></div>"""

    lignes = []
    for i, l in enumerate(par_proj):
        cls = []
        if l["id"] == moi:
            cls.append("us")
        if i == NB_MONTEES - 1:
            cls.append("cut")
        lignes.append(f'<tr class="{" ".join(cls)}" data-t="{l["id"]}"><td>{i + 1}</td><td>{nom(l["id"])}</td><td class="r">{l["points"]}</td><td class="r">{NB_MATCHS_SAISON - (l["joues"] or 0)}</td>'
                      f'<td class="r w">{proj(l)}</td><td class="r">{tous_max[l["id"]]}</td></tr>')
    bloc_course = f"""<div class="card wide"><h2>Course à la montée</h2><p class="sub">Classé par projection : points par match actuels × {NB_MATCHS_SAISON} matchs. Maximum : points actuels + 4 par match restant. Une indication, pas une prévision.</p><div class="scroll"><table><thead><tr><th>#</th><th>Équipe</th><th class="r">Pts</th><th class="r">Restants</th><th class="r">Projection</th><th class="r">Maximum</th></tr></thead><tbody>
{"".join(lignes)}</tbody></table></div></div>"""

    # ------------------------------------------------------------ détail de mon équipe
    if mes_joues:
        mx = max(max(buts(m, moi)) for m in mes_joues) or 1
        barres, etiquettes = [], []
        for m in mes_joues:
            p, c = buts(m, moi)
            r = resultat(m, moi)
            barres.append(f'<div class="gm" title="{jour(dt(m))} · {nom(adversaire(m, moi)[0])} · {p}–{c}"><span class="bp" style="height:{p / mx * 100:.0f}%"><b>{p}</b></span><span class="bc" style="height:{c / mx * 100:.0f}%"><b>{c}</b></span></div>')
            etiquettes.append(f'<div>{dt(m).day} {MOIS[dt(m).month - 1]}<br><span class="r{classe(r)}">{lettre(r)}</span></div>' if dt(m) else "<div></div>")
        graphique = (f'<div class="scroll"><div style="min-width:{len(mes_joues) * 44}px"><div class="gb" role="img" aria-label="Buts marqués et encaissés à chacun des {len(mes_joues)} matchs">' + "".join(barres)
                     + '</div><div class="gl">' + "".join(etiquettes) + "</div></div></div>")
    else:
        graphique = '<p class="sub">Aucun match joué.</p>'
    bloc_buts = f"""<div class="card wide"><h2>Buts, match par match</h2><div class="leg"><span><i style="background:var(--pitch)"></i>Marqués</span><span><i style="background:#5a564c"></i>Encaissés</span></div>{graphique}</div>"""

    def bilan(ms):
        r = [resultat(m, moi) for m in ms]
        return (len(ms), r.count("V"), r.count("N"), r.count("D") + r.count("F"),
                sum(buts(m, moi)[0] for m in ms), sum(buts(m, moi)[1] for m in ms), sum(PTS[x] for x in r))

    def ligne_bilan(t, ms):
        n, v, nn, dd, bp, bc, pts = bilan(ms)
        return f'<tr><td>{t}</td><td class="r">{n}</td><td class="r">{v}</td><td class="r">{nn}</td><td class="r">{dd}</td><td class="r">{bp}</td><td class="r">{bc}</td><td class="r w">{pts}</td></tr>'

    bloc_domext = f"""<div class="card"><h2>Domicile et extérieur</h2><p class="sub">Bilan selon le lieu du match</p><div class="scroll"><table><thead><tr><th>Lieu</th><th class="r">J</th><th class="r">G</th><th class="r">N</th><th class="r">P</th><th class="r">BP</th><th class="r">BC</th><th class="r">Pts</th></tr></thead><tbody>
{ligne_bilan("Domicile", [m for m in mes_joues if m["dom_id"] == moi])}{ligne_bilan("Extérieur", [m for m in mes_joues if m["ext_id"] == moi])}
</tbody></table></div></div>"""

    top = [l for l in officiel if l["id"] != moi][:NB_MONTEES]
    lignes = []
    for l in top:
        ms = [m for m in mes_matchs if l["id"] in (m["dom_id"], m["ext_id"])]
        jj = [m for m in ms if m["joue"]]
        txt = " · ".join(f'<span class="r{classe(resultat(m, moi))}">{lettre(resultat(m, moi))}</span> {buts(m, moi)[0]}–{buts(m, moi)[1]}' for m in jj) or "aucun"
        lignes.append(f'<tr><td>{l["rang"]}</td><td>{nom(l["id"])}</td><td>{txt}</td><td class="r">{len(ms) - len(jj)}</td></tr>')
    bloc_top = f"""<div class="card"><h2>Face au haut de tableau</h2><p class="sub">Contre les {NB_MONTEES} autres équipes les mieux classées</p><div class="scroll"><table><thead><tr><th>#</th><th>Adversaire</th><th>Joués</th><th class="r">À jouer</th></tr></thead><tbody>
{"".join(lignes)}</tbody></table></div></div>"""

    lignes = "".join(
        f'<tr><td>{jour(dt(m))}</td><td>{nom(adversaire(m, moi)[0])}</td><td>{dom_ext(m)}</td><td class="r">{buts(m, moi)[0]}–{buts(m, moi)[1]}</td><td class="r{classe(resultat(m, moi))}">{lettre(resultat(m, moi))}</td></tr>'
        for m in reversed(mes_joues))
    bloc_resultats = f"""<div class="card"><h2>Résultats</h2><p class="sub">Notre score en premier, le plus récent en haut</p><div class="scroll"><table><thead><tr><th>Date</th><th>Adversaire</th><th>Lieu</th><th class="r">Score</th><th>Rés.</th></tr></thead><tbody>
{lignes}</tbody></table></div></div>"""

    a_jouer = [m for m in mes_matchs if not m["joue"]]
    lignes = "".join(
        f'<tr><td>{jour(dt(m))}</td><td>{heure(dt(m))}</td><td>{nom(adversaire(m, moi)[0])}</td><td class="r">{rang_de(adversaire(m, moi)[0]) or "–"}</td><td>{dom_ext(m)}</td><td>{e(lieu_court(m.get("lieu")))}</td></tr>'
        for m in a_jouer)
    bloc_calendrier = f"""<div class="card"><h2>Calendrier</h2><p class="sub">Matchs à venir, avec le rang actuel de l’adversaire</p><div class="scroll" style="max-height:440px;overflow-y:auto"><table><thead><tr><th>Date</th><th>Heure</th><th>Adversaire</th><th class="r">Rang</th><th>Lieu</th><th>Terrain</th></tr></thead><tbody>
{lignes}</tbody></table></div></div>"""

    # ------------------------------------------------------------ statistiques supplémentaires
    def matchs_de(tid):
        return [m for m in joues if tid in (m["dom_id"], m["ext_id"])]

    def serie(tid):
        """Série en cours, plus longue série de victoires et plus longue série sans défaite."""
        rs = [lettre(resultat(m, tid)) for m in matchs_de(tid)]
        cours = 0
        for r in reversed(rs):
            if r != rs[-1]:
                break
            cours += 1
        plus_v = plus_inv = v = inv = 0
        for r in rs:
            v = v + 1 if r == "V" else 0
            inv = inv + 1 if r != "D" else 0
            plus_v, plus_inv = max(plus_v, v), max(plus_inv, inv)
        inv_cours = 0
        for r in reversed(rs):
            if r == "D":
                break
            inv_cours += 1
        return {"type": rs[-1] if rs else "", "n": cours, "plus_v": plus_v, "plus_inv": plus_inv, "inv_cours": inv_cours}

    def serie_txt(s):
        if not s["n"]:
            return "aucun match joué"
        mot = {"V": ("victoire", "victoires"), "N": ("nul", "nuls"), "D": ("défaite", "défaites")}[s["type"]]
        return f"{s['n']} {mot[s['n'] > 1]}" + (" de suite" if s["n"] > 1 else "")

    def pts_forme(tid, n=5):
        return sum(PTS[resultat(m, tid)] for m in matchs_de(tid)[-n:])

    def nets(tid):
        ms = matchs_de(tid)
        return sum(1 for m in ms if buts(m, tid)[1] == 0), sum(1 for m in ms if buts(m, tid)[0] == 0)

    moy_div = total_buts / (2 * len(joues)) if joues else 0
    top_ids = [l["id"] for l in officiel[:NB_MONTEES]]

    def calendrier_restant(tid):
        ms = [m for m in matchs if not m["joue"] and tid in (m["dom_id"], m["ext_id"])]
        rangs = [rang_de(adversaire(m, tid)[0]) for m in ms]
        rangs = [r for r in rangs if r]
        contre_top = sum(1 for m in ms if adversaire(m, tid)[0] in top_ids)
        return len(ms), (sum(rangs) / len(rangs) if rangs else None), contre_top

    # Objectif montée : il faut finir devant au moins {nb_eq - NB_MONTEES} équipes.
    autres = [l for l in officiel if l["id"] != moi]
    max_autres = sorted((tous_max[l["id"]] for l in autres), reverse=True)
    proj_autres = sorted((proj(l) for l in autres), reverse=True)
    if len(autres) >= NB_MONTEES:
        seuil_assure = max_autres[NB_MONTEES - 1] + 1
        cible_rythme = proj_autres[NB_MONTEES - 1] + 1
    else:
        seuil_assure = cible_rythme = 0
    reste_assure = max(0, seuil_assure - points)
    reste_rythme = max(0, cible_rythme - points)

    s_moi = serie(moi)
    nets_moi = nets(moi)
    lignes_obj = []
    if reste_assure == 0:
        lignes_obj.append(f"<div class=\"big\">Assurée</div><div class=\"m\">Au moins {nb_eq - NB_MONTEES} équipes ne peuvent plus nous dépasser.</div>")
    else:
        if restants:
            lignes_obj.append(f"<div class=\"big\">{reste_rythme}<small> pts à prendre</small></div><div class=\"m\">Au rythme actuel des autres, il faut finir vers {cible_rythme} pts : "
                              f"{fnum(reste_rythme / restants)} par match sur les {restants} restants (actuellement {fnum(ppm)}).</div>")
        sur = (f"il en faut encore {reste_assure} sur {4 * restants} possibles" if seuil_assure <= maximum
               else f"soit {reste_assure} de plus, plus que les {4 * restants} encore possibles : cela dépendra aussi des résultats des autres")
        lignes_obj.append(f"<div class=\"m\" style=\"margin-top:10px\">Pour être sûr de monter quoi qu'il arrive : {seuil_assure} pts, {sur}.</div>")
    bloc_objectif = ('<div class="card nxt"><h2>Objectif montée</h2><p class="sub">Calcul sur les points seuls : les égalités se jouent à la différence de buts</p>'
                     + "".join(lignes_obj) + "</div>")

    # La série est ajoutée à la fin de la carte Forme.
    bloc_forme = bloc_forme.replace("</p></div>", f'</p><p class="sub" style="margin:8px 0 0">Série en cours : <b style="color:var(--ink)">{serie_txt(s_moi)}</b> · invaincus depuis {s_moi["inv_cours"]} match{"s" if s_moi["inv_cours"] > 1 else ""} · record de la saison : {s_moi["plus_v"]} victoires de suite, {s_moi["plus_inv"]} matchs sans défaite</p></div>', 1) if f5 else bloc_forme

    bp_m = (mon.get("bp") or 0) / j if j else 0
    bc_m = (mon.get("bc") or 0) / j if j else 0
    bloc_attdef = f"""<div class="card"><h2>Attaque et défense</h2><p class="sub">Par match, comparé à la moyenne de la division ({fnum(moy_div, 1)} buts par équipe et par match)</p>
<div class="duo"><div><div class="sub" style="margin:0">Buts marqués</div><div class="big">{fnum(bp_m, 1)}</div><div class="sub" style="margin:0">{signe(round(bp_m - moy_div, 1)).replace('.', ',')} par rapport à la moyenne</div></div>
<div><div class="sub" style="margin:0">Buts encaissés</div><div class="big">{fnum(bc_m, 1)}</div><div class="sub" style="margin:0">{signe(round(bc_m - moy_div, 1)).replace('.', ',')} par rapport à la moyenne</div></div>
<div><div class="sub" style="margin:0">Sans encaisser</div><div class="big">{nets_moi[0]}</div><div class="sub" style="margin:0">match{"s" if nets_moi[0] > 1 else ""} sur {len(mes_joues)}</div></div>
<div><div class="sub" style="margin:0">Sans marquer</div><div class="big">{nets_moi[1]}</div><div class="sub" style="margin:0">match{"s" if nets_moi[1] > 1 else ""} sur {len(mes_joues)}</div></div></div></div>"""

    par_forme = sorted(officiel, key=lambda l: (-pts_forme(l["id"]), -ppm_de(l)))
    lignes = []
    for i, l in enumerate(par_forme):
        s = serie(l["id"])
        lignes.append(f'<tr class="{"us" if l["id"] == moi else ""}" data-t="{l["id"]}"><td>{i + 1}</td><td>{nom(l["id"])}</td><td class="r w">{pts_forme(l["id"])}</td>'
                      f'<td>{mini_forme(l["id"])}</td><td>{serie_txt(s)}</td><td class="r">{l["rang"]}</td></tr>')
    bloc_forme_div = f"""<div class="card wide"><h2>Forme du moment</h2><p class="sub">Points pris sur les 5 derniers matchs (20 au maximum) et série en cours</p><div class="scroll"><table><thead><tr><th>#</th><th>Équipe</th><th class="r">Pts</th><th>Forme</th><th>Série</th><th class="r">Rang</th></tr></thead><tbody>
{"".join(lignes)}</tbody></table></div></div>"""

    cal = {l["id"]: calendrier_restant(l["id"]) for l in officiel}
    par_cal = sorted(officiel, key=lambda l: (cal[l["id"]][1] if cal[l["id"]][1] is not None else 99))
    lignes = []
    for l in par_cal:
        n, moy, ct = cal[l["id"]]
        lignes.append(f'<tr class="{"us" if l["id"] == moi else ""}" data-t="{l["id"]}"><td>{nom(l["id"])}</td><td class="r">{l["rang"]}</td><td class="r">{n}</td>'
                      f'<td class="r w">{fnum(moy, 1) if moy is not None else "–"}</td><td class="r">{ct}</td></tr>')
    bloc_cal_div = f"""<div class="card wide"><h2>Difficulté du calendrier restant</h2><p class="sub">Rang moyen actuel des adversaires qui restent à jouer : plus il est bas, plus le calendrier est dur. Du plus dur au plus facile.</p><div class="scroll"><table><thead><tr><th>Équipe</th><th class="r">Rang</th><th class="r">À jouer</th><th class="r">Rang moy. adv.</th><th class="r">Contre le top {NB_MONTEES}</th></tr></thead><tbody>
{"".join(lignes)}</tbody></table></div></div>"""

    # Fiches équipes, affichées par le filtre de « Tous les résultats ».
    fiches = {}
    for l in officiel:
        tid = l["id"]
        s = serie(tid)
        n_cal, moy_cal, _ = cal[tid]
        face = [m for m in mes_matchs if tid in (m["dom_id"], m["ext_id"])] if tid != moi else []
        fiches[tid] = {
            "nom": JOLIS.get(tid) or noms.get(tid, str(tid)), "rang": l["rang"], "pts": l["points"], "j": l["joues"],
            "g": l["gagnes"], "n": l["nuls"], "p": l["perdus"], "bp": l["bp"], "bc": l["bc"], "forf": l["forfaits"] or 0,
            "ppm": fnum(ppm_de(l)), "proj": proj(l), "max": tous_max[tid],
            "forme": [lettre(resultat(m, tid)) for m in matchs_de(tid)[-5:]], "serie": serie_txt(s),
            "sansenc": nets(tid)[0], "cal": f"{n_cal} matchs, rang moyen des adversaires {fnum(moy_cal, 1)}" if moy_cal is not None else "aucun match à jouer",
            "face": [[jour(dt(m)), m["joue"], *(buts(m, moi) if m["joue"] else (None, None)), dom_ext(m)] for m in face],
        }
    fiches_js = json.dumps(fiches, ensure_ascii=False).replace("</", "<\\/")

    # ------------------------------------------------------------ tous les résultats
    puces = '<button type="button" data-v="0">Toutes les équipes</button>' + "".join(
        f'<button type="button" data-v="{l["id"]}">{nom(l["id"])}</button>' for l in officiel)
    donnees_js = json.dumps([[m["date"][:10] if m.get("date") else "", m["journee"], JOLIS.get(m["dom_id"]) or m["dom"], m["dom_id"],
                              m["score_dom"], m["score_ext"], JOLIS.get(m["ext_id"]) or m["ext"], m["ext_id"]] for m in reversed(joues)],
                            ensure_ascii=False).replace("</", "<\\/")
    bloc_tous = f"""<div class="puces" role="toolbar" aria-label="Choisir une équipe">{puces}</div><div id="fiche"></div>
<div class="card"><p class="sub" id="cnt"></p><div class="scroll"><table class="res"><thead><tr><th>Date</th><th>J.</th><th class="r">Domicile</th><th class="c">Score</th><th>Extérieur</th></tr></thead><tbody id="tb"></tbody></table></div></div>"""

    verif = (f"Les {len(joues)} résultats redonnent exactement le classement officiel." if not ecarts
             else "Attention : les résultats ne redonnent pas exactement le classement officiel (voir le diagnostic).")
    maj = datetime.fromisoformat(d["genere_le"])
    pied = f"""<footer class="pied">
<p>Données publiées le {jour(maj)} à {heure(maj)} (heure de Paris), source <a href="{e(d['url_classement'])}">football-loisir-amateur.fr</a>. {verif}</p>
<p><a href="classement.csv">classement.csv</a> · <a href="matchs.csv">matchs.csv</a> · <a href="debug/resume.txt">diagnostic</a></p>
</footer>"""
    page = f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0a0a0a"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"><meta name="apple-mobile-web-app-title" content="SWU">
<title>{nom(moi)}</title>
<style>{CSS}</style></head><body>
<main class="app">
<section class="tab" id="accueil" aria-label="Accueil">
{tete}
<div class="cards">
{bloc_alerte}
{bloc_prochain}
{bloc_forme}
{bloc_objectif}
{bloc_ppm}
</div>
</section>
<section class="tab" id="division" aria-label="Division">
<h1 class="titre">La division</h1>
<div class="stats">
{"".join(cartes)}
</div>
<div class="cards">
{bloc_classement}
{bloc_course}
{bloc_forme_div}
{bloc_cal_div}
{bloc_semaine}
</div>
<p class="note">Barème : victoire 4 points, nul 2, défaite 1, forfait 0. Égalité départagée par la différence de buts puis les buts marqués. Chaque équipe joue {NB_MATCHS_SAISON} matchs ; les {NB_MONTEES} premiers montent.</p>
</section>
<section class="tab" id="equipe" aria-label="Équipe">
<h1 class="titre">{nom(moi)}</h1>
<div class="cards">
{bloc_buts}
{bloc_attdef}
{bloc_domext}
{bloc_top}
{bloc_resultats}
{bloc_calendrier}
</div>
</section>
<section class="tab" id="resultats" aria-label="Résultats">
<h1 class="titre">Tous les résultats</h1>
{bloc_tous}
</section>
{pied}
</main>
<nav class="tabs" aria-label="Onglets">
<a href="#accueil"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11.5 12 4l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/></svg>Accueil</a>
<a href="#division"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h2v2H4zm4 0h12v2H8zM4 11h2v2H4zm4 0h12v2H8zM4 17h2v2H4zm4 0h12v2H8z"/></svg>Division</a>
<a href="#equipe"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 12a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zm-6.5 1a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zm13 0a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM12 13.5c-3.3 0-6 1.7-6 4V20h12v-2.5c0-2.3-2.7-4-6-4zM4.6 14.2C2.5 14.5 1 15.6 1 17v3h3.5v-2.5c0-1.3.4-2.4 1.1-3.3zm14.8 0c.7.9 1.1 2 1.1 3.3V20H23v-3c0-1.4-1.5-2.5-3.6-2.8z"/></svg>Équipe</a>
<a href="#resultats"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm0 2c.9 0 1.8.2 2.6.5L12 6.4 9.4 4.5c.8-.3 1.7-.5 2.6-.5zM6.4 6.2 9.6 8.6l-1.2 3.8-3.7.2A8 8 0 0 1 6.4 6.2zm1.9 12.2-1-3.7 3.2-.9 2.5 2.4-1.3 3.5a8 8 0 0 1-3.4-1.3zm5.6 1.3-1.2-3.4 2.4-2.5 3.3.9-1 3.6a8 8 0 0 1-3.5 1.4zm5.4-7.1-3.7-.2-1.2-3.8 3.2-2.4a8 8 0 0 1 1.7 6.4zM12 8.5l3 2.2-1.1 3.6h-3.8L9 10.7z"/></svg>Résultats</a>
</nav>
<script>{{const R={donnees_js},F={fiches_js};
{JS}}}</script></body></html>"""

    site = RACINE / "site"
    site.mkdir(exist_ok=True)
    (site / "index.html").write_text(page, encoding="utf-8")

    with open(site / "classement.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Rang", "Équipe", "Points", "J", "G", "N", "P", "BP", "BC", "Diff", "Forfaits", "Pts/M", "Projection", "Max possible"])
        for l in officiel:
            w.writerow([l["rang"], l["equipe"], l["points"], l["joues"], l["gagnes"], l["nuls"], l["perdus"], l["bp"], l["bc"], l["diff"],
                        l["forfaits"], fnum(ppm_de(l)) if l["joues"] else "", proj(l) if l["joues"] else "", tous_max[l["id"]]])
    with open(site / "matchs.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Journée", "Date", "Heure", "Domicile", "Extérieur", "Buts domicile", "Buts extérieur", "Statut", "Lieu"])
        for m in matchs:
            dd = dt(m)
            w.writerow([m["journee"], dd.strftime("%d/%m/%Y") if dd else "", dd.strftime("%H:%M") if dd else "", m["dom"], m["ext"],
                        "" if m["score_dom"] is None else m["score_dom"], "" if m["score_ext"] is None else m["score_ext"],
                        m.get("statut", ""), m.get("lieu", "")])

    resume = site / "debug" / "resume.txt"
    resume.parent.mkdir(parents=True, exist_ok=True)
    texte = resume.read_text(encoding="utf-8") if resume.exists() else ""
    texte += "\nVérification du classement :\n" + ("\n".join(ecarts) if ecarts else f"OK, les {len(joues)} matchs joués redonnent le classement officiel") + "\n"
    resume.write_text(texte, encoding="utf-8")
    print("Vérification :", "OK" if not ecarts else f"{len(ecarts)} écart(s)")
    for a in ecarts:
        print(" -", a)
    print("Page générée :", site / "index.html")


# Noms affichés (le site les écrit en majuscules). Une équipe absente garde le nom du site.
JOLIS = {
    29: "Seven Wonderz United", 192: "Sportfive FC", 59: "La Tricolor", 27: "ADB Fut7",
    301: "Mercenaires Héritage Football Club", 55: "Calcetto CDM", 188: "FC Pelota B",
    382: "Championnet Sports Paris 18 C", 66: "Raja Paris", 166: "Collectif F.A. F",
    137: "Bayern de Monique", 117: "Black P FC B", 255: "Alliance 3G", 110: "AS CEB B",
}


def lieu_court(lieu):
    """Raccourcit le nom du terrain pour l'affichage (le nom complet reste dans matchs.csv)."""
    if not lieu:
        return ""
    l = lieu
    remplacements = [
        ("Parc des Sports de Bobigny - terrain", "Bobigny, terrain"),
        ("Parc Municipal des Sports Vincennes - Stade Léo Lagrange n°4 (terrain Brahimi)", "Vincennes, Léo Lagrange n°4"),
        ("Parc départemental des sports de Marville Terrain", "Marville, terrain"),
        ("Parc interdépartemental des sports de Marville (Collectif F.A)", "Marville (Collectif F.A)"),
        ("Parc Sportif parisien de Puteaux", "Puteaux"),
    ]
    for a, b in remplacements:
        l = l.replace(a, b)
    return l


CSS = """
:root{color-scheme:dark;--bg:#0a0a0a;--card:#141414;--card2:#0f0f0f;--ink:#f3efe4;--mut:#a39d8d;--line:#2a2721;--pitch:#d4af37;--gold:#d4af37;--gold2:#f0cf6a;--bad:#c9483b;--warn:#8a8578;
--cond:"Avenir Next Condensed","Arial Narrow","Roboto Condensed","Helvetica Neue",Arial,sans-serif}
*{box-sizing:border-box;min-width:0}
html{-webkit-text-size-adjust:100%;scroll-padding-top:12px}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-x:clip;-webkit-tap-highlight-color:transparent}
a{color:inherit}
h1,h2,.big{font-family:var(--cond);font-weight:700;line-height:1.08;text-wrap:balance;margin:0}
.app{max-width:560px;margin:0 auto;padding:calc(env(safe-area-inset-top) + 16px) 16px calc(env(safe-area-inset-bottom) + 96px)}
@media(min-width:960px){.app{max-width:1120px;padding-left:32px;padding-right:32px}}
.js .tab{display:none}.js .tab.on{display:block;animation:fade .25s ease-out}
.tab+.tab{margin-top:40px}.js .tab+.tab{margin-top:0}
@keyframes fade{from{opacity:0;transform:translateY(6px)}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
.titre{font-size:34px;color:var(--gold);margin:0 0 14px}
.sub{color:var(--mut);font-size:13px;margin:0 0 12px}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
/* accueil */
.tete{margin-bottom:14px}
.tete .eyebrow{color:var(--gold);font-size:12px;margin:0 0 6px}
.tete .equipe{color:var(--mut);font-size:15px;font-weight:600;margin:0 0 6px}
.tete h1{font-size:36px;line-height:1.05}
.tete .lead{color:#d6d0c0;font-size:14px;line-height:1.45;margin:8px 0 14px;max-width:62ch}
.kpis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:10px;overflow:hidden}
@media(min-width:960px){.kpis{grid-template-columns:repeat(6,minmax(0,1fr))}}
.kpi{background:var(--card2);padding:12px}.kpi .l{font-size:12px;color:var(--mut)}.kpi .big{font-size:36px;color:var(--gold);white-space:nowrap}
.kpi .big small{font-size:16px;color:var(--mut)}.kpi .n{font-size:11px;color:var(--mut)}
/* cartes */
.cards{display:grid;grid-template-columns:minmax(0,1fr);gap:14px}
@media(min-width:960px){.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.card.wide{grid-column:1/-1}}
.card{background:var(--card);border:1px solid var(--line);border-top:2px solid var(--gold);border-radius:10px;padding:16px}
.card h2{font-size:24px;margin-bottom:4px}
.card h3{font:700 18px var(--cond);margin:14px 0 6px}
.alerte{border-top-color:var(--warn)}.alerte h2{color:var(--warn)}
.plain{margin:0;padding-left:18px}
.stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-bottom:14px}
@media(min-width:960px){.stats{grid-template-columns:repeat(5,minmax(0,1fr))}}
.stats .card{padding:12px}.stats .card .big{font-size:34px!important;color:var(--gold)}.stats .card .sub{font-size:12px}
.stats .card:nth-child(n+3) .big{font-size:20px!important;line-height:1.15}.stats .card:nth-child(5) .big{font-size:34px!important}
.note{color:var(--mut);font-size:12px;margin:14px 0 0}
.nxt .d{color:var(--mut);font-size:13px}.nxt .big{font-size:30px;margin:4px 0;color:var(--gold)}.nxt .m{color:var(--mut);font-size:13px}
.nxt .big small{font-size:16px;color:var(--mut)}
.pills{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}.pills b{width:40px;height:40px;border-radius:50%;display:grid;place-items:center;color:#fff;font:700 20px var(--cond)}
.pills .v,.fm .v{background:var(--gold);color:#000}.pills .d,.fm .d{background:var(--bad)}.pills .n,.fm .n{background:var(--warn)}
.fm{display:inline-flex;gap:2px;vertical-align:middle}.fm i{font-style:normal;width:16px;line-height:16px;text-align:center;border-radius:4px;color:#fff;font-size:9px;font-weight:700}
.fm .v{color:#000}
/* points par match */
.row{display:grid;grid-template-columns:minmax(0,128px) minmax(0,1fr) 38px;gap:8px;align-items:center;padding:3px 0;font-size:13px;color:#d6d0c0}
@media(min-width:960px){.row{grid-template-columns:minmax(0,200px) minmax(0,1fr) 42px}}
.row .t{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row .bar{height:12px;background:#1c1a16;border-radius:2px;overflow:hidden}.row .bar i{display:block;height:100%;background:#4a463d;border-radius:2px;transform-origin:left;animation:grow .7s ease-out both}
.row.us{color:var(--gold2);font-weight:700}.row.us .bar i{background:var(--gold2)}
.row .v{font:700 16px var(--cond);text-align:right}
.cut{border-top:2px dashed var(--gold);margin:6px 0;text-align:right}.cut span{font-size:11px;color:var(--gold)}
@keyframes grow{from{transform:scaleX(0)}}
/* tableaux */
table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
th{text-align:left;color:var(--mut);font-weight:500;font-size:12px;padding:8px 5px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:8px 5px;border-bottom:1px solid var(--line);white-space:nowrap}
.r{text-align:right}.c{text-align:center}tr.us td{background:rgba(212,175,55,.16);color:var(--gold2);font-weight:600}
tr.cut td{border-bottom:2px dashed var(--gold)}.w{font-weight:700}
tr[data-t]{cursor:pointer}tr[data-t]:hover td{background:rgba(255,255,255,.04)}tr.us[data-t]:hover td{background:rgba(212,175,55,.22)}
.rv{color:var(--gold);font-weight:700}.rd{color:var(--bad);font-weight:700}.rn{color:var(--warn);font-weight:700}
table.res{table-layout:fixed;font-size:13px}table.res th:nth-child(1){width:62px}table.res th:nth-child(2){width:30px}table.res th:nth-child(4){width:50px}
table.res td{overflow:hidden;text-overflow:ellipsis}
/* graphique des buts */
.gb{display:flex;align-items:flex-end;gap:10px;height:190px;padding-top:18px;border-bottom:1px solid var(--line)}
.gm{flex:1 0 34px;display:flex;gap:2px;align-items:flex-end;height:100%;justify-content:center}
.gm span{width:16px;border-radius:2px 2px 0 0;position:relative}
.gm span b{position:absolute;top:-16px;left:50%;transform:translateX(-50%);font-size:10px;font-weight:600;color:var(--mut)}
.gm .bp{background:var(--gold)}.gm .bc{background:#5a564c}
.gl{display:flex;gap:10px;font-size:10px;color:var(--mut);text-align:center;margin-top:4px}.gl div{flex:1 0 34px;white-space:nowrap}
.leg{display:flex;gap:16px;font-size:13px;color:var(--mut);margin-bottom:8px}.leg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px}
.duo{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.duo .big{font-size:32px;color:var(--gold)}
/* résultats */
.puces{display:flex;gap:8px;overflow-x:auto;padding-bottom:4px;margin-bottom:14px;scrollbar-width:none}.puces::-webkit-scrollbar{display:none}
.puces button{flex:none;font:500 14px system-ui,-apple-system,sans-serif;min-height:40px;padding:0 14px;border-radius:20px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer}
.puces button[aria-pressed=true]{background:var(--gold);border-color:var(--gold);color:#000;font-weight:700}
.puces button:focus-visible,.tabs a:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
#fiche .card{margin-bottom:14px}
.fg{display:grid;gap:10px}@media(min-width:960px){.fg{grid-template-columns:repeat(3,minmax(0,1fr))}}
.fg>div>span:first-child{display:block;color:var(--mut);font-size:12px}
/* pied et onglets */
.pied{color:var(--mut);font-size:12px;margin-top:18px}.pied p{margin:0 0 4px}.pied a{color:var(--gold)}
.tabs{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(env(safe-area-inset-bottom) + 10px);display:flex;gap:2px;padding:6px;
background:rgba(20,20,20,.86);-webkit-backdrop-filter:blur(16px) saturate(1.4);backdrop-filter:blur(16px) saturate(1.4);border:1px solid var(--line);border-radius:30px;box-shadow:0 8px 30px rgba(0,0,0,.5);z-index:10}
.tabs a{display:flex;flex-direction:column;align-items:center;gap:2px;min-width:78px;padding:6px 10px;border-radius:24px;text-decoration:none;font-size:11px;font-weight:600;color:var(--mut)}
.tabs svg{width:22px;height:22px;fill:currentColor}
.tabs a[aria-current=page]{color:var(--gold);background:#2a2410}
@media(max-width:380px){.tabs a{min-width:66px;padding:6px 6px}}
"""

JS = """
document.documentElement.classList.add("js");
const M=["janv.","févr.","mars","avr.","mai","juin","juil.","août","sept.","oct.","nov.","déc."];
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const dm=s=>{if(!s)return"";const[,m,d]=s.split("-").map(Number);return d+" "+M[m-1]};
const SW=29,tb=document.getElementById("tb"),cnt=document.getElementById("cnt"),puces=[...document.querySelectorAll(".puces button")];
let sel=0;
function draw(){const v=sel;const rows=R.filter(r=>!v||r[3]===v||r[7]===v);
tb.innerHTML=rows.map(r=>`<tr${r[3]===SW||r[7]===SW?' class="us"':''}><td>${dm(r[0])}</td><td>${esc(r[1])}</td><td class="r${r[4]>r[5]?' w':''}">${esc(r[2])}</td><td class="c">${r[4]}–${r[5]}</td><td class="${r[5]>r[4]?'w':''}">${esc(r[6])}</td></tr>`).join("");
cnt.textContent=rows.length+" match"+(rows.length>1?"s":"");
puces.forEach(b=>{const on=Number(b.dataset.v)===v;b.setAttribute("aria-pressed",on);if(on)b.scrollIntoView({block:"nearest",inline:"center"})});
fiche(v);}
function fiche(v){const el=document.getElementById("fiche"),x=F[v];if(!x){el.innerHTML="";return}
const pf=x.forme.map(r=>`<i class="${r==="V"?"v":r==="N"?"n":"d"}">${r}</i>`).join("");
const face=x.face.length?`<h3>Face à Seven Wonderz United</h3><p class="sub" style="margin:0 0 6px">Lieu et score du point de vue de SWU</p><ul class="plain">${x.face.map(f=>`<li>${esc(f[0])} · ${esc(f[4])} · ${f[1]?`<b>${f[2]}–${f[3]}</b>`:"à jouer"}</li>`).join("")}</ul>`:"";
el.innerHTML=`<div class="card"><h2>${esc(x.nom)} · ${x.rang}e, ${x.pts} pts</h2><div class="fg">
<div><span>Bilan</span>${x.g} G · ${x.n} N · ${x.p} P${x.forf?` · ${x.forf} forfait${x.forf>1?"s":""}`:""}</div>
<div><span>Buts</span>${x.bp} marqués · ${x.bc} encaissés · ${x.sansenc} sans encaisser</div>
<div><span>Points par match</span>${x.ppm} · projection ${x.proj} · max ${x.max}</div>
<div><span>Forme</span><span class="fm">${pf}</span> ${esc(x.serie)}</div>
<div><span>Calendrier restant</span>${esc(x.cal)}</div></div>${face}</div>`}
function route(){const[h,q]=(location.hash.slice(1)||"accueil").split("/");const id=document.getElementById(h)&&document.getElementById(h).classList.contains("tab")?h:"accueil";
document.querySelectorAll(".tab").forEach(s=>s.classList.toggle("on",s.id===id));
document.querySelectorAll(".tabs a").forEach(a=>a.setAttribute("aria-current",a.hash==="#"+id?"page":"false"));
if(id==="resultats"){sel=q&&F[q]?Number(q):0;draw()}
if(id==="equipe")document.querySelectorAll(".gb").forEach(g=>{const s=g.closest(".scroll");if(s)s.scrollLeft=s.scrollWidth})}
addEventListener("hashchange",()=>{route();scrollTo(0,0)});
puces.forEach(b=>b.addEventListener("click",()=>{location.hash=Number(b.dataset.v)?"resultats/"+b.dataset.v:"resultats"}));
document.querySelectorAll("tr[data-t]").forEach(tr=>{tr.tabIndex=0;tr.addEventListener("click",()=>{location.hash="resultats/"+tr.dataset.t});
tr.addEventListener("keydown",ev=>{if(ev.key==="Enter")location.hash="resultats/"+tr.dataset.t})});
route();draw();
"""

if __name__ == "__main__":
    main()
