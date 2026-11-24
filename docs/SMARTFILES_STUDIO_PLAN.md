# SmartFiles Studio — plan produit et réalisation

Date : 17 novembre 2026. Statut : **proposition de périmètre**, pas fonctionnalités déjà livrées.
Auteur du projet : Omar Tarrouzi. Contrainte : une personne, 3 à 5 semaines.

## 1. Décision recommandée

Conserver SmartFiles et le spécialiser : **retrouver, comprendre et préparer ses photos et vidéos pour un projet**.

Promesse : « Décris le contenu recherché, retrouve une image ou un moment probable dans une vidéo, puis prépare une sélection avec des noms explicites. »

Première cible à valider : créateurs vidéo indépendants et petites équipes de communication qui réutilisent des médias entre plusieurs projets. Un club étudiant peut fournir un premier terrain de test, mais ne représente pas automatiquement un client payant.

L'application actuelle est un socle : scan, métadonnées, API, tests et documentation. Elle ne contient encore ni analyse visuelle, ni base de données, ni authentification, ni recherche sémantique. Elle n'est donc pas encore un produit intelligent abouti.

Un excellent projet académique est envisageable. Un impact commercial reste une hypothèse à tester avec des utilisateurs ; aucune combinaison de bibliothèques ne le garantit.

## 2. Ce que demande réellement le professeur

Source principale : `Sujets_Projets_Applications_Intelligentes.pdf`, téléchargé le 17 novembre 2026, page 4. Ce document présente des technologies au choix et neuf exigences communes. Il ne demande pas de toutes les combiner. SmartFiles Studio est proche du sujet 10 pour la recherche multimodale ; la voix du sujet 12 est une extension possible.

| Exigence du PDF | Preuve prévue dans SmartFiles Studio |
|---|---|
| Données autorisées, description, nettoyage, limites | Corpus de médias autorisés, manifeste des sources et cas exclus |
| Composant intelligent comparé à une solution simple | Recherche sur descriptions visuelles et comparaison à une recherche par noms / mots-clés |
| Backend et API documentés | Flask, `/api/v1`, validation, réponses d'erreur, OpenAPI et exemples |
| Interface compréhensible | Streamlit : bibliothèque, recherche, résultats visuels, validation |
| Base de données | Utilisateurs, médias, analyses, historique, décisions et corrections |
| Authentification et autorisation | Deux comptes de démonstration ; absence d'accès croisé, y compris aux aperçus |
| Évaluation | Qualité de recherche, noms acceptés/corrigés, latence et erreurs analysées |
| Déploiement | Environnement verrouillé, Docker réellement essayé, guide et démonstration |
| Maintenance | Tests, versions des modèles et prompts, erreurs de traitement traçables |

Le chapitre de cours `03-DÉVELOPPEMENT ET DÉPLOIEMENT D’APPLICATIONS INTELLIGENTES.pdf` ajoute un objectif pédagogique utile : distribuer le composant ML sous forme de package Python (pages 27 à 37). Prévoir un wheel utilisable sans l'interface.

L'acceptation d'un sujet personnalisé doit être présentée au professeur ; le catalogue n'est pas une validation individuelle de SmartFiles.

## 3. Réalité du marché et positionnement

Revue documentaire du 17 novembre 2026 ; capacités annoncées par les éditeurs, pas tests comparatifs réalisés.

