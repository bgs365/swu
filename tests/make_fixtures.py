"""Fabrique des pages HTML de test à partir des données relevées sur le vrai site,
avec exactement la même structure HTML que le site (relevée le 06/12/2026).
Usage : python tests/make_fixtures.py <dossier_sortie>
"""
import html
import sys
from pathlib import Path

ICI = Path(__file__).parent
BASE = "https://football-loisir-amateur.fr"

NOMS = {}
for ligne in (ICI / "classement_reel.txt").read_text(encoding="utf-8").splitlines():
    c = ligne.split("|")
    NOMS[c[1]] = c[2]

LI_JOUE = """<li class="py-3 sm:py-4" data-testid="rencontre-{id}"> <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-xs text-gray-500 dark:text-gray-400 mb-2"> <span> <i class="bi bi-clock" aria-hidden="true"></i> {quand} · <i class="bi bi-geo-alt" aria-hidden="true"></i> {lieu} </span> <span class="inline-flex items-center px-2 py-0.5 rounded-full font-semibold bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300">{statut}</span> </div> <div class="grid grid-cols-[1fr_auto_1fr] items-center gap-2 sm:gap-4"> <div class="min-w-0 text-right"> <a href="{base}/teams/{a}" class="block truncate font-medium text-gray-900 dark:text-white"> {na} </a> </div> <div class="text-center"> <span class="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-gray-900 text-white text-lg font-bold tabular-nums" data-testid="score"> <span class="text-green-400">{sa}</span> <span class="text-gray-400">–</span> <span class="">{sb}</span> </span> </div> <div class="min-w-0 text-left"> <a href="{base}/teams/{b}" class="block truncate font-medium text-gray-900 dark:text-white "> {nb} </a> </div> </div> </li>"""

LI_AVENIR = """<li class="py-3 sm:py-4" data-testid="rencontre-{id}"> <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-xs text-gray-500 dark:text-gray-400 mb-2"> <span> <i class="bi bi-clock" aria-hidden="true"></i> {quand} · <i class="bi bi-geo-alt" aria-hidden="true"></i> {lieu} </span> <span class="inline-flex items-center px-2 py-0.5 rounded-full font-semibold bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300">{statut}</span> </div> <div class="grid grid-cols-[1fr_auto_1fr] items-center gap-2 sm:gap-4"> <div class="min-w-0 text-right"> <a href="{base}/teams/{a}" class="block truncate font-medium text-gray-900 dark:text-white "> {na} </a> </div> <div class="text-center"> <span class="inline-flex items-center px-3 py-1 rounded-lg bg-gray-100 text-gray-600 text-sm font-semibold tabular-nums"> {heure} </span> </div> <div class="min-w-0 text-left"> <a href="{base}/teams/{b}" class="block truncate font-medium text-gray-900 dark:text-white "> {nb} </a> </div> </div> </li>"""


def page(main):
    nav = " ".join(
        f'<li> <a href="{BASE}/championships/29/journees?season=2&amp;journee={n}" data-testid="pastille-journee-{n}" title="Journée {n}"> J{n} </a> </li>'
        for n in range(1, 27)
    )
    return (
        '<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>FLA</title></head><body>'
        f'<header><a href="{BASE}/teams">Équipes</a></header><main> <ol data-testid="pastilles-journees">{nav}</ol> {main} </main>'
        "<footer>© 2026 FLA</footer></body></html>"
    )


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    journees = {}
    cur = None
    for ligne in (ICI / "matchs_reels.txt").read_text(encoding="utf-8").splitlines():
        if ligne.startswith("J"):
            cur = int(ligne[1:])
            journees[cur] = []
            continue
        mid, entete, statut, equipes, centre = ligne.split("|")
        a, b = equipes.split(",")
        parts = entete.split(" · ")
        quand, lieu = " · ".join(parts[:2]), " · ".join(parts[2:])
        d = dict(id=mid, quand=quand, lieu=html.escape(lieu), statut=statut, a=a, b=b,
                 na=html.escape(NOMS[a]), nb=html.escape(NOMS[b]), base=BASE)
        if "–" in centre:
            sa, sb = [x.strip() for x in centre.split("–")]
            journees[cur].append(LI_JOUE.format(sa=sa, sb=sb, **d))
        else:
            journees[cur].append(LI_AVENIR.format(heure=centre, **d))
    for n, lis in journees.items():
        corps = (f'<section> <h2>Journée {n}</h2> <p>…</p> <ul class="divide-y">' + " ".join(lis) + "</ul> </section>")
        (out / f"journee-{n}.html").write_text(page(corps), encoding="utf-8")

    lignes = []
    for ligne in (ICI / "classement_reel.txt").read_text(encoding="utf-8").splitlines():
        pos, tid, nom, pts, j, ppm, g, n, p, bp, bc, diff, forf = ligne.split("|")
        lignes.append(
            f'<tr data-team-name="{html.escape(nom)}"> <td> <div class="flex items-center"> <span class="text-lg">{pos}</span> </div> </td>'
            f' <td> <a href="{BASE}/teams/{tid}"> {html.escape(nom)} </a> </td>'
            f' <td> <div><span class="rounded-full"> {pts} </span></div> </td> <td> <span class="text-gray-400">-</span> </td>'
            f" <td>{j}</td> <td>{ppm}</td> <td>{g}</td> <td>{n}</td> <td>{p}</td> <td>{bp}</td> <td>{bc}</td>"
            f' <td> <span class="font-bold"> {diff} </span> </td> <td> <span class="text-gray-400">{forf}</span> </td> </tr>'
        )
    entete = ('<thead> <tr> <th><span class="sm:hidden">#</span><span class="hidden sm:inline">Position</span></th> <th>Équipe</th>'
              ' <th><span class="sm:hidden">Pts</span><span class="hidden sm:inline">Points</span></th> <th>Pénalité</th> <th>J</th>'
              ' <th title="Points par match joué">Pts/M</th> <th>G</th> <th>N</th> <th>P</th> <th>BP</th> <th>BC</th> <th>Diff</th>'
              ' <th title="Nombre de forfaits cumulés">Forf.</th> </tr> </thead>')
    corps = f'<h1>Classement</h1><table class="w-full"> {entete} <tbody> {" ".join(lignes)} </tbody> </table>'
    (out / "classement.html").write_text(page(corps), encoding="utf-8")
    print("fixtures écrites dans", out)


if __name__ == "__main__":
    main()
