# SmartFiles · Du besoin au rangement vérifiable

**Démonstration en trois minutes.** Préparer une bibliothèque de copies de test avec deux PDF de longueurs différentes, des chaussures, une guitare et des fichiers hors sujet. Dans **Analyser**, lancer l’inventaire en cochant la description visuelle pour les images et les vidéos. Vérifier le nombre de médias décrits sur l’accueil.

## Scénario à présenter

1. Choisir **Rechercher → Trier en 3 dossiers** et valider cette demande.

   > Mets les PDF de moins de deux pages dans « Courts », les images de vêtements ou chaussures dans « Mode » et les vidéos avec une guitare dans « Musique ».

2. Montrer les critères obtenus. Un PDF de deux pages est exclu. Un PDF illisible reste hors du groupe. Les catégories visuelles dépendent des noms et des descriptions disponibles. Une correspondance par le sens demande une sélection explicite.
3. Cliquer sur **Modifier les critères** pour remplacer le maximum par deux pages ou changer le sujet d’un groupe. Le mode **Par dossiers** fonctionne avec des règles explicites. Les contrôles de taille de ce mode sont en octets, ceux de **Guidé** en Mio.
4. Comparer le coût en octets, décocher une erreur puis choisir **Collection virtuelle**. Vérifier et confirmer. Dans **Fichiers → Emplacement**, ouvrir la collection. Dans **Historique → Opérations et corbeille**, retirer les collections du lot.
5. Sur des copies de test, rejouer avec **Déplacer**, cocher les fichiers, confirmer puis restaurer. Pour un autre exemple, essayer « Trie mes fichiers par type ».

## Critique et arbitrages

| Faiblesse de départ | Décision et preuve à montrer |
|---|---|
| Une phrase obligatoire pouvait figer tout le tri | Saisie libre, filtres guidés ou groupes explicites. Le plan interprété reste corrigeable. |
| Une catégorie vide semblait prouver une absence | L’accueil indique la couverture visuelle. Le plan indique les filtres et l’origine des résultats. Un inventaire incomplet limite le rappel. |
| Un même fichier classé deux fois consommait deux copies supplémentaires | Les collections stockent des références dans le journal SQLite. Elles ne déplacent aucun fichier. Le chemin, la taille et la date sont comparés au dernier inventaire. Une modification ou un déplacement peut rendre un lien indisponible. |
| Les résultats pouvaient devenir périmés après une action | Studio demande un nouvel inventaire après une opération physique. En cas d’échec, relancer **Analyser**. Les fichiers sont contrôlés à nouveau avant l’exécution. |
| L’historique répétait des métadonnées volumineuses | Catalog compresse son instantané avec zlib. À partir de 25 entrées, les nouveaux rapports SQLite sont compressés si le gain calculé dépasse 15 %. Les anciens rapports restent lisibles. L’historique continue à croître. |
| Comparer des technologies ne prouvait pas la qualité | Comme dans StudyFocus, rendre les raisons visibles. Comme dans EcoSpecies, distinguer le fonctionnement logiciel et la qualité mesurée sur des données annotées. |

## Ce qui se passe entre les services

```mermaid
flowchart LR
    U[Studio Streamlit] --> G[Passerelle]
    G --> F[Files · droits et inventaire]
    F --> C[Catalog · filtres et correspondances]
    C --> O[Ollama · sens et interprétation]
    C --> R[FastAPI · classement expérimental]
    C --> P[Aperçu]
    P --> U
    U -->|Confirmation du plan| F
    F --> J[(SQLite · journal)]
    F --> D[Dossier autorisé]
```

En mode intégré, plusieurs blocs partagent le même processus. En mode services, Catalog reçoit les données de recherche et Files conserve l’accès au disque. **L’IA propose et Files applique la sélection confirmée**. Le modèle de classement fonctionne en parallèle. Les pages, tailles, dates et droits restent des contraintes vérifiables.

- `GET /api/v1/libraries/{id}/overview` fournit le résumé, les collections et les sous-dossiers de premier niveau représentés dans l’inventaire.
- `POST /api/v1/libraries/{id}/selection` accepte une demande ou des règles. Le calcul ne modifie aucun fichier.
- `POST /api/v1/scans/{id}/actions` prépare et contrôle le lot. `POST /api/v1/actions/{id}/execute` nécessite une confirmation. La restauration utilise `/restore`.

## Questions probables

**Peut-on promettre un tri parfait ?** Non. Un objet absent des images échantillonnées dans une vidéo peut être manqué. Pour évaluer la recherche, annoter des requêtes sur des fichiers distincts, puis comparer mots seuls, recherche hybride et classement appris sur un jeu de test séparé. Rapporter précision et rappel par groupe. Les tests fonctionnels ne mesurent pas cette précision.

**Pourquoi trois modes de rangement ?** Une collection convient aux usages multiples dans SmartFiles. Une copie exporte un dossier indépendant. Un déplacement réorganise les originaux. La copie ne dispose pas d’annulation automatique. Une restauration peut échouer si un autre fichier a pris le même nom.

**Que garantit la confirmation ?** Au plus 12 groupes et 100 sélections par lot, 1 Gio de copies, contrôle de l’espace libre et refus des collisions. Un fichier ne peut avoir deux destinations de déplacement. Une panne après les vérifications peut produire un résultat partiel. Consulter le journal fichier par fichier.

**Où intervient le cahier des charges ?** Le [guide de soutenance](SOUTENANCE.md) détaille les ports, les outils du cours, les limites des données et le suivi ML. Les tests de [rangement](../tests/test_organize.py) couvrent notamment les bornes, les conflits, la confidentialité, la restauration et la compatibilité des rapports.