| Outil | Capacité annoncée pertinente | Conséquence pour notre projet |
|---|---|---|
| [RenameClick](https://rename.click/) | Renommage par contenu, médias dont vidéos, IA locale et recherche | « Renommer des fichiers avec l'IA » ne suffit pas comme différenciation |
| [PhotoPrism](https://www.photoprism.app/features/) | Organisation, recherche et métadonnées photo/vidéo | Une bibliothèque multimédia seule est déjà une catégorie établie |
| [Eagle AI Search](https://en.eagle.cool/blog/post/eagle-plugin-ai-search) | Recherche visuelle et en langage naturel, fonctionnement local | Le mode local seul ne constitue pas une nouveauté |
| [TwelveLabs](https://docs.twelvelabs.io/docs/guides/search/search-with-text-and-image-queries) | Recherche de moments vidéo par description | La recherche temporelle existe ; ne pas revendiquer son invention |

Hypothèse de différenciation à vérifier : un parcours local simple pour constituer une sélection de médias, avec des indices visuels vérifiables et des noms ajustables, adapté à de petits projets francophones. Notre avantage éventuel serait la facilité d'usage pour cette cible et le gain de temps observé. L'arabe peut être évalué ensuite ; la Darija n'est pas une capacité acquise.

Le produit doit résoudre une tâche fréquente : « Je sais ce que je veux montrer, mais je ne retrouve pas le bon fichier. » Le nettoyage du disque devient secondaire.

## 4. Parcours utilisateur et périmètre ferme

1. Se connecter et sélectionner une bibliothèque autorisée par le serveur.
2. Lancer l'analyse et voir progression, erreurs et éléments déjà indexés.
3. Parcourir les aperçus ou saisir une description : « personne devant un tableau ».
4. Voir des images et des vidéos avec vignette, instant échantillonné et motif de correspondance.
5. Ajouter les résultats à une sélection de projet.
6. Examiner les noms proposés, corriger ou rejeter, puis exporter les fichiers sélectionnés sous forme de **copies renommées** et d'un manifeste.

Exemple de convention : `projet-demo_personne-tableau_003.mp4`. La date de prise de vue n'est ajoutée que si elle est disponible et fiable. Le modèle ne doit pas inventer un lieu, une identité ou une date. Les noms ont une longueur limitée, une extension conservée et des caractères compatibles Windows.

Les collections virtuelles ne déplacent pas les originaux. Pour un vidéaste, renommer une source déjà utilisée par un logiciel de montage peut casser les références du projet. L'export de copies est donc le comportement principal. Le renommage sur place reste une extension sur un dossier d'importation dédié, avec journal et annulation testés.

### Version à livrer après trois semaines

- Images JPEG et PNG ; vidéos MP4 H.264 prises en charge en priorité.
- Corpus cible de démonstration : environ 100 images et 10 à 15 vidéos courtes, au plus 5 minutes par vidéo.
- Métadonnées, aperçus et descriptions visuelles sourcées par image ou instant.
- Recherche en français, filtres simples, lecture de la vidéo autour d'un résultat.
- Suggestions de noms et export de copies après validation.
- Utilisateurs, autorisation par bibliothèque, historique et corrections persistantes.
- Package Python, API, interface Streamlit, tests, installation et évaluation.

Ces quantités bornent le prototype ; elles ne constituent pas une capacité maximale mesurée. Les documents ordinaires peuvent rester visibles dans le scan existant, sans promesse d'analyse sémantique de leur contenu.

### Semaines quatre et cinq : choisir selon les résultats

Priorité à la qualité et aux retours utilisateurs. Ajouter **une** extension principale :

- transcription de vidéos parlées et recherche dans les passages horodatés ; ou
- renommage sur place dans un dossier dédié avec annulation fiable.

Petits compléments possibles : signalement de doublons exacts par SHA-256, export CSV plus complet, amélioration des filtres. Pas de suppression définitive automatique, reconnaissance de personnes, entraînement d'un grand modèle, application mobile ou plateforme collaborative avant la soutenance.

## 5. Traitement des images et des vidéos

### Images

Pillow lit les dimensions, produit une miniature et normalise l'orientation. Le modèle de vision reçoit une copie réduite. Il propose une description courte et quelques éléments visibles. La réponse est validée selon un schéma ; les valeurs incertaines restent absentes. La miniature ayant servi à l'analyse reste consultable.

### Vidéos

1. ffprobe lit durée, dimensions, codec et pistes.
2. FFmpeg extrait des images réparties sur la durée : intervalle initial d'environ 10 secondes, maximum de 30 images pour le prototype. Conserver leurs timestamps réels.
3. Le même modèle décrit les images extraites une par une ; le traitement est borné en temps et en mémoire.
4. Chaque description est indexée avec son fichier source et son timestamp.
5. La recherche renvoie un instant représentatif ; le lecteur peut démarrer légèrement avant celui-ci.

Une vidéo contient plusieurs scènes. Un titre global doit rester assez général ; les descriptions détaillées restent attachées aux instants. Échantillonner des images peut manquer une action brève et ne démontre pas la compréhension du mouvement, des sons ou de toute la vidéo. Afficher cette limite et éviter l'expression « passage exact » sans preuve temporelle suffisante.

La transcription est une source supplémentaire distincte. Une correspondance visuelle et une correspondance dans la parole doivent être identifiées comme telles. Une image muette ne permet pas de déduire ce qui a été dit.

### Recherche

Version réalisable : vecteurs textuels des descriptions visuelles, puis similarité avec la requête. C'est une chaîne multimodale image-vers-texte-vers-recherche, pas un modèle natif de compréhension vidéo de bout en bout.

Comparer trois méthodes : recherche sur le nom d'origine ; recherche lexicale sur les descriptions ; recherche sémantique sur les mêmes descriptions. Cette dernière comparaison mesure l'intérêt des embeddings au-delà de la seule génération de légendes.

## 6. Technologies choisies et rôles

| Composant | Choix proposé | Motif |
|---|---|---|
| Backend | Flask existant | Réutiliser le travail, API de traitement et règles métier |
| Interface principale | Streamlit | Conforme au catalogue, rapide en solo, tableaux et médias |
| Persistance | SQLAlchemy + SQLite, migrations Alembic | Utilisateurs, analyses et retours durables |
| Authentification | Flask-JWT-Extended + hachage Werkzeug | API appelée par Streamlit côté serveur |
| Schémas | Pydantic | Valider les entrées et les sorties IA structurées |
| Images / vidéos | Pillow + FFmpeg / ffprobe | Métadonnées, miniatures et images horodatées |
| Vision | Ollama et un modèle compact | Inférence locale à mesurer sur le PC disponible |
| Recherche | Sentence Transformers + NumPy | Index modeste, comparaison de vecteurs sans serveur supplémentaire |
| Distribution | Package `smartfiles_ai`, wheel | Réutilisation et objectif pédagogique du cours |
| Livraison | uv, pytest, Docker Compose, GitHub Actions | Reproductibilité et vérification |

Streamlit devient l'interface de présentation du prototype ; ne pas développer simultanément une nouvelle interface React et une interface Gradio. Le dashboard HTML existant peut rester comme page de statut. Gradio aurait un rôle de laboratoire de modèles si un besoin réel apparaît, pas une obligation.

Pour le traitement long : un exécuteur borné à **un seul travail d'indexation à la fois**, dans le processus API local unique, avec état enregistré en base. Au redémarrage, les travaux interrompus sont marqués comme tels et relançables. Ne pas présenter cela comme une file distribuée persistante. Redis et RQ ne seront ajoutés que si la concurrence ou la reprise automatique l'exige ; l'infrastructure supplémentaire ne fait pas partie du MVP.

### Architecture

```mermaid
flowchart LR
  UI[Streamlit] -->|API authentifiée| API[Flask]
  API --> DB[(SQLite : comptes, analyses, historique)]
  API --> JOB[Exécuteur borné]
  JOB --> PKG[Package smartfiles_ai]
  PKG --> MEDIA[Pillow / FFmpeg]
  PKG --> VISION[Ollama vision]
  PKG --> SEARCH[Embeddings et recherche]
  MEDIA --> READ[Dossiers autorisés en lecture]
  JOB --> DB
  API -->|Plan validé| EXPORT[Copies renommées + manifeste]
```

Le backend vérifie les droits avant de remettre des chemins au package. L'IA retourne des descriptions et suggestions ; elle n'exécute pas de commandes et ne choisit pas elle-même une destination d'écriture.

## 7. Matériel, coût et déploiement

Matériel vérifié localement : Intel i7-10750H, environ 15,8 Go de RAM utilisable, NVIDIA RTX 2070 Max-Q, 8 192 Mio de mémoire vidéo selon nvidia-smi.

Premier candidat à mesurer : [qwen2.5vl:3b sur Ollama](https://ollama.com/library/qwen2.5vl%3A3b), modèle texte/image compact. Son téléchargement annoncé d'environ 3,2 Go n'est pas une mesure de sa mémoire maximale en exécution. Comparer sur 10 images et 2 vidéos avant de le figer. Résolution réduite, contexte court et une seule image par appel au départ.

Pour les descriptions et requêtes : [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small), candidat à tester via Sentence Transformers. Respecter les préfixes et paramètres de sa fiche modèle. Lancer les embeddings sur CPU au départ pour réserver la mémoire GPU à la vision. Versionner modèle, révision, prompt et prétraitement ; ne pas dépendre d'un tag `latest`.

Objectifs du test matériel initial : mesurer durée froide/chaude, mémoire et qualité ; vérifier si le corpus de démonstration s'indexe dans un budget pratique, par exemple 30 minutes maximum. Ce seuil est un critère de choix, pas une performance déjà obtenue. Si le modèle est trop lent, réduire l'échantillonnage et le corpus, puis retester avant de promettre davantage.

Colab/Kaggle : utiles pour des essais comparatifs et calculs sur des médias autorisés. Ils ne seront pas une dépendance de la soutenance ni le serveur qui gère les dossiers locaux. Les résultats précalculés sont utilisables s'ils sont explicitement annoncés ; montrer aussi une petite analyse réellement en direct.

MVP local : pas de facture d'API nécessaire, mais téléchargement, stockage, électricité et temps de calcul restent des coûts. Aucun média privé n'est envoyé à un service externe par défaut. Un éventuel fournisseur cloud exige une décision visible sur les images, trames ou transcriptions envoyées : cela dépasse la politique initiale de SmartFiles qui ne prévoyait que des métadonnées.

Déploiement cible : Streamlit + Flask en conteneurs, Ollama installé sur l'hôte Windows avec GPU ; adresse du service configurable. Volumes distincts pour les sources en lecture seule, la base et les exports. L'API ne doit pas convertir librement un chemin Windows fourni par le client en chemin de conteneur ; elle utilise des identifiants de bibliothèques configurées. Docker Desktop doit être démarré et le parcours complet testé dès la première semaine.

## 8. Données, API et règles à fixer avant de coder

### Tables minimales

- `User` : compte et mot de passe haché.
- `Library` : propriétaire, racine serveur configurée et limites.
- `Asset` : bibliothèque, chemin relatif, type, taille, modification et empreinte si calculée.
- `Observation` : média, timestamp éventuel, description, miniature, versions du modèle et prompt.
- `Job` : propriétaire, état, progression, erreurs et dates.
- `PlanItem` : source, nom proposé, correction, décision et état d'export.
- `Operation` : plan, sources/destinations, résultat et éléments nécessaires à une annulation.

### Contrat API proposé

| Route | Usage |
|---|---|
| `POST /api/v1/auth/login` | Authentifier et recevoir un jeton à durée limitée |
| `GET /api/v1/libraries` | Bibliothèques du compte |
| `POST /api/v1/libraries/{id}/jobs` | Demander une indexation ; réponse 202 et identifiant |
| `GET /api/v1/jobs/{id}` | Progression ou erreur accessible au propriétaire |
| `GET /api/v1/assets` | Inventaire paginé et filtré |
| `POST /api/v1/search` | Requête, filtres et résultats avec indices visuels |
| `POST /api/v1/plans` | Préparer les suggestions de noms |
| `PATCH /api/v1/plans/{id}` | Corriger ou rejeter les propositions |
| `POST /api/v1/plans/{id}/export` | Confirmer un plan précis et créer les copies |
| `GET /api/v1/history` | Historique personnel |

Les routes média/miniature doivent vérifier les mêmes droits que la recherche. Pas de dossier privé servi publiquement comme fichiers statiques. Les comptes de démo sont créés localement, sans inscription publique. Les secrets et jetons ne sont pas placés dans les journaux ni dans un cache Streamlit partagé.

### Opérations et cas difficiles

- Le serveur valide racines, propriétaires, noms réservés Windows, longueurs, collisions, liens et jonctions.
- Un plan stocké côté serveur contient la version des sources et les décisions. Confirmation par identifiant de plan et version, pas un simple `confirmed=true` sur des chemins arbitraires.
- Une source modifiée depuis la proposition doit être réanalysée ; avant une copie, revalider et vérifier l'intégrité des octets copiés.
- Refuser l'écrasement. Les fichiers temporaires de copie sont finalisés après succès ; les erreurs partielles sont affichées.
- Une nouvelle tentative ne crée pas plusieurs copies de la même opération.
- Une transaction SQLite ne rend pas les changements de fichiers atomiques : prévoir états `planned/running/completed/failed` et rapprochement après interruption.
- L'annulation d'un export ne retire que les copies créées par l'application et encore identiques ; sinon elle signale un conflit. Le renommage sur place exige des tests supplémentaires.
- Ne pas confondre similarité visuelle et doublon exact. Ne pas afficher une similarité comme un pourcentage de certitude.
- Traitement des vidéos corrompues : délai maximal, limite de taille/résolution, erreur isolée, pas de blocage de toute la bibliothèque.

## 9. Planning 3 + 2 semaines

Estimation de travail concentré, à ajuster au niveau et aux imprévus. Hypothèse : **20 à 25 heures par semaine** pour tenir trois semaines ; avec moins de disponibilité, étaler le même socle sur cinq semaines.

| Période | Travail et livrable | Estimation |
|---|---|---|
| S1, début | Corpus autorisé, 3 entretiens courts, essai vision/vidéo et Docker ; choix modèle | 5–7 h |
| S1, suite | ORM, migrations, deux comptes, droits par bibliothèque, API et extraction du package | 10–12 h |
| S1, fin | Interface Streamlit connectée : login, inventaire, état d'analyse | 5–6 h |
| S2, début | Images + trames vidéo, observations persistantes, erreurs et progression | 8–10 h |
| S2, suite | Recherche lexicale/sémantique, vignettes, lecture horodatée et corrections | 8–10 h |
| S2, fin | Suggestions de noms et début du plan d'export validé | 4–5 h |
| S3, début | Export sûr, historique, tests de droits/conflits et package installable | 7–9 h |
| S3, suite | Évaluation, corrections, installation sur environnement propre, Docker réel | 8–10 h |
| S3, fin | Démonstration, documentation et répétition | 4–6 h |
| S4, si disponible | Retours de 3–5 utilisateurs et amélioration de la qualité | 10–15 h |
| S5, si disponible | Une extension majeure, validation et nouvelle répétition | 12–18 h |

Ordre de grandeur du socle : 60–75 h. L'estimation détaillée peut dépasser cette enveloppe si plusieurs difficultés se cumulent : couper les extensions, pas les tests de droits, l'évaluation ou la préparation de la démo.

Points de décision :

- Fin du deuxième jour : si vision locale inutilisable, réduire le corpus et les résolutions ; ne pas investir dans l'interface avant d'avoir une preuve de faisabilité.
- Fin de S1 : démontrer connexion → API → donnée persistée → résultat visible et un traitement image/vidéo réel.
- Fin de S2 : recherche exploitable et noms proposés. Si retard, garder la recherche vidéo visuelle et reporter transcription, doublons et renommage sur place.
- Trois jours avant soutenance : gel des fonctionnalités ; uniquement corrections et répétition.

Si le temps effectif tombe sous environ 50 heures, conserver images + vidéo limitée aux métadonnées et aux vignettes. Ce repli reste présentable mais il faut annoncer explicitement que la recherche sémantique vidéo n'est pas livrée.

## 10. Évaluation qui fera la différence

Constituer un petit corpus dont les droits sont documentés. Pour chaque vidéo, annoter manuellement les moments recherchables. Inclure des cas difficiles : faible lumière, scène ambiguë, fichier corrompu, noms trompeurs et requêtes sans réponse.

Préparer environ 40 requêtes : 30 avec un résultat pertinent connu et 10 sans réponse. Réserver une partie pour le réglage et l'autre pour le bilan final ; séparer autant que possible événements/séquences afin d'éviter des images presque identiques des deux côtés. Publier les effectifs exacts et la répartition image/vidéo.

| Mesure | Méthode | Cible indicative, non résultat |
|---|---|---|
| Recherche | Hit@5 : proportion de requêtes positives ayant au moins un résultat pertinent parmi les cinq premiers | Au moins 80 % sur le test réservé |
| Gain des embeddings | Comparer noms seuls, recherche lexicale sur descriptions et recherche sémantique | Présenter les trois scores, même si le gain est faible |
| Vidéo | Vérifier si l'instant proposé correspond à la scène annotée ; rapporter les erreurs de temps | Publier médiane et cas manqués |
| Suggestions de noms | Utilisateur accepte sans retouche, corrige, ou rejette ; auditer les détails inventés | Au moins 70 % acceptés sans retouche |
| Recherche sans réponse | Faux résultats présentés comme pertinents sur les requêtes négatives | Régler le seuil sur développement, puis mesurer |
| Temps | Temps d'indexation séparé de la recherche ; mesures à froid et à chaud | Recherche chaude médiane < 2 s sur le corpus pilote |
| Sécurité / fichiers | Sources inchangées, pas d'écrasement, accès croisés refusés, reprise sans doublon | Tous les cas de test prévus passent |

Les scores portent sur un petit corpus ; ils ne démontrent pas une performance universelle. Les seuils de similarité sont empiriques et non des probabilités.

Pour mesurer la valeur pratique, faire retrouver cinq médias à trois utilisateurs avec leur méthode habituelle puis avec SmartFiles. Alterner l'ordre ou utiliser des tâches comparables pour limiter l'effet d'apprentissage. Mesurer durée, réussite et erreurs ; une cible de réduction de temps de 50 % est une hypothèse à tester.

## 11. Démonstration de cinq minutes

1. **0:00–0:40** : montrer une bibliothèque de fichiers aux noms peu utiles ; expliquer la tâche du créateur.
2. **0:40–1:40** : saisir une nouvelle requête en français, retrouver une image et un instant vidéo ; ouvrir l'indice visuel.
3. **1:40–2:30** : corriger une suggestion de nom, puis valider une sélection et exporter les copies.
4. **2:30–3:10** : montrer que les originaux sont toujours là, l'historique et un refus de collision.
5. **3:10–4:10** : analyser une petite image en direct ; distinguer clairement cette action du corpus préindexé.
6. **4:10–5:00** : présenter comparaison au baseline, limites et test d'accès refusé avec le second compte.

Prévoir une courte capture vidéo comme secours technique, clairement annoncée. Elle ne remplace pas la validation de l'application. Le professeur doit pouvoir demander une autre requête sur le même corpus.

## 12. Validation commerciale et alternative

Avant une offre commerciale, interroger cinq personnes de la même cible :

- « Montre-moi la dernière fois où tu n'as pas retrouvé un média. »
- « Combien de fois cela t'arrive sur un projet ? »
- « Quels outils utilises-tu déjà, et où perds-tu du temps ? »
- « Que se passerait-il si un outil renommait ce fichier ? »
- « Accepterais-tu de tester la prochaine version sur un vrai projet la semaine prochaine ? »

Un signal utile : trois personnes décrivent un problème récurrent, deux utilisent le prototype une seconde fois, et au moins une accepte de discuter d'un pilote payant après un gain constaté. Ce sont des seuils de décision proposés, pas une validation de marché déjà obtenue.

Ne pas annoncer de prix définitif ni de taille de marché sans données. Tester ensuite licence locale ou abonnement selon fréquence d'usage et coûts d'assistance. Première version commerciale : installation simple, fiabilité et récupération d'erreur seront aussi importantes que la qualité du modèle.

### Faut-il changer de sujet ?

| Option | Atout | Limite | Décision |
|---|---|---|---|
| SmartFiles généraliste | Réutilise le socle | Promesse trop large et concurrence visible | À spécialiser |
| **SmartFiles Studio** | Démo visuelle, médias, recherche et validation ; réutilisation du backend | Exige un test rapide de vitesse et de qualité | **Recommandé** |
| Assistant de tickets du sujet 5 | Pipeline texte plus facile à évaluer, données parfois plus légères | Il faut des tickets autorisés, une taxonomie et une documentation ; valeur commerciale non démontrée | Plan B si vidéo bloquante ou temps insuffisant |

Pas de raison étayée de repartir de zéro maintenant. Si le sujet personnalisé n'est pas accepté, présenter SmartFiles comme adaptation du sujet 10, avec extension vidéo limitée. Si le professeur exige un modèle entraîné par l'étudiant, clarifier ce point avant d'engager du temps : le PDF exige une approche justifiée et une comparaison, sans imposer ici l'entraînement d'un grand modèle.

## 13. Prochaine itération concrète

La prochaine tranche de développement doit livrer un petit parcours complet : une bibliothèque de test, quelques images et une courte vidéo, analyse structurée, stockage, API et affichage. Tester le modèle et Docker d'abord. Puis étendre progressivement les comptes, droits, recherche et export selon le planning.

Lots Git proposés pour cette nouvelle phase :

1. `docs: define scoped multimedia product and evaluation plan`
2. `feat: add persistent libraries and authenticated API`
3. `feat: package image and video analysis with versioned outputs`
4. `feat: add Streamlit media search and evidence previews`
5. `feat: add reviewed naming plans and safe copy exports`
6. `test: benchmark retrieval and validate isolated deployment`

Ce document prépare la décision. Il ne modifie pas encore les fonctionnalités, dépendances ou promesses du README actuel.

## Références techniques

- [FFprobe : métadonnées structurées](https://www.ffmpeg.org/ffprobe.html)
- [Ollama : entrée image des modèles de vision](https://github.com/ollama/ollama/blob/main/docs/capabilities/vision.mdx)
- [Modèle de vision candidat](https://ollama.com/library/qwen2.5vl%3A3b)
- [Modèle d'embeddings candidat](https://huggingface.co/intfloat/multilingual-e5-small)
- [Sentence Transformers : modèles et usages](https://www.sbert.net/docs/sentence_transformer/pretrained_models.html)
- [Flask-JWT-Extended : protéger les routes](https://flask-jwt-extended.readthedocs.io/en/stable/basic_usage.html)

Supports locaux consultés : catalogue des sujets, pages 1 à 4 ; chapitre 03 du cours, notamment pages 2, 7–8, 14 et 27–37. Les supports du professeur ne sont pas recopiés dans le dépôt public.
