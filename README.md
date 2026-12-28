# SmartFiles

[Rapport de projet](docs/rapport/SmartFiles.pdf) · [Schéma de soutenance](docs/rapport/Vue-ensemble.pdf) · [Démarrer et consulter MLflow et Grafana](docs/rapport/README.md)

## Essayer SmartFiles en local avec Docker

Avec Git, Docker et Docker Compose v2, lancez ces commandes dans un terminal. Le premier démarrage télécharge les dépendances. Aucun fichier `.env`, modèle IA ou compte préalable n’est nécessaire.

```sh
git clone https://github.com/Omar-Tarrouzi/Smartfiles-manager.git
cd Smartfiles-manager
docker compose -f compose.demo.yaml up -d --build --wait
docker compose -f compose.demo.yaml exec -T files cat /state/acces.txt
```

1. Ouvrez [SmartFiles sur ce PC](http://127.0.0.1:18502) avec le compte et le mot de passe que la dernière commande affiche. Le mot de passe est généré une fois pour cette installation.
2. Dans **Demande libre**, choisissez **Trier en 3 dossiers** puis **Afficher les fichiers ciblés**. Le premier inventaire comprend 18 fichiers. Vérifiez les trois groupes avant de confirmer, en laissant le PDF de trois pages hors de la sélection.

   | Groupe | Fichier attendu | Critère vérifié |
   |---|---|---|
   | Courts | `documents/demo-1.pdf` | Une seule page |
   | Mode | `vision/vetements-tshirt.png` | Image et nom de fichier |
   | Musique | `vision/guitare.mp4` | Vidéo et nom de fichier |

3. Essayez **Vieux PowerPoint** (deux archives) et **Doublons** (une copie CSV dont le contenu est identique).

Cette démo lance Studio, la passerelle, le service Fichiers et le Catalogue. Elle utilise les noms et les métadonnées de fichiers fictifs déjà inventoriés. Les changements restent dans les volumes Docker, sans accès à vos dossiers personnels. L’analyse visuelle par Ollama, l’entraînement et les tableaux de bord sont proposés séparément dans le [guide de soutenance](docs/rapport/README.md).

Pour arrêter les services en conservant le compte, les fichiers et l'historique, exécutez `docker compose -f compose.demo.yaml down`. Pour redémarrer ou appliquer une mise à jour du code, relancez la commande `up` ci-dessus.

## Documentation

[Démo du tri en plusieurs dossiers, choix de stockage et questions de soutenance](docs/RANGEMENT.md)

**[Guide de soutenance · services, ports, preuves et questions du professeur](docs/SOUTENANCE.md)**

**[Cahier des charges, choix techniques, dataset et entraînement](docs/CAHIER_DES_CHARGES.md)**

Projet Déploiement Développement Web, 5IAD G1. Version 0.4 avec **analyse visuelle locale des images et vidéos**.

SmartFiles inventorie un dossier autorisé, puis décrit ses images et des scènes
échantillonnées dans ses vidéos avec Ollama. L’historique SQLite conserve l’inventaire,
les descriptions, les mots-clés et leurs horodatages.

## Architecture microservices

[Ingestion automatique et supervision](docs/INGESTION.md) · Activer Watchdog, Prefect, Prometheus et Grafana sur les bibliothèques de son choix.

[Guide du lot 2 et schéma](docs/MICROSERVICES.md) · Studio → passerelle Flask → Fichiers → Catalogue → Classement optionnel. Docker Compose démarre le mode distribué. Le guide détaille aussi le lancement des processus Windows.

## Démarrer et apprendre en mode intégré — PowerShell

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

## Essayer la vision

Sur la machine qui exécute Flask, démarrer Ollama et vérifier que le modèle est installé avec
`ollama list`. S’il est absent, lancer `ollama pull qwen2.5vl:3b`.

Pour la vidéo, installer [FFmpeg et ffprobe](https://ffmpeg.org/download.html) et les mettre sur le PATH.
Sous Windows, on peut aussi placer les deux exécutables dans le sous-dossier local `instance/tools/`.

Dans Streamlit, choisir **Demo**, cocher **Décrire les images et vidéos avec Ollama** et lancer
l’analyse. `demo/vision/` contient une image et un clip de six secondes pour reproduire la démo.
L’analyse visuelle traite les médias compatibles dans la limite de temps de la tâche.
L’interface indique les fichiers décrits, en attente et en erreur. Relancez la vision
pour poursuivre. Les descriptions des fichiers inchangés sont réutilisées. Chaque vidéo
fournit jusqu’à trois images échantillonnées.
L’audio, la recherche sémantique et les suggestions de noms appartiennent à la suite du projet.

[TP et architecture de la phase 3](docs/PHASE_03_VISION.md).

## Voir les fichiers

Dans **Fichiers**, choisissez le dossier actif puis un fichier du dernier inventaire.
**Ouvrir le fichier** permet de lire les images, vidéos compatibles, fichiers texte
et le texte des diapositives PowerPoint. Le bouton de téléchargement donne accès à
l’original, y compris pour les formats sans aperçu. Limite de 16 Mio par fichier.
La même commande est disponible dans le détail d’un résultat ou dans un rapport.

## Rechercher ou préparer une action

Dans Streamlit, choisissez une bibliothèque déjà analysée. En **Guidé**, choisissez l’action,
le type de fichier et, si besoin, les mots-clés et la date de modification. En **Demande libre**,
saisissez par exemple « Regroupe mes vidéos de voiliers » ou « Supprime les PowerPoint de plus
de deux ans ». L’action peut être choisie d’avance ou déduite de la demande.

Les formulations courantes sont traitées directement. Les autres utilisent le modèle local
`llama3.2:3b` via Ollama.

Le résultat indique les critères retenus et les fichiers ciblés. L’aperçu fonctionne sur le dernier
inventaire et les descriptions visuelles disponibles. Avec le dossier Demo, lancez d’abord
une analyse avec Ollama et essayez « Regroupe mes vidéos de voiliers ».
Les actions **Regrouper**, **Supprimer** et **Nettoyer** proposent une liste à valider.
Le regroupement copie les fichiers dans un nouveau dossier. Pour les doublons,
**Nettoyer → Doublons exacts** compare leur contenu et indique la copie à conserver.
Supprimer et Nettoyer
déplacent les fichiers choisis en corbeille, avec restauration depuis **Historique**.

La recherche par sens sur les descriptions visuelles nécessite `ollama pull qwen3-embedding:0.6b`.
Si le modèle est indisponible, l’interface affiche les correspondances par mots. Cette
option n’élargit jamais les sélections de suppression ou de nettoyage.
[Voir le parcours complet et les limites](docs/SELECTION_ET_ACTIONS.md).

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
uv run python scripts/init_local.py
docker compose up --build -d
docker compose exec files .venv/bin/flask --app app user-create --username omar
docker compose exec files .venv/bin/flask --app app library-add --username omar --name Demo --path /data
docker compose down
```

Studio : http://127.0.0.1:8501 ; API : http://127.0.0.1:5000. La base du conteneur est distincte de la base locale ; elle persiste dans `smartfiles_state`.
`down` conserve ce volume. Les migrations s'appliquent au démarrage. `demo/` est monté en lecture seule.
Le Compose actuel exécute l’inventaire. Utiliser le lancement local ci-dessus pour la vision avec Ollama installé sur le PC.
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
