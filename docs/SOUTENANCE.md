# SmartFiles Studio · Guide de soutenance

**Problème.** Une recherche par nom retrouve difficilement une guitare dans un fichier appelé VID_042.mp4. Trier manuellement plusieurs centaines de documents et de médias demande aussi de vérifier chaque fichier avant de le déplacer.

**Proposition.** SmartFiles associe une recherche par contenu à des actions vérifiables. L’utilisateur peut demander « Déplace les PDF de deux pages maximum dans un dossier, les images de vêtements dans un autre et les vidéos avec une guitare dans un troisième ». Il peut ouvrir les résultats, examiner une scène, écarter une erreur, vérifier les destinations, confirmer chaque groupe et restaurer les fichiers depuis l’historique.

Le système traite les bibliothèques autorisées sur la machine de l’utilisateur. Le gain de temps reste à mesurer sur une tâche chronométrée. La valeur démontrable aujourd’hui tient à la combinaison du tri multimédia, du traitement local et de la restauration.

**Repères pour la soutenance** · Le [profil complet Windows](rapport/README.md) utilise Studio sur 8502, MLflow sur 5050 et cinq sondes via le relais 8140. La [démo Docker autonome](../README.md) utilise le port 18502, quatre services et des fichiers fictifs. Les sections suivantes décrivent aussi le profil distribué avec ingestion facultative, qui a ses propres ports.

## 1. Suivre une demande de bout en bout

```mermaid
flowchart LR
    U[Studio] --> G[Passerelle]
    G --> F[Fichiers]
    F --> D[(Dossiers et historique)]
    F --> C[Catalogue]
    F -->|Images et scènes| O[Ollama]
    C -->|Texte et vecteurs| O
    C -->|Caractéristiques numériques| R[Classement]
    F -->|Avis signé et vérifié| R
    R --> J[(Prédictions et avis)]
    P[Prefect] -->|Cycle de traitement| F
    M[Prometheus] --> G
    M --> F
    M --> C
    V[Grafana] --> M
```

1. **Ingestion.** Fichiers observe les bibliothèques choisies. Watchdog signale les changements. Les événements rapprochés sont regroupés pendant trois secondes. Prefect interroge une route interne protégée et suit les tâches. Une comparaison toutes les deux minutes rattrape les événements manqués.
2. **Extraction.** pypdf lit la longueur des PDF accessibles. Pillow prépare les images. FFmpeg et ffprobe extraient jusqu’à trois scènes vidéo sur un hôte équipé. Qwen2.5-VL produit les descriptions et les mots-clés en mode vision. Les descripteurs à jour sont réutilisés.
3. **Indexation.** Fichiers envoie au Catalogue un inventaire versionné. Un index est une représentation interrogeable des fichiers. Ici, SQLite conserve un instantané JSON par bibliothèque. Les vecteurs sont calculés à la demande et réutilisés en mémoire. Les métadonnées sont reparcourues à chaque réconciliation.
4. **Recherche.** Les règles usuelles ou Llama 3.2 convertissent le texte en critères. Le Catalogue vérifie les filtres exacts, puis associe les mots et la similarité sémantique. Un PDF sans longueur connue est exclu d’un filtre sur les pages. « Moins de deux » exclut deux, « deux maximum » l’inclut.
5. **Décision.** La sélection présente des candidats. Le service Fichiers vérifie à nouveau le propriétaire, les chemins et les versions avant l’écriture. Un plan expire après 30 minutes et concerne au plus 100 fichiers. Les suggestions par sens restent à sélectionner explicitement.

## 2. Services, ports et propriété des données

Un microservice est un processus qui expose un contrat réseau et peut être déployé séparément. SmartFiles a trois services métier, une passerelle et une interface. Docker Compose les relie par leurs noms DNS. Chaque port désigne le point d’entrée d’un service dans son environnement.

