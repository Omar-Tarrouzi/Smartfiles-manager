# Service de classement · mode observation

Le service FastAPI charge les coefficients exportés par la régression logistique de scikit-learn. Le fichier JSON est lu au démarrage et son empreinte SHA-256 abrégée identifie la version. Pour un modèle existant, sélectionner explicitement une version avec scripts.registry promote puis redémarrer le service.

## Démarrage local

Depuis la racine du dépôt, avec le modèle déjà entraîné dans `instance/ranking/reranker.json`, exécuter dans PowerShell :

```powershell
uv sync --group ranking --group ml
uv run --group ranking python -m scripts.init_ranking
uv run --group ranking uvicorn ranking_service.main:create_app --factory --env-file .env --host 127.0.0.1 --port 8010
```

L’initialisation ajoute la clé et l’adresse dans le fichier local .env. Redémarrer Flask pour les charger. Consulter [la santé du service](http://127.0.0.1:8010/health) ou [le contrat OpenAPI](http://127.0.0.1:8010/docs). Le modèle provient de [l’entraînement hors ligne](../scripts/ranking.py). Les données et clés locales sont exclues de Git.

## Vérification

Dans **Rechercher → Guidé**, choisir **Vidéos**, saisir « guitare » et activer la recherche par sens sur un inventaire décrit. Une mention indique le nombre de candidats évalués et la version. La comparaison concerne les recherches et regroupements sémantiques à sujet unique pour les images et vidéos, avec une couverture complète du lot de candidats par le moteur sémantique. Les dossiers mixtes sont traités groupe par groupe.

Flask conserve le classement hybride dans tous les cas. Quand le service est arrêté, trop lent ou renvoie une réponse invalide, l’API signale `ranking.status=fallback`. Pour désactiver l’observation, retirer SMARTFILES_RANKING_URL de .env et redémarrer Flask.

Le contrat POST /rank utilise X-API-Key et reçoit le nom du modèle d’embeddings et 1 à 100 candidats. Chaque candidat contient la similarité cosinus et les proportions de mots retrouvés dans le chemin, la description et les tags. Le tableau de probabilités suit l’ordre d’entrée. La base privée predictions.sqlite3 enregistre l’identifiant de requête, la position, la probabilité, la version et la date. Le champ order_changed indique si le tri par probabilité aurait modifié l’ordre. Cette information seule ne mesure pas la pertinence.

## Docker Compose

Avec la clé et le modèle préparés, démarrer le service seul ou la pile complète :

```powershell
docker compose --profile ranking up -d --build --wait ranking
docker compose --profile ranking ps
```

Pour connecter Flask exécuté dans Compose, définir `$env:RANKING_COMPOSE_URL = "http://ranking:8010"` puis lancer `docker compose --profile ranking up -d --build`. Le port du service reste interne au réseau Compose. Le modèle est monté en lecture seule et le journal SQLite est dans le volume ranking_state. Compose utilise host.docker.internal pour joindre Ollama sur l’hôte. La démonstration de bout en bout avec les descriptions du PC utilise le lancement Windows ci-dessus.
