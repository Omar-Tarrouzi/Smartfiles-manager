# SmartFiles

Projet Déploiement Développement Web, 5IAD G1. Version 0.3 : **Streamlit et analyses en arrière-plan**.

Connexion, bibliothèques privées, inventaire réel des fichiers, progression, annulation,
historique SQLite et relance après interruption. Les fichiers source restent inchangés.
L’interface principale est Streamlit ; la page HTML de la phase 1 reste disponible.

**Ce qui est analysé aujourd’hui :** noms, extensions, tailles, dates et catégories.
Le dossier `demo/` contient des exemples fictifs, mais le scanner lit réellement les fichiers
de la bibliothèque choisie. Compréhension visuelle, description des vidéos, recherche
sémantique et propositions de noms arrivent aux phases 3 à 5.

## Démarrer et apprendre — PowerShell

Prérequis : Python 3.11+ et uv. Depuis la racine du projet :

```powershell
uv sync --frozen
uv run python scripts/init_local.py
uv run flask --app app db upgrade
uv run flask --app app user-create --username omar
uv run flask --app app library-add --username omar --name Demo --path ./demo
uv run python app.py
```

Dans un **deuxième terminal**, depuis le même projet :

```powershell
uv run streamlit run streamlit_app.py
```

Choisir un mot de passe de 12 à 128 caractères lors de `user-create` (saisie masquée et confirmation).
Aucun compte ni mot de passe partagé n'est fourni. Le secret de signature est généré dans `.env`, ignoré par Git.
Ouvrir http://127.0.0.1:8501, se connecter et cliquer sur « Analyser ce dossier ».
Si la phase 1 est déjà installée, conserver le compte : seuls `uv sync --frozen`,
`uv run flask --app app db upgrade` et le redémarrage des deux serveurs sont nécessaires.
L’ancienne page HTML reste sur http://127.0.0.1:5000.
Après un redémarrage ou un rechargement de page, se reconnecter : l'historique reste présent.
`init_local.py` et `db upgrade` sont rejouables ; `user-create` et `library-add` refusent les doublons.

Pour apprendre : [TP phase 1](docs/PHASE_01_COMPRENDRE_ET_PRATIQUER.md),
[TP phase 2](docs/PHASE_02_STREAMLIT_ET_TACHES.md) et [guide PDF illustré](docs/PHASE_02_GUIDE.pdf).

## Autoriser une bibliothèque

Depuis le terminal du PC serveur, remplacer le chemin et le compte :

```powershell
uv run flask --app app root-add --path "C:/Users/VotreNom/Pictures/MonDossier"
uv run flask --app app library-add --username omar --name "Mes médias" --path "C:/Users/VotreNom/Pictures/MonDossier"
```

Redémarrer l’API. `root-add` ajoute une racine à `.env` en conservant le secret ; `library-add`
attribue le dossier à un compte. Si une variable système/terminal/Docker remplace les racines,
la modifier aussi. Le navigateur transmet un identifiant, jamais un chemin à autoriser.
Un dossier autorisé peut être partagé explicitement entre plusieurs comptes.

## Validation

```powershell
uv run pytest -q
uv run ruff check .
uv run flask --app app db check
```

Tests sur dossiers et bases temporaires : connexion, isolation, migrations, progression réelle,
annulation, erreurs, arrêt/reprise, bornes du scanner et interface Streamlit reliée à une vraie API.
[Résultats de validation](docs/VALIDATION.md).

## Docker local

Initialiser `.env` avec le script ci-dessus, démarrer Docker Desktop, puis :

```powershell
docker compose up --build -d
docker compose exec smartfiles .venv/bin/flask --app app user-create --username omar
docker compose exec smartfiles .venv/bin/flask --app app library-add --username omar --name Demo --path /data
docker compose down
```

Studio : http://127.0.0.1:8501 ; API : http://127.0.0.1:5000. La base du conteneur est distincte de la base locale ; elle persiste dans `smartfiles_state`.
`down` conserve ce volume. Les migrations s'appliquent au démarrage. `demo/` est monté en lecture seule.
Le rapport de validation précise si le conteneur a réellement été exécuté.

## Guides

- [Architecture](docs/ARCHITECTURE.md) et [API v1](docs/API.md).
- [Contrat OpenAPI](docs/openapi.json), importable dans Postman.
- [Développement](docs/DEVELOPMENT.md), [progression](docs/ROADMAP.md), [commits](docs/COMMITS.md).
- [Plan SmartFiles Studio](docs/SMARTFILES_STUDIO_PLAN.md) : objectif produit et évaluation à venir.
- [Aide-mémoire PDF](docs/AIDE_MEMOIRE_COURS.pdf) et [Markdown](docs/AIDE_MEMOIRE_COURS.md) : Streamlit, Gradio, Flask et commandes du cours.
- `SPECIFICATION.md` : cahier des charges original, distinct du périmètre effectivement livré.

Inspiration GameScope : séparer métier/API/interface, contrôler les permissions, persister l'historique,
tester et documenter les résultats. Le code et les données ML de GameScope ne sont pas importés.

## Limites actuelles

Application locale, ports liés à loopback. L'authentification ne constitue pas à elle seule une préparation
à l'hébergement public : HTTPS, limitation des tentatives de connexion, quotas et maintenance restent à prévoir.
La page garde le jeton en mémoire, sans localStorage ni cookie ; il expire après 30 minutes et la déconnexion
le révoque en base. Pas de récupération de mot de passe ou d'inscription publique à ce stade.
L'administrateur ayant accès au disque peut lire la base : les métadonnées ne sont pas chiffrées au repos.


L’exécuteur accepte une seule analyse à la fois pour toute l’installation ; les autres demandes
reçoivent HTTP 409. Limites par défaut : 10 000 fichiers, 100 000 entrées parcourues, 120 secondes.
L’annulation et la limite de temps sont coopératives : elles attendent la fin de l’accès disque en cours.
Un partage réseau bloqué ne peut donc pas être interrompu instantanément. Une seule instance API
par base SQLite ; le verrou local empêche les doubles exécuteurs. Les tâches interrompues ne sont
jamais relancées automatiquement. `POST /libraries/{id}/scans` renvoie désormais une tâche HTTP 202,
comme `/jobs` ; lire ensuite `/jobs/{id}` puis `/scans/{scan_id}`.