| Composant | Port | Rôle et preuve |
|---|---:|---|
| Studio · Streamlit | 8502 sur le PC, 8501 dans Compose | Écran de connexion, explorateur, demandes, aperçu et historique. Le port Windows a été choisi car 8501 était occupé. |
| Passerelle · Flask et Waitress | 5000 | Point d’entrée /api/v1, identifiant de requête, transmission du jeton. Test GET /health. |
| Fichiers · Flask | 8030 | Seul service métier accédant aux dossiers. JWT, révocations, autorisations, SQLite, analyses, copie, déplacement, renommage et corbeille. |
| Catalogue · Flask | 8020 | Index SQLite indépendant. PUT d’un inventaire et POST de recherche par version. Reconstruction à la demande. |
| Classement · FastAPI | 8010 | Profil facultatif ranking. POST /rank, POST /feedback et GET /evaluation protégés par clé. Journal SQLite privé. |
| Ollama | 11434 | Exécute les trois modèles préentraînés sur l’hôte. |
| Prefect | 4200 | Affiche l’état des flux. Le conteneur orchestration appelle Fichiers en sortie, sans port public. |
| Prometheus | 9090 | Interroge /metrics sur la passerelle, Fichiers et Catalogue toutes les dix secondes. |
| Grafana | 3000 | Dix panneaux pour examiner disponibilité, délais, erreurs, file et réutilisation. |
| MLflow local | Aucun port requis | Les expériences et le registre vivent dans instance/ranking/runs. L’interface MLflow est facultative. |

Les ports internes de Compose ne sont pas tous publiés sur Windows. La version Windows et Docker ont des bases séparées. Un compte créé sur le PC appartient à la base Windows. Le montage de démonstration de `compose.yaml` est en lecture seule. Le profil d’essai `compose.demo.yaml` utilise un volume indépendant modifiable. Utiliser une bibliothèque temporaire accessible en écriture pour la restauration.

## 3. Correspondance avec le tableau du cours

