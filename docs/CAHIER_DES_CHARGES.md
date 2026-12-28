# SmartFiles Studio — Bilan de conformité et démarche d’apprentissage

**[Guide de soutenance · services, ports, preuves et questions du professeur](SOUTENANCE.md)**

**Objectif du projet.** Retrouver, trier et gérer des fichiers locaux à partir de leur contenu. L’utilisateur peut formuler une demande en français ou choisir des critères. Avant toute modification, il vérifie la liste et confirme l’opération.

**Bilan.** SmartFiles démontre la gestion de fichiers, l’analyse multimédia, les microservices, l’ingestion automatique et la supervision. Un premier modèle de classement a été entraîné. Son gain sur de nouvelles données reste à mesurer. La validation du laboratoire Kubernetes et la mesure sur données annotées restent à terminer.

Ce document rapproche les quatre modules de la [spécification fonctionnelle](../SPECIFICATION.md) et le tableau d’outils fourni en cours. Les statuts décrivent les capacités vérifiables dans le dépôt et les essais locaux. Le caractère obligatoire de chaque outil dépend du barème de l’enseignant.

## 1. Ce que l’utilisateur peut faire

| Besoin | Mise en œuvre et intérêt | Limite à signaler |
|---|---|---|
| Nettoyage ciblé | Filtrer par type, date ou sujet. L’explorateur signale les fichiers de même taille, puis propose une comparaison du contenu par SHA-256. Les copies identiques sélectionnées sont placées en corbeille après confirmation. | Deux tailles identiques ne prouvent rien. Les comparaisons sont plafonnées. La corbeille conserve les octets sur disque. |
| Organisation | Regrouper copie les fichiers. Déplacer transfère les originaux dans un nouveau dossier. Un aperçu par groupe permet de contrôler les requêtes composées. | Chaque groupe se confirme séparément. Un déplacement exige un même volume prenant en charge les liens physiques. |
| Renommage | Studio propose un nom modifiable à partir de la date de modification, de mots de la description visuelle et d’un numéro. Sans description, il utilise la catégorie. Fichiers conserve l’extension et refuse les collisions. | C’est une règle appliquée aux descriptions disponibles. La date de modification peut différer de la date de prise de vue. |
| Assistant en français | Des règles traitent les formulations usuelles. Llama 3.2 via Ollama interprète les autres demandes sous forme de critères validés par Python. | Les demandes ambiguës nécessitent parfois une reformulation. Les opérations différentes se vérifient séparément. |
| Protection | JWT, droits par bibliothèque, racines autorisées, refus des liens symboliques, aperçu limité à 100 fichiers et valable 30 minutes. L’historique permet de rétablir une mise en corbeille, un déplacement ou un renommage. | Une restauration peut être bloquée par une modification ou un nom occupé. Un regroupement par copie ne bénéficie pas de cette annulation. |

**Exemple pour la soutenance.** « Regroupe les PDF de moins de deux pages dans un dossier, les images de vêtements ou de chaussures dans un autre et les vidéos avec des guitares dans un troisième. » Le nombre de pages est un filtre exact. Les sujets visuels reposent sur les descriptions et peuvent produire des erreurs. Un PDF dont la longueur est inconnue est signalé. Pour éviter un déplacement involontaire, les suggestions sémantiques demandent une sélection explicite.

### Exemple vérifié sur l’inventaire Windows

La demande « Renomme mes photos » a produit un aperçu de 24 images. Pour le déplacement de trois groupes, la règle « PDF de deux pages maximum » a retourné 20 PDF, les vêtements ou chaussures ont donné 3 images et les guitares 4 vidéos. La formulation « moins de deux pages » exclut les documents de deux pages. Ces nombres dépendent de l’inventaire et indiquent le nombre de candidats, sans garantir leur pertinence.

Les essais sur cette bibliothèque se sont arrêtés à l’aperçu. Le test [Streamlit](../tests/test_streamlit.py) valide la modification et la restauration sur un fichier temporaire. Les [tests d’organisation](../tests/test_organization.py) vérifient aussi un conflit de destination et le refus d’une opération lancée par un autre compte.

## 2. Architecture et circulation des données

```mermaid
flowchart LR
    U[Studio · Streamlit] --> G[Passerelle Flask]
    G --> F[Fichiers]
    F --> S[(SQLite · comptes, tâches, inventaires, actions)]
    F --> D[Dossiers autorisés]
    F --> C[Catalogue]
    C --> I[(SQLite · index)]
    F --> O[Ollama]
    C --> O
    C -->|4 valeurs par candidat| R[Classement FastAPI]
    R --> P[(SQLite · prédictions)]
    W[Watchdog dans Fichiers] --> F
    A[Prefect] -->|API privée| F
    M[Prometheus] --> G
    M --> F
    M --> C
    V[Grafana] --> M
```

