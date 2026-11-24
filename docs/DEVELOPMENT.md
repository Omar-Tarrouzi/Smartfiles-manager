# Développement

## Organisation

```text
app.py                    Entrée Flask / Waitress
smartfiles/__init__.py     Fabrique et configuration
smartfiles/routes.py       Adaptateurs HTTP
smartfiles/safety.py       Validation des chemins
smartfiles/scanner.py      Métier en lecture seule
smartfiles/templates/     Interface Jinja
smartfiles/static/        JavaScript et CSS locaux
tests/                    Tests isolés dans des dossiers temporaires
demo/                     Petits exemples fictifs
docs/                     Architecture, API, roadmap, validation, commits
.github/workflows/        Contrôles Windows et Linux
```

`uv sync --frozen` installe le lock existant. Après modification volontaire des dépendances,
exécuter `uv lock`, puis `uv sync` et valider le changement de `uv.lock` dans le même commit.
Éviter de mélanger pip et uv dans le même environnement. Les tests n'utilisent aucun dossier personnel.
Pour les liens Windows, le test est sauté si le compte ne dispose pas du droit nécessaire.

## Avant chaque commit

1. `uv run ruff check .` et `uv run pytest -q`.
2. `git diff --check` puis relire `git diff` et `git diff --cached`.
3. Vérifier qu'aucun `.env`, document personnel, log ou environnement n'est suivi.
4. Mettre à jour les docs si le comportement change. Voir `COMMITS.md` pour les lots initiaux.

## Relation avec GameScope

GameScope sert d'exemple pédagogique pour la distribution, les tests et l'explication du déploiement.
SmartFiles conserve son domaine propre et son framework Flask. Aucun fichier SQLite, artefact ML,
document Office temporaire ou configuration IDE de GameScope n'est importé.

## Ajouts de la phase 1 (0.2)

- `models.py`, `extensions.py`, `auth.py`, `api.py`, `cli.py` : persistance, droits et API v1.
- `migrations/` : schéma versionné ; appliquer avec `uv run flask --app app db upgrade`.
- `scripts/init_local.py` : secret local généré sans écraser un secret existant.
- `docs/PHASE_01_COMPRENDRE_ET_PRATIQUER.md` : parcours d'apprentissage.

Après changement d'un modèle : générer `flask db migrate -m "description"`, relire la migration,
puis l'appliquer. `db check` doit confirmer que modèles et schéma versionné concordent.
Ne pas supprimer la base pour éviter d'écrire une migration. Ne pas partager `.env` ou `instance/`.


## Ajouts de la phase 2 (0.3)

`streamlit_app.py` et `frontend/client.py` sont le client HTTP ; `smartfiles/jobs.py` est
l’exécuteur ; la deuxième migration ajoute jobs. `tests/test_jobs.py` utilise des événements
pour démontrer qu’une requête finit avant son travail, puis contrôle annulation, exclusion et
relance. `tests/test_streamlit.py` exécute la vraie interface contre une API HTTP sur port temporaire.
Les tests ne lisent pas la base ni les dossiers de l’utilisateur. Le frontend ne doit jamais
importer les modèles Flask ou lire les sources directement. Une seule instance API par base.

Le contrat de création de scan a changé : l’ancien POST /scans est un alias de /jobs et répond
202 avec un Job. Le GET /scans/{id} et l’historique restent compatibles avec les anciens résultats.