| Besoin et outils | État du projet | Pourquoi et comment le montrer |
|---|---|---|
| Programmer et traiter · Python, Pandas, scikit-learn | Intégré | Python relie les services. Pandas construit une ligne par paire requête–média. La régression logistique apprend quatre poids et un biais. [Entraînement](../scripts/ranking.py) |
| Terminal et environnements · Bash, venv, Poetry | Partiel | Bash exécute le laboratoire. uv crée .venv et utilise uv.lock. Le projet utilise uv pour la résolution des dépendances. Poetry reste à couvrir si son emploi est imposé. |
| Versionner · Git et GitHub | Intégré | Historique du code et des configurations. Le dépôt exclut les clés, les médias privés de travail et les bases locales. Les changements locaux doivent être publiés pour déclencher les workflows distants. |
| Tester · pytest et Pandera | Intégré | pytest vérifie les droits, les opérations, les communications et Studio. Pandera contrôle les colonnes, types, cibles binaires et bornes avant apprentissage. [Tests](../tests/) |
| Expériences · MLflow Tracking | Intégré | Journalise les paramètres, empreintes, coefficients et scores disponibles pour comparer les essais. Un essai désigne une exécution d’entraînement. |
| Versions · MLflow Model Registry | Intégré localement | Le registre attribue un numéro à un modèle archivé. Les alias active et previous permettent de sélectionner une version et de revenir à la précédente. [Registre](../scripts/registry.py) |
| Données et artefacts · DVC | Intégré localement | Une empreinte identifie le corpus et le modèle. Un pointeur léger peut être versionné avec Git. Les données restent dans le stockage local. [Gel des données](../scripts/freeze.py) |
| Exposer les prédictions · FastAPI | Intégré | Valide le lot, l’identité du modèle d’embedding et la clé X-API-Key. Enregistre le score et la version par prédiction. [API](../ranking_service/main.py) |
| Conteneuriser · Docker et Compose | Intégré | Services, volumes privés et contrôles de santé. Le profil ranking et la [surcharge d’ingestion](../compose.phase3.yaml) sont optionnels. |
| CI/CD · GitHub Actions | CI configurée, livraison en laboratoire à valider | Ruff et pytest sur Windows et Linux. Après succès sur main, le workflow construit l’image du classement et teste le service dans un cluster temporaire. [Workflow](../.github/workflows/ci.yaml) |
| Qualité ML · Evidently et statistiques | Scripts et API disponibles | Deux fenêtres de probabilités permettent de surveiller une dérive. Les corrections tardives permettent de calculer le score de Brier par version. [Dérive](../scripts/drift.py) |
| Supervision · Prometheus et Grafana | Vérifié sur trois services | Le test Docker a relevé trois cibles et dix panneaux. Le classement reste à instrumenter côté Prometheus. [Configuration](../monitoring/prometheus.yml) |
| Orchestration · Prefect | Intégré | Le flux suit les analyses et réessaie les appels réseau. Les tâches soumises sont persistées. Les événements en attente sont en mémoire. [Flux](../scripts/ingestion_flow.py) |
| Infrastructure · kind, Kubernetes et Terraform | [Déploiement et appels validés](https://github.com/Omar-Tarrouzi/Smartfiles-manager/actions/runs/52385567562/job/162037966850) | kind lance Kubernetes. Terraform crée deux ressources, un déploiement et un service. La CI vérifie la prédiction et l’avis avec des coefficients de test. [Script](../scripts/lab.sh) |
| Caractéristiques partagées · Feast | Complément non intégré | La même fonction calcule les quatre variables à l’entraînement et à l’inférence. Feast servirait à distribuer des caractéristiques versionnées à plusieurs consommateurs. [Calcul](../smartfiles/ranking.py) |

**Pourquoi le premier essai est-il rouge ?** Dans le [journal du 28 décembre](https://github.com/Omar-Tarrouzi/Smartfiles-manager/actions/runs/52385567562/job/162037966850), les lignes « Apply complete! », « successfully rolled out » et « Ranking and feedback OK » confirment le déploiement, la prédiction et le retour utilisateur. Docker a ensuite échoué à confirmer la suppression du nœud temporaire. Le workflow réessaie désormais cette étape et vérifie l’absence de nœuds restants. Ce laboratoire valide l’intégration du service, indépendamment de la qualité du modèle.

## 4. Dataset, entraînement et critères de décision

**Qu’apprend-on ?** Pour chaque paire, la cible vaut 1 si le fichier répond à la requête, 0 sinon. Un clip de chien peut être positif pour « animal de compagnie » et négatif pour « voilier ». Le modèle appris estime la pertinence d’un candidat déjà retrouvé.

| Lot local | Origine et calcul | Usage |
|---|---|---|
| Entraînement | Demo, 7 requêtes vidéo × 3 clips et 1 requête image × 1 photo | 22 paires, 9 positives et 13 négatives. Les réponses de référence sont définies dans [le script d’évaluation](../scripts/evaluate_selection.py). |

Le corpus privé demande **296 jugements** dans Annotation Studio, soit 24 images × 9 questions et 10 vidéos × 8 questions. Au 28 décembre, aucun jugement privé n’est enregistré. Le studio accepte Oui, Non et Incertain. Une réponse manquante ou incertaine bloque l’évaluation. Les trois copies exactes doivent avoir les mêmes réponses que leur original. Après dédoublage, on obtient 269 paires sur 31 médias.

| Lot du nouveau protocole | Médias distincts | Paires | Rôle |
|---|---|---:|---|
| Entraînement | 13 images et 6 vidéos | 165 | Ajuster les modèles sur les quatre variables |
| Validation | 4 images et 2 vidéos | 52 | Comparer les modèles et les deux moteurs sur NDCG@5 |
| Test | 4 images et 2 vidéos | 52 | Évaluer une seule fois le choix figé |

Les familles de requêtes peuvent se répéter et des variantes d’un même clip peuvent avoir des empreintes distinctes. Ce protocole teste surtout la généralisation à de nouveaux fichiers. Les deux vidéos de chaque lot d’évaluation imposent de rester prudent.

Sur le PC configuré, **après annotation**, exécuter `python -m scripts.evaluate_studio` pour la validation. L’empreinte couvre réponses, lots, code, modèle d’embedding, seuil et versions des bibliothèques. Les variables d’entraînement sont enregistrées avec la décision. `python -m scripts.evaluate_studio --test` recharge ces variables et verrouille le résultat final. À égalité, la recherche hybride garde la priorité. Les essais de ce protocole sont séparés de l’ancienne comparaison sur 22 paires.

**Comment s’effectue la prédiction ?** Qwen3 Embedding 0.6B produit un vecteur de 256 valeurs normalisées pour chaque texte. Le produit scalaire mesure la similarité cosinus. Le seuil de 0,59 filtre les suggestions sur au plus 100 médias. Le script calcule la similarité, puis trois proportions de mots communs avec le chemin, la description et les tags. La régression logistique pondérée combine ces quatre valeurs et applique une sigmoïde. Le résultat est un score compris entre 0 et 1. Les modèles Ollama restent préentraînés.

**Quel résultat annoncer ?** Sur les 22 paires de la démo historique, le rappel passe de 3/9 à 9/9 avec la recherche hybride. La logistique à quatre signaux atteint F1 = 0,875. Elle reste en observation car le premier rang est déjà correct pour les six requêtes positives de ce petit jeu. Les [preuves MLflow du rapport](rapport/README.md) permettent de recalculer ces mesures.

**Comment évaluer ?** Comparer sur les mêmes candidats la pertinence au premier rang et la précision à cinq, avec au dénominateur le minimum entre cinq et le nombre de fichiers du type concerné. Mesurer aussi les réponses pertinentes manquées. Un reclassement seul ne récupère pas un candidat absent. Pour les avis tardifs, le score de Brier est la moyenne de (probabilité − réponse)². Plus il est faible, mieux les probabilités correspondent aux avis reçus. Afficher le nombre d’avis, car les utilisateurs peuvent corriger surtout les erreurs.

## 5. Manipulations à présenter

Depuis PowerShell à la racine du projet. Les scripts ML utilisent les groupes de dépendances correspondants. Le poste de développement possède déjà le jeu figé. Les commandes de promotion sont à réserver à un candidat évalué.

```powershell
uv sync --frozen --group ranking --group ml
.\.venv\Scripts\python.exe -m scripts.freeze
.\.venv\Scripts\python.exe -m scripts.registry list
uv run --python 3.12 scripts/drift.py --simulate
```

- **DVC** sauvegarde les fichiers dans instance/dvc-storage et les pointeurs dans datasets. Conserver le stockage local pour pouvoir retrouver les versions.
- **Dérive** ouvre le rapport instance/ranking/drift-simulation.html après génération. La simulation compare deux distributions artificielles. Pour les observations réelles, retirer --simulate. La commande attend 200 scores d’une même version par défaut.
- **Corrections** activer le classement, chercher un seul sujet dans les vidéos ou images avec la recherche par sens, ouvrir les détails et voter. Chaque avis est associé à la requête et à la position du candidat. Un nouveau vote remplace le précédent. Les avis en ligne et le fichier d’annotation hors ligne ont des rôles distincts.
- **Évaluation hors ligne** dans Historique, ouvrir le rapport figé et utiliser Évaluer la recherche. Les réponses vont dans labels.json. Seuls les lots entièrement annotés produisent des scores de validation ou de test.

```powershell
.\.venv\Scripts\python.exe -m scripts.ranking train
.\.venv\Scripts\python.exe -m scripts.registry list
```

L’entraînement écrit candidate.json. Si un modèle est déjà servi, le nouveau reste candidat. Pour promouvoir la version 2 après examen, remplacer 2 par le numéro réel. Redémarrer le classement après chaque changement et vérifier la version dans /health. La restauration requiert une version précédente.

```powershell
.\.venv\Scripts\python.exe -m scripts.registry promote --version 2
.\.venv\Scripts\python.exe -m scripts.registry rollback
```

Le registre et le service utilisent deux identifiants complémentaires. MLflow donne un numéro de version. FastAPI fournit les 16 premiers caractères de l’empreinte du fichier chargé. La commande list permet de les rapprocher.

### Résultats du contrôle local

Le registre identifie la version 1 du modèle servi. DVC a enregistré le dataset et le modèle dans l’instantané `snapshot-ebd6a5a23091d15a`. Huit tests ciblés ont réussi, dont le passage à un autre modèle puis le retour au premier sur un registre temporaire. Les vérifications de syntaxe couvrent Bash, HCL et le workflow YAML. L’exécution du cluster reste à confirmer.

Le rapport Evidently de simulation compare 100 scores de moyenne 0,697 à 100 scores de moyenne 0,317. Il détecte une dérive de la seule variable surveillée, la probabilité. Cette expérience sert à vérifier la détection. Les données annotées indépendantes seront nécessaires pour conclure sur la qualité réelle.

## 6. Questions probables du professeur

| Question | Réponse courte |
|---|---|
| Pourquoi trois services métier ? | Les autorisations et écritures, la recherche et le classement ont des cycles de vie différents. On peut arrêter le classement et conserver la recherche hybride. Cette séparation ajoute des appels réseau et du coût mémoire. |
| Pourquoi Flask et FastAPI ? | Flask porte les contrats existants et les permissions. FastAPI valide les entrées numériques de l’inférence et fournit un contrat OpenAPI. |
| Pourquoi SQLite ? | Le projet cible un poste local avec peu d’écritures concurrentes. Chaque service possède ses données. Une montée en charge multi-instance demanderait de revoir la persistance et les verrous. |
| Quelle différence entre Watchdog et Prefect ? | Watchdog détecte les événements du disque. Prefect organise les appels de traitement, l’attente et les tentatives de reprise. |
| Pourquoi le modèle de langage ne peut-il pas supprimer directement ? | Il propose des critères. L’utilisateur sélectionne et confirme. Le service Fichiers vérifie ensuite les droits et l’identité de chaque fichier. |
| Peut-on récupérer une erreur ? | La corbeille, le déplacement et le renommage permettent une restauration si le chemin est libre et le fichier intact. Une copie crée un autre fichier. La corbeille continue à occuper du disque. |
| Comment distinguer dérive et perte de qualité ? | Une dérive signale un changement statistique. Les étiquettes humaines et la comparaison des métriques déterminent si la pertinence a baissé. |
| Pourquoi conserver une référence simple ? | Elle permet d’isoler l’apport des embeddings, puis celui du reclassement appris, sur des cas identiques. |
| Quelles limites annoncer ? | Peu d’exemples annotés, échantillonnage vidéo, PDF scannés sans OCR, prise en charge de formulations ambiguës et coût mémoire de la pile complète. |
| Que reste-t-il à prouver ? | Le gain indépendant du modèle, la surveillance prolongée sur données réelles et le déploiement Kubernetes sur le dépôt distant. |

### Vérifier le laboratoire Kubernetes

Depuis Bash, avec Docker, kind, kubectl, Terraform et OpenSSL disponibles, lancer `bash scripts/lab.sh tests/fixtures/lab_model.json` dans un environnement de laboratoire neuf. Le script crée le cluster smartfiles, importe une image locale et vérifie une prédiction suivie d’une correction. Le secret de test est généré à chaque création. La CI retire le cluster après le test. Ce parcours valide le déploiement du service avec des données de test. Les mesures de qualité du modèle se font séparément.

**Parcours de démonstration.** Montrer une ingestion et les métriques, vérifier les trois groupes de fichiers, restaurer un renommage sur une copie de travail, puis montrer la version servie et une correction tardive. Terminer par les limites du corpus et les critères de promotion.

[Guide des services](MICROSERVICES.md) · [Démarrage de la supervision](INGESTION.md) · [Classement](CLASSEMENT.md) · [Détail des données](CAHIER_DES_CHARGES.md)
