# Rechercher et agir sur ses fichiers

## Démonstration sur une copie de travail

1. Dans **Analyser**, activez les descriptions visuelles, puis analysez Demo.
   Dans **Rechercher → Demande libre**, écrivez « Regroupe mes vidéos de chiens ».
   Ouvrez les clips et comparez leurs horodatages avec les résultats.
2. Dans **Regrouper les fichiers**, choisissez les deux clips et un nom de dossier
   encore disponible. **Vérifier l’opération** crée le plan. Confirmez la copie.
   Actualisez l’inventaire pour voir le dossier créé dans **Fichiers**.
3. Pour tester la corbeille, utilisez une copie du dossier Demo. Cherchez les
   PowerPoint de plus de deux ans, vérifiez la date et sélectionnez les fichiers.
   Après confirmation, ouvrez **Historique → Opérations et corbeille** et restaurez-les.
4. Dans **Guidé → Nettoyer → Doublons exacts**, consultez les fichiers identiques
   et la copie conservée avant de choisir les fichiers à mettre en corbeille.
5. Saisissez « Renomme mes photos ». Sélectionnez une photo, ajustez le nom sans extension,
   puis vérifiez le chemin proposé. Confirmez et restaurez depuis **Historique → Opérations et corbeille**.
6. Saisissez « Déplace les PDF de deux pages maximum dans un dossier ». Choisissez les fichiers et
   le nom du nouveau dossier. Après restauration, le dossier créé reste disponible, même vide.

Les déplacements et les renommages nécessitent des liens physiques sur le même volume.
Le montage Docker de démonstration est en lecture seule. Utilisez une bibliothèque temporaire accessible en écriture.

## Comportement et limites

- Une opération attend deux demandes distinctes. La préparation enregistre les
  fichiers revus et leur empreinte de métadonnées. La confirmation revérifie
  l’ensemble avant de commencer. Une erreur en cours est consignée par fichier.
- Regrouper copie jusqu’à 100 fichiers et 1 Gio dans un nouveau dossier enfant.
  Les conflits de nom sont refusés. Le bouton de restauration concerne la corbeille.
- La corbeille est propre à SmartFiles et se trouve dans le dossier autorisé.
  Le déplacement réversible exige un système de fichiers prenant en charge les
  liens physiques, comme NTFS. Les chemins déjà occupés restent intacts et les
  fichiers non restaurés restent dans la corbeille. Aucun vidage automatique.
- Pour les doublons, une égalité de taille déclenche la comparaison SHA-256.
  La comparaison est plafonnée à 500 candidats et 512 Mio lus par demande.
- Ollama décrit jusqu’à trois images par vidéo. Quand la durée de tâche est
  presque atteinte, le rapport indique les médias en attente. Une nouvelle
  tâche réutilise les descriptions des fichiers inchangés avec le même modèle.
- La recherche par sens compare jusqu’à 100 médias décrits côté Ollama
  (`qwen3-embedding:0.6b`). Les filtres de date et de type sont exacts.
  Les suggestions sont identifiées dans le tableau, et n’étendent pas la corbeille.
- Utilisez le lancement local avec un dossier monté en écriture pour exécuter
  des opérations. Le montage Demo de Docker est en lecture seule.

Pour mesurer les progrès, essayez les mêmes demandes avec et sans **Inclure les
résultats proches par le sens**. Comparez le nombre de réponses correctes, les
fichiers proposés à tort et le délai du premier résultat. L’évaluation de démo
ne remplace pas un essai sur des dossiers plus variés.

## Mesures locales du 7 décembre 2026

Les deux modes ont été comparés sur les mêmes descriptions produites par Ollama.
La précision indique la part des fichiers proposés qui correspondaient à la requête.
Le rappel indique la part des fichiers attendus que la recherche a retrouvés.

| Jeu et mode | Fichiers attendus retrouvés | Fichiers proposés à tort | Listes exactes |
| --- | ---: | ---: | ---: |
| Demo illustrée, mots seuls | 3 sur 9 | 0 | 4 sur 8 |
| Demo illustrée, hybride | 9 sur 9 | 0 | 8 sur 8 |
| Photographies et clips, mots seuls | 5 sur 11 | 0 | 5 sur 9 |
| Photographies et clips, hybride | 7 sur 11 | 2 | 5 sur 9 |

Sur le second jeu, les six médias ont été décrits en 71,16 s. Un deuxième passage
a réutilisé les six descriptions en 0,34 s. Le temps varie selon le modèle déjà chargé
et la taille des médias. La recherche hybride a trouvé plus de fichiers attendus,
mais a aussi proposé un chat seul pour « chien » et un voilier pour une demande
de skieur. Les suggestions par le sens ne sont pas présélectionnées lors du regroupement.

Pour reproduire la comparaison Demo, exécutez
`uv run python -m scripts.evaluate_selection rapport-demo.json` avec le JSON du rapport
visuel Demo. Le second jeu utilisait quatre photographies et deux clips de trois secondes
produits à partir de deux de ces mêmes photos. Les fichiers externes restent hors du dépôt.
Sources des photos : [Kingofthewetcats, chat et chien](https://commons.wikimedia.org/wiki/File:Cat_and_Dog.png),
[Fir0002/Flagstaffotos, chat](https://commons.wikimedia.org/wiki/File:Cat03.jpg),
[Altitonantis, voilier](https://commons.wikimedia.org/wiki/File:A_sailboat_on_Adriatic_sea.jpg),
[Elf, version retouchée par Djmirko et FT2, labrador](https://commons.wikimedia.org/wiki/File:YellowLabradorLooking_new.jpg).

Sur une copie de Demo, le parcours Streamlit automatisé a copié les deux clips en
7,33 s depuis la demande et a mis en corbeille puis restauré deux présentations en
4,18 s. Ces chiffres mesurent les clics automatisés et des petits fichiers. Ils ne
mesurent pas le gain de temps d’une personne face à une recherche manuelle.
