# Suivi de Seven Wonderz United (Foot à 7)

**👉 Voir la page : https://bgs365.github.io/swu/**

Page publique mise à jour automatiquement chaque matin vers 7h17 (heure de Paris),
à partir du site [football-loisir-amateur.fr](https://football-loisir-amateur.fr)
(championnat Foot à 7 semaine, 6ème division, saison 2026-2027).

## Comment ça marche
- `scraper/scrape.py` télécharge le classement et les 26 journées et écrit `data/donnees.json`.
  Chaque match est lu dans son bloc HTML (`<li data-testid="rencontre-…">`) : date, statut,
  équipes (liens `/teams/<id>`) et score.
- `scraper/build.py` vérifie que les matchs joués redonnent exactement le classement officiel
  (sinon un avertissement s'affiche sur la page) puis génère `site/index.html` et des CSV.
- `.github/workflows/maj.yml` lance les deux chaque matin et publie `site/` sur GitHub Pages.
  Lancement à la main : **Actions → Mise à jour → Run workflow**.

Aucune dépendance : Python 3 standard uniquement. Aucun compte ni service payant.

## Diagnostic
- `debug/resume.txt` : nombre de matchs lus par journée et résultat de la vérification.
- `debug/journee-N.txt` : texte lu sur chaque page de journée.
- `debug/classement.txt` : texte lu sur la page du classement.

## Test en local
```
python tests/make_fixtures.py /tmp/pages
SWU_PAGES_LOCALES=/tmp/pages python scraper/scrape.py
python scraper/build.py
```
Les pages de test reproduisent la structure du vrai site avec les données relevées le 6 décembre 2026.
