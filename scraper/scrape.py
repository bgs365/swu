"""Télécharge le classement et les 26 journées du championnat sur football-loisir-amateur.fr
et écrit data/donnees.json.

Le site n'a pas d'API : on lit le HTML.
- Classement : le tableau dont l'en-tête contient « Équipe » et « BP ».
- Journées : chaque match est un bloc <li data-testid="rencontre-ID"> qui contient
  la date et l'heure, le statut (« Joué », « À venir »...), les deux liens /teams/<id>
  (domicile puis extérieur) et, si le match est joué, le score (data-testid="score").
Le texte lu de chaque page est écrit dans site/debug/ pour pouvoir diagnostiquer.

Seule la bibliothèque standard de Python est utilisée.
Variable d'environnement SWU_PAGES_LOCALES=<dossier> : lit des fichiers HTML locaux
(classement.html, journee-N.html) au lieu du site (pour les tests).
"""
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

RACINE = Path(__file__).resolve().parent.parent
BASE = "https://football-loisir-amateur.fr"
CHAMPIONNAT = 29
SAISON_PARAM = 2
SAISON_DEBUT = 2026  # saison 2026-2027 : août-décembre = 2026, janvier-juillet = 2027
NB_JOURNEES = 26
PARIS = ZoneInfo("Europe/Paris")

URL_CLASSEMENT = f"{BASE}/championships/{CHAMPIONNAT}/rankings?season={SAISON_PARAM}"
URL_JOURNEE = f"{BASE}/championships/{CHAMPIONNAT}/journees?season={SAISON_PARAM}&journee={{n}}"

EQUIPES = {
    29: "SEVEN WONDERZ UNITED", 192: "SPORTFIVE FC", 59: "LA TRICOLOR", 27: "ADB FUT7",
    301: "MERCENAIRES HÉRITAGE FOOTBALL CLUB", 55: "CALCETTO CDM", 188: "FC PELOTA B",
    382: "CHAMPIONNET SPORTS PARIS 18 C", 66: "RAJA PARIS", 166: "COLLECTIF F.A. F",
    137: "BAYERN DE MONIQUE", 117: "BLACK P FC B", 255: "ALLIANCE 3G", 110: "AS CEB B",
}

# ---------------------------------------------------------------- mini DOM

VIDES = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Noeud:
    def __init__(self, tag, attrs, parent=None):
        self.tag, self.attrs, self.parent, self.enfants = tag, dict(attrs), parent, []

    def texte(self):
        morceaux = []
        for e in self.enfants:
            morceaux.append(e if isinstance(e, str) else e.texte())
        return " ".join(m for m in morceaux if m)

    def tous(self, pred):
        for e in self.enfants:
            if isinstance(e, Noeud):
                if pred(e):
                    yield e
                yield from e.tous(pred)

    def premier(self, pred):
        return next(self.tous(pred), None)


