# SmartFiles Studio — Avancement

## Vérification du 28 décembre 2026

La [démo Docker isolée](README.md) démarre avec 18 fichiers fictifs. Le regroupement a été testé sur une page de PDF, un vêtement et une vidéo de guitare. Les tests couvrent aussi les filtres de taille combinés aux pages, le refus des bornes inversées et le changement de demande avant confirmation.

Le [rapport de soutenance](docs/rapport/SmartFiles.pdf) et le [schéma des services](docs/rapport/Vue-ensemble.pdf) distinguent ce profil du poste complet. Les [résultats exportés de MLflow](docs/rapport/README.md) sont vérifiables sans les données privées. Le nouveau protocole de validation reste en attente de 296 annotations. La suite Windows compte 103 tests réussis et un test ignoré faute de droits sur les liens symboliques. Les sections suivantes retracent les étapes de développement.

**[Guide de soutenance · services, ports, preuves et questions du professeur](docs/SOUTENANCE.md)**

## Lot 4 · Organisation des fichiers

[Conformité au cahier des charges et démarche ML](docs/CAHIER_DES_CHARGES.md). Les actions Déplacer et Renommer proposent un aperçu avant confirmation et la restauration depuis l’historique. L’explorateur propose de comparer les fichiers de même taille pour repérer les doublons exacts.

## Lots 2 et 3 · Services, ingestion et supervision

Le [lot 2](docs/MICROSERVICES.md) sépare la passerelle, Fichiers et Catalogue. Le [lot 3](docs/INGESTION.md) ajoute un mode de surveillance optionnel. Fichiers regroupe les événements Watchdog, Prefect pilote les tâches et Catalogue reçoit les inventaires. Prometheus et Grafana suivent les trois services. Les tests sur dossier temporaire vérifient la détection d’un ajout puis d’une suppression et la mise à jour des résultats. Les métadonnées sont reparcourues, le contenu inchangé peut être réutilisé.

Le tableau des outils ci-dessous distingue les intégrations disponibles des travaux restants.

## Premier microservice · classement en observation

Le [service FastAPI de classement](docs/CLASSEMENT.md) charge la régression logistique exportée, vérifie une clé interne et enregistre les prédictions avec la version du modèle dans une base SQLite dédiée. Flask conserve le classement hybride et compare les ordres en parallèle. Le profil Docker Compose `ranking` a passé son contrôle de santé. Sur le PC, la recherche « guitare » a produit quatre candidats et un ordre alternatif. La pertinence de ce changement reste à mesurer avec des annotations humaines.

## Explorer les fichiers et retrouver un passage

Dans **Fichiers**, les vues Liste et Grille permettent de filtrer par nom, dossier et catégorie, puis de trier par nom, date ou taille. La grille affiche neuf éléments par page et génère les miniatures des photos avec Pillow.

La vue **Texte des PDF** cherche une expression dans les documents de l’inventaire actif avec pypdf. Elle indique le premier passage trouvé et sa page. Le traitement ignore la casse et les accents, parcourt jusqu’à 100 pages par document de 16 Mio au maximum et signale les lectures incomplètes. Les scans sans couche de texte nécessitent une reconnaissance optique de caractères, encore à ajouter.

## Premier modèle de classement entraîné le 14 décembre

Le [pipeline expérimental](scripts/ranking.py) entraîne une régression logistique scikit-learn sur 22 paires requête–média de Demo, dont 9 pertinentes. Pandas et Pandera structurent et contrôlent les exemples. MLflow Tracking conserve en local les paramètres, les empreintes des données et les coefficients. Le modèle combine la similarité Qwen et les correspondances avec le nom, la description et les tags.

Dans **Historique → Rapports d’analyse → Mes fichiers test → Ouvrir le rapport → Évaluer la recherche**, vérifier les fichiers correspondant à chaque requête. Le corpus local réserve 24 images pour 9 requêtes de validation et 10 vidéos pour 8 requêtes de test. Cette séparation par type limite la généralisation des résultats. Les annotations et les rapports privés restent dans `instance/ranking/`, exclu de Git.

