# SmartFiles · Rapport et preuves de soutenance

Le PDF se lit seul. Les liens vers `127.0.0.1` fonctionnent sur le poste où les services et les expériences sont installés. Sur un autre poste, ouvrir le dossier `preuves` de l’archive. Il ne contient ni jeton ni fichier personnel.

## Lecture rapide

1. **Besoin et démonstration** · trois groupes créés à partir d’une seule demande.
2. **Architecture** · qui lit les données, qui calcule, qui peut écrire.
3. **Parcours de la requête** · inventaire, interprétation, aperçu et exécution.
4. **Données** · modèles Ollama, quatre signaux et vérité terrain.
5. **Choix du modèle** · comparer d’abord la recherche, puis le classement.
6. **Protocole** · capture MLflow, erreurs du modèle et lots réservés.
7. **Supervision** · capture Grafana, santé et retours utilisateurs.
8. **Architecture générale** · planche 16:9 à projeter en plein écran.

La [vue d’ensemble en 16:9](Vue-ensemble.pdf) reprend les échanges entre les services et le cycle de vie du modèle. Les figures TikZ sont modifiables. Les [exports PNG](figures) sont prévus pour la projection. Les pictogrammes de marques viennent de [Simple Icons v14](https://github.com/simple-icons/simple-icons/tree/14.0.0), en monochrome. Les marques appartiennent à leurs titulaires. Les captures de Studio, MLflow et Grafana ont été prises sur les services locaux le 28 décembre 2026.

## Relecture sur un autre poste

- Pour tester la recherche et les actions sur des fichiers fictifs, suivre les [quatre commandes de démarrage Docker](../../README.md#essayer-smartfiles-en-local-avec-docker). La démo expose seulement Studio sur le port 18502. Les modèles et les historiques privés du PC ne sont pas distribués.
- Pour vérifier les mesures du rapport, ouvrir un terminal dans ce dossier et exécuter `python verifier.py` avec Python 3.11 ou supérieur. Aucune dépendance ni connexion requise. Le script relit les requêtes, plis et prédictions exportés dans [preuves](preuves), recalcule les rappels, groupes exacts, erreurs, F1 et AP, puis les compare au résumé de MLflow. Il ne réentraîne aucun modèle.
- Pour consulter les résultats sans terminal, ouvrir [modeles.csv](preuves/modeles.csv). Le séparateur est le point-virgule. La colonne `FN` compte les réponses pertinentes manquées au seuil de 0,5. La colonne `top1_hybride` porte sur les six requêtes positives déjà servies par le moteur hybride.

## Compiler## Compiler

Dans ce dossier, compiler le schéma avant le rapport avec Tectonic.

~~~sh
tectonic Vue-ensemble.tex
tectonic SmartFiles.tex
~~~

Avec XeLaTeX, lancer deux compilations de chaque document dans le même ordre. Le rendu de référence utilise Segoe UI et Consolas sous Windows. Sur les autres systèmes, prévoir TeX Gyre Heros et Latin Modern Mono. Vérifier les retours à la ligne si la police change.

## Démonstration sur le PC du projet

Démarrer Docker Desktop. Depuis la racine du projet déjà configuré, exécuter dans PowerShell

```powershell
.\scripts\soutenance.ps1
```

Ce lanceur réutilise les ports occupés et vérifie les services. Il nécessite le fichier local `.env`, l’environnement Python du projet avec le groupe ranking, les données sous `instance/ranking`, uv, Ollama et Docker Desktop. La première exécution de MLflow complet dans l’environnement isolé peut prendre plusieurs minutes. Le script ne réentraîne aucun modèle. Les sources des expériences restent sur le PC.

| Interface | Vérification pendant la présentation |
|---|---|
| [Studio](http://127.0.0.1:8502) | Cliquer sur « Trier en 3 dossiers ». Modifier un groupe puis vérifier le volume avant confirmation. |
| [MLflow · recherche](http://127.0.0.1:5050/#/experiments/518905895006574225/runs) | Comparer les deux essais. Ouvrir `resultats_demo.json` et la ligne « animal de compagnie ». |
| [MLflow · classement](http://127.0.0.1:5050/#/experiments/166014559131128103/runs) | Sélectionner les quatre essais dans Training runs et comparer F1, AP et top1_hybride. Dans l’essai 04, ouvrir `predictions.csv` et `plis.json`. |
| [MLflow · entraînement initial](http://127.0.0.1:5050/#/experiments/746972375614731368/runs) | Ouvrir `reranker.json`. Comparer ses poids avec `ajustement_complet.json` de l’essai 04. |
| [Classement · santé](http://127.0.0.1:8010/health) | Comparer l’empreinte du modèle actif à celle affichée dans Grafana. |
| [Grafana](http://127.0.0.1:3000/d/smartfiles-demo) | Compte local admin. Le secret initial est la variable SMARTFILES_GRAFANA_PASSWORD dans le fichier privé .env. Ne pas le projeter. Le volume conserve les changements de mot de passe. |
| [Prometheus](http://127.0.0.1:9090/targets) | Vérifier les cinq sondes de smartfiles-windows. Elles passent par le relais sur 8140, dont les cibles sont fixes. |

Si MLflow ouvre « Traces », passer à **Model training → Runs** ou suivre les liens ci-dessus. Si le tableau de bord affiche 5/5, les cinq sondes ont répondu lors de la dernière collecte. Cela n’atteste pas de la qualité de l’IA ni de la disponibilité d’Ollama.

Pour arrêter exclusivement les deux conteneurs de cette démonstration, exécuter `docker compose -f compose.soutenance.yaml stop`. Les données restent dans leurs volumes. Le profil d’ingestion Prefect est distinct. Ne pas lancer les deux profils de supervision simultanément sur les ports 3000 et 9090.

## Interprétation des expériences

- **Recherche**. Huit demandes sur la bibliothèque Demo, dont deux sans cible. Le rappel est le nombre de paires pertinentes retrouvées sur les neuf attendues. Le groupe exact mesure l’égalité des ensembles de fichiers retournés et attendus.
- **Comparaison**. Cinq familles sont évaluées à tour de rôle, chien, voilier, vélo, chat et skieur. Chaque modèle apprend sur les autres familles. Les médias réapparaissent entre les plis. Les prédictions hors pli permettent un diagnostic sur ces exemples, sans garantie sur des utilisateurs ou des fichiers inconnus.
- **Référence**. DummyClassifier utilise la fréquence des positifs du pli d’entraînement. Au seuil de 0,5 il ne propose aucun positif. Le rapport affiche un tiret pour la précision indéfinie. MLflow la code à zéro par convention scikit-learn.
- **Classement**. F1 et AP portent sur les 22 paires. Le premier rang porte uniquement sur les six requêtes avec au moins un résultat attendu. Les candidats viennent déjà de la recherche hybride. Un reclassement ne peut pas récupérer un candidat absent.
- **Décision**. La logistique à quatre signaux reste en observation. Aucune promotion sur la seule base de ces chiffres. Les lots préparés séparent les fichiers identiques par empreinte. Avant toute promotion, terminer les annotations et examiner aussi les variantes quasi identiques. L’empreinte du dataset est identique à celle de l’entraînement initial, les poids réajustés diffèrent légèrement. La cause n’est pas établie.
- **Supervision**. Les 23 prédictions de la capture sont des scores enregistrés pour la version active. Elles ne représentent ni 23 utilisateurs ni 23 annotations. Le score de Brier est la moyenne des écarts au carré entre probabilité et réponse binaire sur les seuls jugements reçus. En l’absence d’avis, il reste indéfini.

Pour reproduire la comparaison depuis un dépôt configuré avec le corpus local figé et le modèle Ollama installé, exécuter `.\.venv\Scripts\python.exe -m scripts.compare_ranking`. Cela ajoute six essais et réécrit le résumé local `instance/ranking/comparaison.json`. La version active, le registre et les annotations restent intacts. Les expérimentations utilisent MLflow local. Aucun service distant n’est nécessaire pour consulter les données déjà enregistrées.
