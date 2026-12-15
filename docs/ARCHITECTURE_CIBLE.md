# SmartFiles Studio · Périmètre et architecture cible

**Décision proposée au 15 décembre 2026.** Conserver un assistant local qui retrouve, explique et organise les fichiers d’un dossier autorisé. Démontrer trois microservices métier déployables séparément, une ingestion automatique et une comparaison mesurable des classements. La machine de soutenance héberge les services via Docker Compose et exécute Ollama sur l’hôte.

![Carte des composants et des dépendances](ARCHITECTURE_CIBLE.png)

Les flèches indiquent le sens des appels ou des transmissions de données. Les bandes inférieures décrivent les fonctions communes. Les blocs numérotés reprennent les neuf repères du schéma du cours. Un bloc peut être une capacité fournie par la plateforme.

## Point de départ vérifié

Le [Compose actuel](../compose.yaml) définit deux conteneurs, Studio et l’API Flask. Flask réunit les permissions, la recherche, la gestion des fichiers et le worker local. La démo Docker est montée en lecture seule. Pour montrer la copie et la restauration, prévoir un volume de test accessible en écriture au seul service Fichiers. Le projet possède déjà un [pipeline de classement hors ligne](../scripts/ranking.py), une interface d’annotation et un premier modèle entraîné sur 22 paires de démonstration. Le gain sur des données indépendantes reste à mesurer.

## Responsabilités et contrats proposés

| Composant | Données et responsabilités | Interface interne proposée |
| --- | --- | --- |
| Passerelle Flask | Préserve les routes publiques /api/v1, authentifie les utilisateurs, gère les comptes et révocations dans sa base privée, transmet une identité vérifiable et un identifiant de requête. | Vérifie auprès de Fichiers les droits sur chaque bibliothèque. Expose la progression des tâches au studio. |
| Fichiers | Seul accès direct aux dossiers du PC. Détient racines, droits, versions, plans et journal d’opérations. Vérifie le propriétaire, les chemins et la version avant lecture ou écriture. | GET /libraries/{id}/access, GET /files/{id}/content, POST /plans, POST /plans/{id}/confirm, POST /actions/{id}/restore |
| Catalogue et recherche | Possède son index, les pages PDF, descriptions, tags et vecteurs. Applique type, date et longueur avant la recherche hybride. Produit les groupes et les motifs de correspondance. | PUT /items/{id} avec version, POST /search, GET /jobs/{id}. Les réponses contiennent les identifiants et versions des candidats. |
| Classement | Possède les prédictions, leurs versions de modèle et les retours. Reçoit des caractéristiques numériques et des identifiants opaques. | POST /rank avec clé de service, POST /feedback avec identifiant de prédiction, GET /health. Le catalogue valide que le classement restitue exactement les candidats reçus. |

Chaque service a son processus, son contrat, ses migrations et son volume SQLite. Aucun service ne lit la base d’un voisin. Une instance d’écriture par base en local. L’application Streamlit passe par la passerelle, y compris pour les annotations qui utilisent aujourd’hui un fichier local. Les services internes vérifient l’identité transmise et limitent l’accès à leur réseau privé.

## Trois parcours à démontrer

1. **Ingestion.** Watchdog surveille les dossiers autorisés depuis Fichiers. Les événements rapprochés sont regroupés après stabilisation du fichier. Fichiers enregistre une tâche durable avec identifiant, version et nature du changement. Un worker Prefect réclame la tâche par API, lit le contenu autorisé puis appelle Pillow, FFmpeg, pypdf ou Ollama selon le type. Catalogue ignore les versions obsolètes et garantit une seule entrée par fichier. Après succès le worker acquitte la tâche. Les suppressions invalident l’index. Une réconciliation périodique rattrape les événements manqués, notamment sur les volumes Windows. Exclure la corbeille et les répertoires techniques.
2. **Recherche et action.** L’utilisateur demande les PDF d’une page, les vidéos de guitare et les photos de vêtements. Catalogue produit trois groupes. Les filtres exacts restent prioritaires. Le service de classement peut réordonner les médias lorsqu’un modèle est approuvé. Si ce service est indisponible, renvoyer le classement hybride existant avec son statut. Les suggestions restent à vérifier. Fichiers prépare un plan par destination, exige une confirmation, puis revérifie les versions. Un identifiant d’opération empêche une double copie en cas de nouvelle tentative.
3. **Apprentissage.** L’utilisateur corrige une proposition et peut ajouter les fichiers oubliés. DVC fige le corpus annoté en stockage local. Pandas et Pandera contrôlent les données. Scikit-learn entraîne le modèle. MLflow Tracking compare les essais. MLflow Registry conserve les versions approuvées. La promotion est manuelle et réversible. Evidently compare les distributions de référence et récentes. Les étiquettes arrivées plus tard servent à mesurer la qualité réelle.