Avec Ollama démarré, exécuter `uv run --group ml python -m scripts.ranking train` pour comparer le classement actuel au modèle sur chaque lot entièrement annoté. Le calcul porte sur la pertinence du premier résultat et la précision à cinq, avec cinq places au dénominateur même si la liste est courte. Les fichiers pertinents absents des candidats sont comptés séparément. Le modèle reste expérimental en attendant les mesures. La commande `prepare` sert uniquement à la création initiale du corpus local.

## Bilan de référence du 8 décembre 2026

SmartFiles est un assistant local qui retrouve et organise les fichiers à partir d’une demande en français. On peut lui demander « Regroupe les vidéos de chiens » ou « Retrouve les PowerPoint de plus de deux ans », examiner les résultats, puis confirmer une opération sur les fichiers choisis.

**État du projet.** Le parcours de recherche, de regroupement et de suppression réversible fonctionne sur un dossier autorisé du PC. Le prochain jalon est de mesurer la fiabilité de la recherche sur un corpus indépendant et de pouvoir reproduire les résultats pour chaque version du système.

## Ce que l’on peut montrer en soutenance

| Fonctionnalité implémentée | Démonstration | Technologies utilisées |
| --- | --- | --- |
| Bibliothèques privées et inventaire | Se connecter, sélectionner un dossier autorisé et lancer une analyse. Suivre sa progression et retrouver le rapport dans l’historique. | Streamlit, Flask, JWT, SQLite, SQLAlchemy, Alembic |
| Analyse locale des photos et vidéos | Retrouver un chien dans un clip dont le nom ne donne aucun indice. L’analyse décrit les photos et jusqu’à trois images par vidéo. Une nouvelle analyse réutilise les descriptions à jour. | Pillow, FFmpeg, ffprobe, Ollama, Qwen2.5-VL |
| Recherche guidée ou libre | Choisir une opération et un type de fichier, ou saisir une phrase. Combiner filtres de type et de date, recherche par mots et suggestions par sens. | Python, Flask, Ollama, Llama 3.2, Qwen3 Embedding |
| Consultation | Ouvrir une photo, lire un clip compatible avec le navigateur, consulter un CSV ou le texte des diapositives PowerPoint. | Streamlit, API Flask |
| Regroupement | Vérifier les clips trouvés, sélectionner ceux à conserver et confirmer leur copie dans un nouveau dossier. | Python, système de fichiers local, SQLite |
| Tri vers plusieurs dossiers | Demander « Regroupe les PDF courts (une page maximum) dans un dossier, les longs dans un autre, les photos de vêtements dans un autre ». Chaque groupe affiche sa sélection et sa destination avant confirmation. Une nouvelle analyse mesure les pages des PDF lisibles de 16 Mio ou moins. | pypdf, Python, Streamlit, recherche visuelle locale |
| Nettoyage et restauration | Identifier les doublons exacts par taille et SHA-256. Sur une bibliothèque de test, mettre deux présentations en corbeille puis les restaurer depuis l’historique. | Python, hashlib, SQLite |

**Résultats déjà mesurés.** Sur la démo illustrée, ajouter la recherche par sens fait passer de 3 à 9 correspondances attendues retrouvées sur 9, sans proposition erronée. Sur un second petit jeu de photos et de clips, le résultat passe de 5 à 7 sur 11, avec deux propositions erronées. L’utilisateur peut vérifier les suggestions avant le regroupement. La recherche par sens ne peut pas ajouter de fichiers à une suppression. [Protocole, résultats et limites](docs/SELECTION_ET_ACTIONS.md)

## Couverture du tableau du cours

Le statut « partiel » indique qu’une partie de la ligne est couverte ou que SmartFiles répond déjà au besoin avec un autre outil. Les propositions de la dernière colonne sont des travaux futurs.

