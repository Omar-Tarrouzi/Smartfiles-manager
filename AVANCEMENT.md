# SmartFiles Studio — Avancement au 15 décembre 2026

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
| Python, Pandas, scikit-learn | **Partiel.** Python porte l’application. Pandas intervient indirectement via Streamlit et figure dans le mémo du cours. Le benchmark actuel ne dépend pas de scikit-learn. | Charger les annotations avec Pandas. Dans le script d’évaluation, comparer la recherche actuelle à une référence TF-IDF et calculer précision et rappel avec scikit-learn. |
| Bash, venv, Poetry | **Partiel.** uv gère le projet et son environnement `.venv`. Le lancement Windows utilise PowerShell. | Ajouter un exemple Bash reproductible pour Linux. Si Poetry est exigé, documenter et tester le parcours d’installation dans une copie dédiée. |
| Git, GitHub | **En place.** Dépôt versionné et hébergé sur GitHub. | Identifier le commit présenté en soutenance avec un tag. |
| pytest, Pandera | **Partiel.** pytest couvre entre autres l’authentification, les tâches, la vision, la sélection et les opérations. | Valider avec Pandera le jeu annoté avant calcul des scores, notamment les identifiants de requête et de média, les étiquettes et les doublons. |
| MLflow Tracking | **À intégrer.** Un script et un compte rendu conservent déjà les comparaisons. | Enregistrer pour chaque essai le corpus, le seuil, les versions des modèles, la précision, le rappel et la latence. |
| MLflow Model Registry | **À intégrer.** Les modèles sont servis localement par Ollama. | Enregistrer le composant de recherche évalué avec sa configuration, ses références Ollama et son seuil. Associer une version validée à l’application. |
| DVC avec stockage local | **À intégrer.** Le dépôt contient déjà des médias de démonstration. | Versionner un corpus d’évaluation plus large, ses annotations et ses dérivés avec un dépôt DVC local. Les bibliothèques personnelles restent hors corpus. |
| FastAPI | **Besoin couvert par Flask.** L’API actuelle dessert déjà le studio. | Si FastAPI est imposé, isoler la prédiction de pertinence dans un petit service appelé par Flask. Conserver les permissions et les opérations sur fichiers dans Flask. |
| Docker, Docker Compose | **Configuration présente.** Compose définit l’API et le studio. Le dossier de démo est monté en lecture seule. | Tester les opérations d’écriture sur un volume dédié contenant une copie de la démo. |
| GitHub Actions | **CI configurée.** Le workflow lance Ruff et pytest sous Windows et Ubuntu. Le déploiement automatique reste à réaliser. | Ajouter la validation du corpus et un contrôle du score minimal avant publication d’une version. |
| Evidently, contrôles statistiques | **Partiel.** L’évaluation compare déjà les résultats attendus et obtenus. Le suivi de dérive reste à réaliser. | Comparer un lot de référence et un lot récent par type de média, taux de descriptions vides et distribution des scores. |
| Prometheus, Grafana | **À intégrer.** L’API fournit déjà un contrôle de santé. | Mesurer la durée des analyses, les erreurs Ollama et les médias en attente. Afficher ces indicateurs sans chemins ni noms de fichiers. |
| Prefect | **Besoin partiellement couvert.** Un worker local gère les analyses en arrière-plan. | Orchestrer le benchmark hors ligne en trois étapes distinctes : validation des annotations, évaluation, publication des résultats. |
| Kubernetes, Terraform, kind | **À intégrer pour le laboratoire.** Le déploiement décrit dans le dépôt utilise Compose. | Déployer l’API et le studio sur un cluster kind avec un volume de médias de démo. Reproduire les ressources du laboratoire avec Terraform. |
| Feast | **Complément proposé par le cours.** Aucun feature store métier identifié. | À envisager si un modèle de classement réutilise les mêmes caractéristiques hors ligne et en service, par exemple la durée vidéo et la disponibilité d’une description. |

## Exigences complémentaires du cours

| Exigence | Acquis | Travail restant |
| --- | --- | --- |
| SQLite pour les prédictions et la version du modèle | Les rapports et observations visuelles sont persistés. La réutilisation des descriptions tient compte de la version du modèle de vision. | Pour la recherche, tracer ensemble la version du classement, le score, le seuil et l’identifiant de prédiction. |
| Clé API pour les prédictions | Les comptes du studio accèdent à Flask avec un jeton JWT. | Ajouter une clé de service révocable pour les appels automatisés de prédiction, limitée à cet usage. |
| Modèle de référence simple | La recherche par mots fournit déjà un point de comparaison mesuré. | Conserver cette référence à chaque évaluation et comparer toute nouvelle version sur les mêmes requêtes. |
| Séparation entraînement, validation et test | Deux petits jeux ont servi aux mesures. Aucune séparation formelle en trois ensembles n’est établie. | Grouper les dérivés d’une même source avant la séparation. Pour un classement appris, entraîner sur le premier lot, régler le seuil sur la validation et réserver le test à la mesure finale. |
| Promotion et retour arrière | Les modèles locaux sont identifiés. La promotion explicite reste à mettre en place. | Promouvoir une version après validation des scores, puis démontrer le retour à la version précédente sur les mêmes requêtes. |
| Dérive et arrivée des vraies réponses | Le benchmark dispose de réponses attendues pour la démo. | Simuler un lot plus difficile, enregistrer les prédictions, puis joindre les corrections humaines par identifiant et recalculer les scores. |

## Prochain jalon proposé

1. **Construire le jeu d’évaluation.** Annoter des paires requête–fichier, inclure des contre-exemples comme un chat seul pour « chien », séparer les sources, valider les colonnes avec Pandera et figer le corpus avec DVC.
2. **Rendre le choix du modèle démontrable.** Étendre le [script d’évaluation](scripts/evaluate_selection.py), comparer mots seuls et recherche hybride, puis journaliser les essais avec MLflow. Le livrable est un tableau reproductible montrant les fichiers retrouvés, les erreurs et la latence sur le lot réservé.
3. **Montrer le cycle de vie complet.** Promouvoir la meilleure version selon des critères fixés à l’avance, simuler une dérive, intégrer les corrections et démontrer un retour arrière. FastAPI et la supervision peuvent ensuite servir à exposer et observer cette version.

**Repères dans le dépôt.** [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Tests](tests/) · [Intégration continue](.github/workflows/ci.yaml) · [Services Docker](compose.yaml)