- **Fichiers** détient l’accès aux dossiers, les droits et les comptes. Il vérifie les versions juste avant d’agir. La passerelle transmet le jeton et un identifiant de requête. La vérification JWT reste dans Fichiers.
- **Catalogue** recherche dans un instantané versionné contenant des chemins relatifs et des observations visuelles. Si l’index manque, une recherche peut le reconstruire depuis Fichiers. Les vecteurs sont mis en cache en mémoire.
- **Classement** est optionnel. Il reçoit quatre nombres par candidat. En mode observation, l’ordre affiché reste celui du moteur hybride. Si le service ne répond pas, l’utilisateur conserve les résultats.
- **Ingestion** fonctionne sur les bibliothèques explicitement activées. Watchdog regroupe les événements pendant trois secondes. Prefect pilote le traitement par API. Une vérification toutes les deux minutes rattrape les événements manqués. Les tâches soumises sont persistées dans SQLite. Les événements en attente restent en mémoire. Les métadonnées sont reparcourues, les descriptions et pages valides réutilisées.
- **Supervision** collecte les métriques de la passerelle, de Fichiers et de Catalogue. Le test Docker a confirmé l’évolution d’un inventaire de un à deux fichiers, trois cibles disponibles et un tableau Grafana de dix panneaux. Le service de classement reste à instrumenter.

Voir le [guide des microservices](MICROSERVICES.md) et le [guide d’ingestion](INGESTION.md). Docker et Windows utilisent des bases distinctes. Le montage Docker de démonstration est en lecture seule. Les essais d’écriture utilisent un dossier temporaire accessible en écriture.

## 3. Quels outils du cours sont utilisés, comment et pourquoi ?