| Outils demandés | État observé dans le dépôt | Où les intégrer |
| --- | --- | --- |
| Python, Pandas, scikit-learn | **En place.** Préparation des données et régression logistique. | Mesurer le gain sur un corpus indépendant. |
| Bash, venv, Poetry | **Partiel.** uv gère le projet et son environnement `.venv`. Le lancement Windows utilise PowerShell. | Ajouter un exemple Bash reproductible pour Linux. Si Poetry est exigé, documenter et tester le parcours d’installation dans une copie dédiée. |
| Git, GitHub | **En place.** Dépôt versionné et hébergé sur GitHub. | Identifier le commit présenté en soutenance avec un tag. |
| pytest, Pandera | **En place.** Tests métier et contrats HTTP, contrôle des annotations. | Étendre les tests aux pannes prolongées. |
| MLflow Tracking | **En place.** Suivi des essais du classement. | Ajouter des mesures sur un jeu indépendant. |
| MLflow Model Registry | **Intégré en local.** Chaque candidat est archivé et identifié par son empreinte. | Sélectionner une version et restaurer la précédente avec scripts/registry.py. |
| DVC et stockage local | **Intégré.** scripts/freeze.py sauvegarde le dataset et les artefacts. | Git suit le pointeur dans datasets. Le stockage local conserve les données. |
| FastAPI | **En place.** Classement en observation avec clé interne. | Valider les critères de promotion. |
| Docker et Docker Compose | **En place.** Services séparés et volumes privés. | Mesurer le coût mémoire de la pile complète. |
| GitHub Actions | [Six contrôles réussis](https://github.com/Omar-Tarrouzi/Smartfiles-manager/actions/runs/52385567562) sur Ubuntu et Windows avec Python 3.11, 3.12 et 3.14. | Ruff, calcul indépendant des mesures MLflow et tests pytest. |
| Evidently et contrôles statistiques | **Intégré.** scripts/drift.py compare des distributions de scores. | Examiner les retours tardifs et le score de Brier par version via /evaluation. |
| Prometheus et Grafana | **Lot 3.** Collecte de trois services et tableau de bord provisionné. | Ajouter le classement et les alertes. |
| Prefect | **Lot 3.** Le flux fait avancer les tâches depuis une API privée de Fichiers. | Mesurer le délai entre le dépôt et la publication. |
| Kubernetes, Terraform, kind | [Déploiement vérifié dans le laboratoire](https://github.com/Omar-Tarrouzi/Smartfiles-manager/actions/runs/52385567562/job/162037966850). | Terraform crée le déploiement et le service. Le pod vérifie la notation et l’enregistrement d’un avis avec un modèle de test. |
| Feast | **Complément proposé par le cours.** Aucun feature store métier identifié. | À envisager si un modèle de classement réutilise les mêmes caractéristiques hors ligne et en service, par exemple la durée vidéo et la disponibilité d’une description. |

## Exigences complémentaires du cours

| Exigence | Acquis | Travail restant |
| --- | --- | --- |
| SQLite pour les prédictions et la version du modèle | Le service de classement journalise les scores et la version du modèle. | Relier les corrections utilisateur aux prédictions. |
| Clé API pour les prédictions | FastAPI contrôle X-API-Key sur /rank. | Prévoir une rotation documentée. |
| Modèle de référence simple | La recherche par mots fournit déjà un point de comparaison mesuré. | Conserver cette référence à chaque évaluation et comparer toute nouvelle version sur les mêmes requêtes. |
| Séparation entraînement, validation et test | 22 paires de démo pour apprendre, 24 images pour valider et 10 vidéos pour tester. | Annoter les deux lots et préparer une séparation équilibrée par source et par type. |
| Promotion et retour arrière | Promotion manuelle et alias previous du registre. | Redémarrer le classement et vérifier son empreinte. |
| Dérive et arrivée des réponses | Simulation et fenêtres de scores, avis reliés aux prédictions. | Évaluer les scores sur suffisamment de corrections humaines. |

## Validation restante

Annoter les lots indépendants, mesurer la pertinence du classement, puis vérifier le déploiement en laboratoire sur GitHub Actions.