class Lecteur(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.racine = Noeud("document", [])
        self.cur = self.racine
        self.ignore = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.ignore += 1
            return
        n = Noeud(tag, attrs, self.cur)
        self.cur.enfants.append(n)
        if tag not in VIDES:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.enfants.append(Noeud(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.ignore = max(0, self.ignore - 1)
            return
        n = self.cur
        while n is not self.racine and n.tag != tag:
            n = n.parent
        if n is not self.racine:
            self.cur = n.parent

    def handle_data(self, data):
        if self.ignore:
            return
        t = " ".join(data.split())
        if t:
            self.cur.enfants.append(t)


def lire_html(source):
    p = Lecteur()
    p.feed(source)
    p.close()
    return p.racine


def propre(t):
    return " ".join((t or "").split())


def id_equipe(a):
    m = re.search(r"/teams/(\d+)", a.attrs.get("href") or "")
    return int(m.group(1)) if m else None

# ---------------------------------------------------------------- téléchargement


def telecharger(url, fichier_local):
    dossier = os.environ.get("SWU_PAGES_LOCALES")
    if dossier:
        return (Path(dossier) / fichier_local).read_text(encoding="utf-8")
    derniere = None
    for essai in range(4):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (compatible; suivi-swu/1.0)",
                "Accept-Language": "fr-FR,fr;q=0.9",
            })
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001
            derniere = e
            time.sleep(3 * (essai + 1))
    raise RuntimeError(f"Impossible de télécharger {url} : {derniere}")

# ---------------------------------------------------------------- classement


def entier(t):
    t = propre(t).replace("+", "").replace("−", "-")
    m = re.search(r"-?\d+", t)
    return int(m.group(0)) if m else None


def lire_classement(doc):
    for table in doc.tous(lambda n: n.tag == "table"):
        ths = [propre(th.texte()) for th in table.tous(lambda n: n.tag == "th")]
        if not any("Équipe" in h for h in ths) or "BP" not in ths:
            continue
        # Les en-têtes peuvent contenir deux libellés (ex. « # Position ») : on garde le dernier mot.
        cols = [h.split(" ")[-1] if h else h for h in ths]
        lignes = []
        for tr in table.tous(lambda n: n.tag == "tr"):
            tds = [c for c in tr.enfants if isinstance(c, Noeud) and c.tag == "td"]
            if len(tds) < len(cols):
                continue
            val = {cols[i]: propre(tds[i].texte()) for i in range(len(cols))}
            lien = tds[cols.index("Équipe")].premier(lambda n: n.tag == "a")
            tid = id_equipe(lien) if lien else None
            lignes.append({
                "rang": entier(val.get("Position", "")),
                "id": tid,
                "equipe": val.get("Équipe"),
                "points": entier(val.get("Points", "")),
                "penalite": val.get("Pénalité", ""),
                "joues": entier(val.get("J", "")),
                "gagnes": entier(val.get("G", "")),
                "nuls": entier(val.get("N", "")),
                "perdus": entier(val.get("P", "")),
                "bp": entier(val.get("BP", "")),
                "bc": entier(val.get("BC", "")),
                "diff": entier(val.get("Diff", "")),
                "forfaits": entier(val.get("Forf.", "")),
            })
        if lignes:
            return cols, lignes
    return None, []

# ---------------------------------------------------------------- journées

RE_QUAND = re.compile(r"(\d{1,2})/(\d{1,2})\s*·\s*(\d{1,2})h(\d{2})")


def date_iso(jj, mm, hh, mi):
    annee = SAISON_DEBUT if mm >= 7 else SAISON_DEBUT + 1
    return datetime(annee, mm, jj, hh, mi, tzinfo=PARIS).isoformat()


def lire_journee(doc, n):
    matchs = []
    blocs = doc.tous(lambda e: e.tag == "li" and (e.attrs.get("data-testid") or "").startswith("rencontre-"))
    for li in blocs:
        mid = int(li.attrs["data-testid"].split("-", 1)[1])
        txt = propre(li.texte())
        liens = [a for a in li.tous(lambda e: e.tag == "a" and "/teams/" in (e.attrs.get("href") or ""))]
        ids = [id_equipe(a) for a in liens]
        badge = li.premier(lambda e: e.tag == "span" and "rounded-full" in (e.attrs.get("class") or ""))
        statut = propre(badge.texte()) if badge else ""
        entete = li.premier(lambda e: e.tag == "span")
        entete_txt = propre(entete.texte()) if entete else txt
        m = RE_QUAND.search(entete_txt) or RE_QUAND.search(txt)
        quand = date_iso(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))) if m else None
        lieu = entete_txt.split("·", 2)[2].strip() if entete_txt.count("·") >= 2 else ""
        score = li.premier(lambda e: (e.attrs.get("data-testid") or "") == "score")
        sd = se = None
        if score is not None:
            nums = re.findall(r"\d+", score.texte())
            if len(nums) >= 2:
                sd, se = int(nums[0]), int(nums[1])
        forfait = "forfait" in txt.lower()
        if len(ids) < 2 or None in ids[:2]:
            matchs.append({"id": mid, "journee": n, "erreur": "équipes introuvables", "texte": txt})
            continue
        dom, ext = ids[0], ids[1]
        matchs.append({
            "id": mid,
            "journee": n,
            "date": quand,
            "lieu": lieu,
            "statut": statut,
            "joue": sd is not None,
            "dom_id": dom,
            "ext_id": ext,
            "dom": EQUIPES.get(dom, propre(liens[0].texte())),
            "ext": EQUIPES.get(ext, propre(liens[1].texte())),
            "score_dom": sd,
            "score_ext": se,
            "forfait": forfait,
        })
    return matchs