## Correspondance avec les neuf composants du cours

| Repère | Choix pour la soutenance | Preuve attendue |
| --- | --- | --- |
| 01 · API Gateway | Flask conserve les routes existantes. | Une requête tracée de Studio au service métier. |
| 02 · Service Registry | DNS Compose, puis objets Service et DNS Kubernetes en laboratoire. | Recréer un conteneur et le joindre par son nom. Le registre MLflow gère les versions de modèles. |
| 03 · Services | Fichiers, Catalogue et Classement. | Redémarrer Classement pendant une recherche et montrer le mode de secours. |
| 04 · Autorisation | JWT utilisateur, contrôle par bibliothèque, clé API de prédiction. | Accès croisé refusé et prédiction sans clé rejetée. |
| 05 · Données | SQLite privé par service, migrations et restauration de sauvegarde. | Restaurer l’index sur une copie. Réplication hors périmètre local. |
| 06 · Cache | Réutilisation des descriptions et vecteurs par bibliothèque, fichier, version et modèle. | Modifier un seul média et mesurer les recalculs. Redis devient pertinent avec plusieurs instances. |
| 07 · Messagerie | File persistante exposée par Fichiers, tâches Prefect avec reprise et déduplication. | Interrompre puis reprendre une ingestion. Si un courtier distribué est imposé, utiliser RabbitMQ avec acquittement et publication durable. |
| 08 · Mesures | Prometheus collecte les métriques par service, Grafana les affiche. | Montrer durée de recherche, travaux en attente, erreurs, taux de réutilisation et recours au classement de secours. |
| 09 · Journaux | Logs JSON corrélés par identifiant, sans contenu de fichier, chemin ou jeton. | Suivre la même demande dans plusieurs services. Centralisation Loki et Grafana en extension. |

**Répartition de charge.** En laboratoire, un Service Kubernetes peut répartir les appels entre deux instances d’une passerelle rendue sans état en externalisant les sessions. Éviter de multiplier les processus qui écrivent dans une même base SQLite. Une démonstration de haute disponibilité complète demanderait un périmètre supplémentaire.

## Ordre de réalisation et critères de réussite

| Lot | Livraison vérifiable |
| --- | --- |
| 1 · Première extraction | FastAPI Classement dans Compose, clé interne, prédictions versionnées, test de panne et retour automatique à la recherche hybride. Commencer en mode observation, sans modifier les résultats affichés. |
| 2 · Séparation des données | Extraire Catalogue puis isoler Fichiers derrière la passerelle. Reconstituer l’index depuis un inventaire de test. Vérifier la parité des recherches, les permissions, la copie et la restauration. |
| 3 · Ingestion et supervision | Déposer un média, observer le traitement Prefect et les métriques Grafana, retrouver le média après indexation. Tester un événement dupliqué et la reprise après redémarrage. |
| 4 · Validation ML | Annoter les requêtes, figer les données avec DVC, comparer les deux classements et démontrer promotion, dérive et retour arrière. |
| 5 · Livraison | Étendre GitHub Actions avec contrôles des contrats, build Docker et déploiement de test. Rejouer un sous-ensemble sur kind avec Terraform. |

**Évaluation.** Comparer sur les mêmes candidats la pertinence du premier résultat et la précision à cinq. Mesurer aussi le rappel des candidats et le pourcentage de demandes où tous les groupes attendus sont corrects. Un réordonnancement de cinq candidats ou moins ne change pas la précision à cinq. Suivre également le rang du premier résultat pertinent. Le découpage actuel images en validation et vidéos en test évalue un transfert entre types. Avant une conclusion générale, prévoir des exemples des deux types dans chaque lot et séparer les sources apparentées. Fixer les critères de promotion avant d’ouvrir le test.

**Choix de périmètre.** Les lots 1 à 3 forment la démonstration microservices. Les lots 4 et 5 couvrent le cycle ML et le laboratoire de déploiement. Réserver Feast au parcours complémentaire du cours. Conserver uv et venv pour l’environnement courant, ajouter un lancement Bash reproductible. Confirmer avec l’enseignant les outils exigés nominativement, notamment Poetry, le courtier de messages, le cache distribué et la centralisation des logs. Reporter le renommage intelligent, la transcription et la recherche par image après cette démonstration.