| Exigence du cours | État | Utilisation et justification |
|---|---|---|
| Python, Pandas, scikit-learn | En place | Python relie les traitements. Pandas organise les exemples en lignes et colonnes. Une régression logistique de scikit-learn fournit un premier modèle léger et interprétable. |
| Bash, venv, Poetry | Partiel | uv crée le venv et fige les dépendances dans uv.lock. Les procédures principales utilisent PowerShell. Poetry et un parcours Bash complet restent à couvrir si exigés. |
| Git et GitHub | En place | Les commits séparent les évolutions. Les modifications locales ne sont disponibles sur GitHub qu’après publication. |
| pytest et Pandera | En place | pytest teste les droits, les actions, Studio et les communications HTTP. Pandera refuse les colonnes inattendues, les étiquettes hors de 0 ou 1 et les scores hors limites. |
| MLflow Tracking | En place | Le script enregistre les paramètres, les empreintes du corpus et des annotations, les coefficients et les métriques des lots entièrement annotés. |
| MLflow Model Registry | **Intégré en local.** Chaque candidat est archivé et identifié par son empreinte. | Sélectionner une version et restaurer la précédente avec scripts/registry.py. |
| DVC et stockage local | **Intégré.** scripts/freeze.py sauvegarde le dataset et les artefacts. | Git suit le pointeur dans datasets. Le stockage local conserve les données. |
| FastAPI et clé API | En place | Le service de classement protège POST /rank par X-API-Key. Les scores, positions, identifiants de requête, dates et versions sont journalisés dans SQLite. |
| Docker et Docker Compose | En place | Les services sont lancés séparément, avec volumes privés et contrôles de santé. La surcharge Compose du lot 3 permet de laisser la supervision désactivée sur un PC limité. |
| GitHub Actions | [Six contrôles réussis](https://github.com/Omar-Tarrouzi/Smartfiles-manager/actions/runs/52385567562) sur Ubuntu et Windows avec Python 3.11, 3.12 et 3.14. | Ruff, calcul indépendant des mesures MLflow et tests pytest. |
| Evidently et contrôles statistiques | **Intégré.** scripts/drift.py compare des distributions de scores. | Examiner les retours tardifs et le score de Brier par version via /evaluation. |
| Prometheus et Grafana | En place sur trois services | Prometheus collecte les mesures. Grafana affiche notamment les tâches, la latence, les erreurs et les descriptions réutilisées. Ces mesures indiquent si le système fonctionne, pas si une photo est pertinente. |
| Prefect | En place | Un flux appelle une route privée de Fichiers avec une clé dédiée. Les nouvelles tentatives absorbent les interruptions transitoires. Watchdog détecte les changements sur disque. |
| Kubernetes, Terraform, kind | [Déploiement vérifié dans le laboratoire](https://github.com/Omar-Tarrouzi/Smartfiles-manager/actions/runs/52385567562/job/162037966850). | Terraform crée le déploiement et le service. Le pod vérifie la notation et l’enregistrement d’un avis avec un modèle de test. |
| Feast | Complément non intégré | Les quatre caractéristiques sont calculées par la même fonction en entraînement et en prédiction. Un magasin de caractéristiques serait utile si plusieurs modèles devaient partager ces données. |

**Outils métier complémentaires.** Streamlit fournit la vue guidée, les aperçus et l’annotation. Flask, SQLAlchemy et Alembic gèrent les routes, la persistance et les migrations. Pillow prépare les images. FFmpeg et ffprobe échantillonnent les vidéos sur un hôte équipé. pypdf lit les pages et le texte des PDF accessibles. Un document scanné sans couche de texte exige encore un OCR.

## 4. Dataset réellement utilisé

L’unité d’apprentissage est **une paire requête–fichier**. Le même clip peut être pertinent pour « chien » et non pertinent pour « voilier ». Les requêtes et réponses attendues de la démo sont définies dans [evaluate_selection.py](../scripts/evaluate_selection.py). Le script [ranking.py](../scripts/ranking.py) fige les inventaires et les descriptions dans un fichier local privé.

| Lot | Origine | Médias | Requêtes | Paires | État constaté |
|---|---|---:|---:|---:|---|
| Entraînement | Bibliothèque Demo | 3 vidéos et 1 image | 7 vidéo, 1 image | 22 | 9 positives et 13 négatives |

**Calcul.** Chaque requête vidéo est croisée avec les trois clips de démo et la requête image avec la seule image. On obtient 7 × 3 + 1 × 1 = 22 exemples. Trois requêtes liées au chien ont chacune deux réponses positives, deux requêtes de voile en ont une chacune et la bicyclette en a une. « Chat sur un canapé » et « skieur sur une piste enneigée » sont deux contre-exemples sans réponse attendue.

Le corpus privé demande **296 jugements** dans Annotation Studio, soit 24 images × 9 questions et 10 vidéos × 8 questions. Au 28 décembre, aucun jugement privé n’est enregistré. Le studio accepte Oui, Non et Incertain. Une réponse manquante ou incertaine bloque l’évaluation. Les trois copies exactes doivent avoir les mêmes réponses que leur original. Après dédoublage, on obtient 269 paires sur 31 médias.

| Lot du nouveau protocole | Médias distincts | Paires | Rôle |
|---|---|---:|---|
| Entraînement | 13 images et 6 vidéos | 165 | Ajuster les modèles sur les quatre variables |
| Validation | 4 images et 2 vidéos | 52 | Comparer les modèles et les deux moteurs sur NDCG@5 |
| Test | 4 images et 2 vidéos | 52 | Évaluer une seule fois le choix figé |

Les familles de requêtes peuvent se répéter et des variantes d’un même clip peuvent avoir des empreintes distinctes. Ce protocole teste surtout la généralisation à de nouveaux fichiers. Les deux vidéos de chaque lot d’évaluation imposent de rester prudent.

Sur le PC configuré, **après annotation**, exécuter `python -m scripts.evaluate_studio` pour la validation. L’empreinte couvre réponses, lots, code, modèle d’embedding, seuil et versions des bibliothèques. Les variables d’entraînement sont enregistrées avec la décision. `python -m scripts.evaluate_studio --test` recharge ces variables et verrouille le résultat final. À égalité, la recherche hybride garde la priorité. Les essais de ce protocole sont séparés de l’ancienne comparaison sur 22 paires.



## 5. De la description au classement

1. **Décrire.** Qwen2.5-VL via Ollama décrit les photos et jusqu’à trois images extraites par vidéo. Il peut manquer une scène brève. Ces descriptions permettent de retrouver une guitare dans un clip dont le nom ne donne aucun indice.
2. **Retrouver.** Le moteur applique les filtres de type, de date et de pages. Il compare les mots aux chemins, descriptions et tags. Qwen3 Embedding 0.6B transforme les requêtes et descriptions en vecteurs normalisés de 256 dimensions. La meilleure similarité cosinus entre la demande et les scènes est retenue. Le seuil de recherche sémantique est 0,59, dans la limite de 100 médias. Ce seuil ne représente pas une probabilité.
3. **Construire les exemples.** Le script calcule les quatre variables ci-dessous et ajoute la réponse attendue, 1 si le fichier est pertinent, 0 sinon. Pour constituer les exemples, il récupère aussi les similarités sous le seuil. Le rang initial sert à l’évaluation et ne fait pas partie des quatre variables apprises.
4. **Entraîner.** Pandera valide le tableau Pandas. Scikit-learn ajuste une régression logistique avec pondération équilibrée des classes et graine 42. Seuls ses coefficients et son biais sont appris localement. Les modèles Ollama sont utilisés tels quels.
5. **Servir et comparer.** Le modèle exporté fournit un score de pertinence pour chaque candidat. FastAPI le calcule à partir du JSON exporté. Le moteur compare les ordres en parallèle. Le reclassement ne peut pas récupérer un fichier absent des candidats.

| Variable de [ranking.py](../smartfiles/ranking.py) | Signification | Coefficient local arrondi |
|---|---|---:|
| semantic | Meilleure proximité sémantique | 1,243 |
| name_overlap | Part des mots de la requête présents dans le chemin | 0,000 |
| description_overlap | Part retrouvée dans la description | 0,634 |
| tag_overlap | Part retrouvée dans les tags | 1,244 |

Le biais vaut environ −1,253. Le modèle additionne les valeurs pondérées et le biais, puis applique une sigmoïde pour obtenir un score entre 0 et 1. Le coefficient nul du chemin sur cette démo ne prouve pas que les noms sont inutiles en général. Les coefficients peuvent changer au prochain entraînement.

## 6. Quels résultats peut-on défendre ?

Les [mesures historiques de recherche](SELECTION_ET_ACTIONS.md) comparent les mots seuls et le moteur hybride.

| Jeu | Mots seuls | Hybride | Faux positifs hybrides |
|---|---:|---:|---:|
| Démo illustrée | 3 correspondances attendues sur 9 | 9 sur 9 | 0 |
| Second petit jeu de photos et clips | 5 sur 11 | 7 sur 11 | 2 |

Ces mesures concernent la recherche sémantique. **Aucun gain de la régression logistique sur un lot indépendant n’est établi.** Lors du contrôle local, aucun fichier d’annotations de validation et de test ni aucune métrique de ces lots dans MLflow n’étaient disponibles.

L’évaluation du modèle de classement doit comparer les mêmes candidats avant et après reclassement. Le script calcule la présence d’un résultat pertinent au premier rang, la précision à cinq avec un dénominateur fixe de cinq et le nombre moyen de fichiers pertinents absents par requête. Si la liste contient au plus cinq candidats, changer leur ordre ne peut pas améliorer la précision à cinq. Le premier rang est alors plus informatif. Compléter ensuite par le rappel et le rang réciproque moyen.

## 7. Rejouer et présenter le travail

Depuis la racine du projet, utiliser un environnement équipé d’Ollama et des modèles indiqués. Pour la première préparation, les deux bibliothèques du compte local de démonstration doivent avoir été analysées avec la vision.

```powershell
uv sync --frozen --group ranking --group ml
uv run --group ranking python -m pytest -q
```

**Première préparation uniquement.** La commande suivante crée l’instantané et refuse d’écraser un dataset existant. Le poste de développement possède déjà cet instantané.

```powershell
uv run --group ml python -m scripts.ranking prepare
```

Dans Studio, ouvrir **Historique → Rapports d’analyse → Mes fichiers test → Ouvrir le rapport → Évaluer la recherche**. Pour chaque requête, vérifier les fichiers pertinents et valider explicitement les requêtes sans correspondance. Conserver la séparation des lots.

```powershell
uv run --group ml python -m scripts.ranking train
```

La commande enregistre un candidat et enregistre l’essai MLflow. Elle ignore les scores d’un lot incomplet. Conserver une copie du modèle précédent avant de relancer un entraînement destiné à la démonstration. Le service de classement charge le modèle au démarrage. Le dépôt ne contient pas les données personnelles nécessaires pour reproduire les résultats à l’identique sur un autre poste.

| Élément local sous instance/ranking | Usage |
|---|---|
| dataset.json | Inventaire figé, descriptions et requêtes |
| labels.json | Corrections humaines lorsqu’elles sont enregistrées |
| runs/ | Expériences MLflow Tracking |
| reranker.json | Caractéristiques, poids, biais et référence du modèle d’embedding |
| predictions.sqlite3 | Prédictions locales et versions |

### Démonstration conseillée

1. Déposer un fichier de test, observer le flux Prefect et vérifier son apparition dans Studio. Montrer les trois cibles Prometheus et le tableau Grafana.
2. Demander les trois groupes PDF, vêtements et guitares. Montrer une règle exacte puis une suggestion visuelle et expliquer comment la vérifier.
3. Sur une copie de travail, renommer ou déplacer un fichier, relire la destination, confirmer puis restaurer depuis l’historique.
4. Montrer le [classement en observation](CLASSEMENT.md), le modèle exporté et son expérience MLflow. Expliquer à quel moment une promotion serait justifiée.

**Priorité avant la soutenance.** Terminer les annotations, figer les données avec DVC et obtenir une comparaison indépendante. Présenter le registre, les corrections et le rapport de dérive avec le guide de soutenance.

Sources techniques du dépôt · [Services](../smartfiles/services.py) · [Actions](../smartfiles/file_actions.py) · [Ingestion](../smartfiles/ingestion.py) · [Flux Prefect](../scripts/ingestion_flow.py) · [Recherche vectorielle](../smartfiles/semantic.py) · [CI](../.github/workflows/ci.yaml) · [Tests](../tests/)
