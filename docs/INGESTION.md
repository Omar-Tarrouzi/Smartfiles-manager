# Lot 3 · Ingestion automatique et suivi des services

La surveillance est facultative. Le fichier Compose principal reste utilisable seul. Les identifiants de bibliothèque de la base Windows et ceux de la base Docker peuvent désigner des dossiers différents.

```mermaid
flowchart LR
    D[Dossier autorisé] --> W[Watchdog dans Fichiers]
    W --> Q[Changements regroupés]
    P[Flux Prefect] -->|POST interne protégé| Q
    Q --> J[Tâche SQLite de Fichiers]
    J -->|Inventaire versionné| C[Catalogue]
    C --> R[Recherche dans Studio]
    M[Prometheus] -->|scrute| F[Fichiers, Catalogue et passerelle]
    G[Grafana] --> M
```

## Démarrer sur Docker Desktop

Utiliser la racine du dépôt. Libérer les ports 5000 et 8501 si le mode Windows les utilise déjà. Commencer avec la démo en lecture seule. Les commandes suivantes initialisent les clés et démarrent la pile de base.

```powershell
uv run python scripts/init_local.py
docker compose up --build -d
```

Si la base Docker est vide, créer le compte et la bibliothèque avec les commandes du [README](../README.md). Relever les identifiants Docker avec la commande suivante.

```powershell
docker compose exec files .venv/bin/python -c "from app import app; from smartfiles.models import Library; app.app_context().push(); print([(x.id,x.name) for x in Library.query.all()])"
```

Remplacer 1 par l’identifiant à surveiller. Plusieurs valeurs sont acceptées, séparées par des virgules. Conserver le même terminal PowerShell pour les commandes suivantes.

```powershell
$env:SMARTFILES_WATCH_IDS = "1"
$env:SMARTFILES_WATCH_MODE = "inventory"
docker compose -f compose.yaml -f compose.phase3.yaml up -d --wait
docker compose -f compose.yaml -f compose.phase3.yaml ps
```

| Interface | Vérification |
|---|---|
| [Studio](http://127.0.0.1:8501) | Consulter l’inventaire et relancer une recherche après actualisation de la page. |
| [Prefect](http://127.0.0.1:4200) | Ouvrir les exécutions de « SmartFiles ingestion ». |
| [Prometheus](http://127.0.0.1:9090/targets) | Les trois cibles de collecte doivent être accessibles. |
| [Grafana](http://127.0.0.1:3000/d/smartfiles) | Utiliser le compte admin et la valeur initiale de SMARTFILES_GRAFANA_PASSWORD dans le fichier privé .env. Le volume Grafana conserve les changements de mot de passe. |

Pour la démonstration, copier depuis Windows un petit PDF dans le dossier demo du projet. Attendre la fin du flux puis vérifier son apparition dans Studio. Retirer uniquement la copie de test et vérifier sa disparition du dernier inventaire. Ne pas versionner de fichiers privés. Sur certains montages Docker Desktop, le rattrapage périodique peut prendre deux minutes supplémentaires.

```powershell
docker compose -f compose.yaml -f compose.phase3.yaml logs --tail 30 orchestration
docker compose -f compose.yaml -f compose.phase3.yaml down
```

La commande d’arrêt conserve les volumes. Pour revenir au mode manuel, relancer uniquement la pile de base.

## Contrat et limites

- Fichiers vérifie les racines autorisées. La passerelle publique ne relaie pas le chemin interne. Le flux appelle `POST /internal/ingestion` avec une clé dédiée, sans chemin, identifiant utilisateur ni contenu. Les changements sont regroupés pendant trois secondes. Une analyse au maximum s’exécute à la fois.
- La liste des bibliothèques en attente vit en mémoire. Les tâches soumises et les inventaires sont persistants. Au premier appel puis toutes les 120 secondes, une comparaison des chemins, tailles et dates de modification rattrape les événements manqués. Une modification conservant les trois attributs peut passer inaperçue.
- Les métadonnées du dossier sont reparcourues. Les pages PDF et les descriptions valides sont réutilisées. Le catalogue reçoit un instantané complet après traitement. Les envois sont rejouables, avec une nouvelle tentative en cas de panne. Une suppression sur disque change l’inventaire courant et préserve l’historique.
- Le mode par défaut inventory inventorie les fichiers et les pages PDF. Le mode vision ajoute les descriptions et nécessite Ollama avec le modèle configuré. Les clips nécessitent aussi FFmpeg et ffprobe, absents de l’image de base. Tester les médias dans un environnement équipé.
- Les métriques HTTP agrégées de la passerelle, de Fichiers et du Catalogue sont disponibles sur /metrics. Les compteurs repartent à zéro au redémarrage. Les identités, chemins et demandes ne sont pas utilisés comme étiquettes.
- Le test `uv run --group ranking pytest tests/test_ingestion.py -q` utilise une bibliothèque temporaire, un observateur réel et un catalogue HTTP. Il pilote directement la route privée de Fichiers sans exiger Docker.
