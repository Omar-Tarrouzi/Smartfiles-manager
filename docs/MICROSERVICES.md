# SmartFiles · Lot 2 en fonctionnement

```mermaid
flowchart LR
    U[Studio 8501] -->|API v1 et JWT| G[Passerelle 5000]
    G -->|Clé Fichiers et JWT| F[Fichiers 8030]
    F --> D[(Comptes, droits, inventaires et actions)]
    F --> P[Dossiers autorisés]
    F -->|Clé Catalogue et version| C[Catalogue 8020]
    C --> I[(Index SQLite)]
    C -->|Optionnel| R[Classement 8010]
    C --> O[Ollama]
    F -->|Analyse visuelle| O
```

## Lancer avec Docker Desktop

Depuis la racine, libérer au préalable les ports 5000 et 8501 si le mode Windows est actif.

```powershell
uv run python scripts/init_local.py
docker compose up --build -d
docker compose ps
```

Ouvrir [Studio](http://127.0.0.1:8501). Les commandes de création d’utilisateurs et de bibliothèques du [README](../README.md) passent par le conteneur `files`. Seul ce conteneur monte le dossier de démonstration, en lecture seule. Les volumes `smartfiles_state` et `catalog_state` sont distincts. La base Windows reste séparée. Ollama doit être joignable depuis les conteneurs via `host.docker.internal:11434`. Le classement conserve son profil Compose optionnel.

## Lancer sur Windows

Initialiser les clés et les tables une fois avec `uv run python scripts/init_local.py` puis `uv run flask --app app db upgrade`. Conserver le fichier privé `.env`. Exécuter chaque ligne suivante dans son propre terminal depuis le projet. Utiliser Ctrl+C pour arrêter chaque processus.

```powershell
.\.venv\Scripts\python.exe -m waitress --listen=127.0.0.1:8020 --call smartfiles.services:catalog
.\.venv\Scripts\python.exe -m waitress --listen=127.0.0.1:8030 --call smartfiles.services:files
.\.venv\Scripts\python.exe -m waitress --listen=127.0.0.1:5000 --call smartfiles.services:gateway
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py --server.address=127.0.0.1
```

Le lancement historique `app:app` reste disponible en mode intégré. Ne pas le démarrer en parallèle de Fichiers sur la même base. Les trois processus HTTP répondent sur `/health` indépendamment de leurs voisins.

## Suivre une recherche

1. La passerelle transmet la demande et le jeton à Fichiers avec une clé interne et un identifiant de requête. Fichiers vérifie le JWT, sa révocation et la propriété de la bibliothèque. Les comptes restent dans cette base pendant cette étape.
2. Fichiers calcule une empreinte de l’inventaire et du dernier rapport visuel. Il appelle `POST /libraries/{id}/{empreinte}/search`. Sur une version absente, il envoie le contenu par `PUT /libraries/{id}/{empreinte}`, puis réessaie la recherche. Le catalogue garde une version par bibliothèque. Une recherche sur un autre inventaire exige une empreinte différente.
3. Catalogue interprète les groupes, applique les filtres, recherche les médias et peut appeler le classement. Son index est une copie JSON dans SQLite, limitée à 64 Mio par envoi. La recherche parcourt les entrées en mémoire. Les vecteurs restent en cache mémoire. L’index contient des chemins relatifs et des descriptions privés.
4. Fichiers compare les octets des doublons, lit le texte des PDF à la demande et gère les aperçus. Une sélection ne déclenche aucune écriture. Il faut préparer puis confirmer un plan. En cas de coupure pendant une action, consulter l’historique avant toute nouvelle tentative.

## Démonstration et tests

Lancer `uv run python -m pytest tests/test_services.py -q`. Le test utilise des bases temporaires et de vrais appels HTTP vers Fichiers et Catalogue. Il vérifie la parité avec le mode intégré, les clés, les droits, la reconstruction, la copie, la mise à la corbeille, la restauration et les pannes.

Avec Compose, lancer une recherche, puis `docker compose stop catalog`. La sélection doit renvoyer 503 et les bibliothèques rester accessibles. Relancer avec `docker compose start catalog` et refaire la recherche.

La synchronisation par défaut se fait à la demande après analyse. Le [lot 3 optionnel](INGESTION.md) ajoute la surveillance automatique, Prefect et la supervision Prometheus/Grafana.