# ---------------------------------------------------------------- principal


def main():
    debug = RACINE / "site" / "debug"
    debug.mkdir(parents=True, exist_ok=True)
    (RACINE / "data").mkdir(exist_ok=True)
    resume, alertes = [], []

    html = telecharger(URL_CLASSEMENT, "classement.html")
    doc = lire_html(html)
    (debug / "classement.txt").write_text(propre(doc.texte()), encoding="utf-8")
    cols, classement = lire_classement(doc)
    resume.append(f"Classement : {len(classement)} lignes, colonnes {cols}")
    if len(classement) == 0:
        (debug / "resume.txt").write_text("\n".join(resume + ["ERREUR : tableau du classement introuvable"]), encoding="utf-8")
        sys.exit("ERREUR : tableau du classement introuvable (voir site/debug/classement.txt)")

    matchs = []
    for n in range(1, NB_JOURNEES + 1):
        html = telecharger(URL_JOURNEE.format(n=n), f"journee-{n}.html")
        doc = lire_html(html)
        main_ = doc.premier(lambda e: e.tag == "main") or doc
        blocs = [propre(li.texte()) for li in main_.tous(lambda x: x.tag == "li" and (x.attrs.get("data-testid") or "").startswith("rencontre-"))]
        (debug / f"journee-{n}.txt").write_text(
            f"Journée {n} : {len(blocs)} blocs de match trouvés\n" + "\n".join(blocs)
            + "\n\n--- texte complet de la page ---\n" + propre(main_.texte()) + "\n", encoding="utf-8")
        ms = lire_journee(doc, n)
        erreurs = [m for m in ms if "erreur" in m]
        ok = [m for m in ms if "erreur" not in m]
        joues = sum(1 for m in ok if m["joue"])
        resume.append(f"Journée {n:2d} : {len(ok)} matchs lus, {joues} joués" + (f", {len(erreurs)} illisibles" if erreurs else ""))
        for e in erreurs:
            alertes.append(f"Journée {n} : match {e['id']} illisible ({e['erreur']})")
        if not ms:
            alertes.append(f"Journée {n} : aucun match trouvé")
        matchs.extend(ok)
        if not os.environ.get("SWU_PAGES_LOCALES"):
            time.sleep(0.5)

    vus, uniques = set(), []
    for m in matchs:
        if m["id"] not in vus:
            vus.add(m["id"])
            uniques.append(m)
    matchs = uniques

    resume.append(f"Total : {len(matchs)} matchs, dont {sum(m['joue'] for m in matchs)} joués")
    statuts = sorted({m["statut"] for m in matchs})
    resume.append(f"Statuts rencontrés : {statuts}")
    if len(matchs) != 182:
        alertes.append(f"{len(matchs)} matchs lus au lieu de 182")
    resume += ["Alertes :"] + (alertes or ["aucune"])

    donnees = {
        "genere_le": datetime.now(timezone.utc).astimezone(PARIS).isoformat(timespec="minutes"),
        "source": BASE,
        "url_classement": URL_CLASSEMENT,
        "url_journee": URL_JOURNEE,
        "mon_equipe": 29,
        "equipes": {str(k): v for k, v in EQUIPES.items()},
        "classement": classement,
        "matchs": matchs,
        "alertes_lecture": alertes,
    }
    (RACINE / "data" / "donnees.json").write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    (debug / "resume.txt").write_text("\n".join(resume) + "\n", encoding="utf-8")
    print("\n".join(resume))
    if not matchs:
        sys.exit("ERREUR : aucun match lu (voir site/debug/journee-N.txt)")


if __name__ == "__main__":
    main()
