# Validation - version 0.3, 24 novembre 2026

## Exécuté localement

- Windows, Python 3.11.9, dépendances verrouillées par uv ; Streamlit 1.67.0.
- `pytest -q` : **40 passed, 1 skipped**, dernier passage en 120,33 secondes, sans avertissement.
- Le test de création de liens symboliques est sauté faute de privilège Windows.
- `ruff check .` et contrôle de formatage : réussis.
- Tests API : comptes, expiration/révocation, isolation, historique, limites et sources inchangées.
- Tests jobs : requête 202 terminée avant le travail, compteur, refus d’une seconde tâche,
  annulation sans scan partiel, relance liée à l’ancienne tentative, erreur et délai visibles.
- Tests de redémarrage : les tâches actives deviennent interrupted sans relance automatique ;
  une deuxième instance ne peut pas voler le verrou. Une simple création d’application ne
  modifie pas les tâches, notamment pendant les commandes de migration.
- Test Streamlit AppTest contre une vraie API HTTP temporaire : connexion, analyse, graphique/tableau,
  historique, deux sessions isolées, révocation externe, déconnexion et API indisponible.
- Premier chargement pandas/Altair lent sur Windows : délai AppTest porté à 60 secondes après
  diagnostic des imports. Aucun ralentissement ni résultat simulé dans l’application.
- Parcours navigateur Edge sans fenêtre : connexion Streamlit, vrai scan de fichiers temporaires,
  résultat persistant, déconnexion, autre compte, rechargement et interface HTML compatible 202.
- Aucune erreur JavaScript dans le parcours ; captures bureau et mobile inspectées, sans
  débordement horizontal. Le serveur Streamlit a journalisé un reset de connexion Windows lors
  d’une fermeture de connexion ; le parcours utilisateur et les contrôles ont néanmoins abouti.
- Migration additive appliquée à la base locale après sauvegarde SQLite dans instance/backups/.
  Comparaison des données avant/après : comptes, bibliothèques, scans et révocations inchangés.
- Intégrité SQLite vérifiée ; `flask db check` ne détecte aucune opération manquante.
- Contrat OpenAPI : 12 chemins documentés correspondent à l’API ; références de schémas résolues.
- `docker compose config --quiet` : réussi pour les deux services API et Studio.
- `.env` et `instance/` restent exclus de Git ; `git diff --check` ne relève pas d’erreur d’espacement.
- PDF pédagogique : cinq pages, texte extrait vérifié, cinq rendus PNG inspectés.

## Limites et publication

- Docker Desktop Linux Engine est arrêté : image et conteneurs non exécutés dans cette validation.
- Python 3.12/3.14 et Linux restent prévus en CI, non exécutés localement ici.
- Comptes/dossiers du navigateur et des tests sont temporaires. Aucun compte de test partagé
  n’a été ajouté à la base utilisateur.
- Cette phase lit les métadonnées ; aucune compréhension IA du contenu ou proposition de nom.
- Exécuteur local unique, arrêt coopératif ; les limites ne coupent pas un accès disque bloqué.
