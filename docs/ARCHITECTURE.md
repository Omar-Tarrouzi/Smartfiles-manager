# Architecture - version 0.4

```mermaid
flowchart LR
  Browser[Navigateur] --> ST[Serveur Streamlit :8501]
  ST -->|HTTP + jeton JWT| API[API Flask :5000]
  HTML[Ancien client HTML] --> API
  API --> Rights[Identité + propriétaire + racine]
  Rights --> Jobs[JobRunner : une tâche active]
  Jobs --> Scanner[Scanner de métadonnées]
  Scanner -->|lecture seule| Disk[Dossier source]
  API --> DB[(SQLite)]
  Jobs --> DB
  ST -->|GET jobs/id toutes les 2 s| API
```

Le serveur Streamlit appelle Flask via `frontend/client.py`. Il ne lit ni SQLite, ni les fichiers
source, ni le secret JWT. Le jeton vit dans `st.session_state`, propre à une session, jamais dans
un cache partagé. Rechargement : nouvelle connexion ; déconnexion : révocation et effacement
du rapport local. Une erreur 401 ferme la session. Les appels HTTP ont des délais et ne suivent
pas les redirections. L’URL API provient de la configuration serveur.

`create_app()` configure les extensions sans créer de tables ni démarrer l’exécuteur.
Alembic applique des migrations additives. Les commandes de migration ne marquent donc pas
les travaux d’un serveur actif comme interrompus.

Modèles : `User` possède des `Library` ; chaque bibliothèque a des `Job` et des `Scan`.
Un job réussi référence un scan. `retry_of` relie une relance à son ancienne tentative.
`RevokedToken` conserve la révocation jusqu’à expiration. Les anciens scans restent consultables.

## Cycle d’une tâche

```mermaid
stateDiagram-v2
  [*] --> queued: POST accepté (202)
  queued --> running: exécuteur disponible
  running --> completed: scan + statut validés ensemble
  running --> failed: erreur ou délai
  running --> cancelled: demande utilisateur
  queued --> interrupted: arrêt serveur détecté
  running --> interrupted: arrêt serveur détecté
  failed --> queued: nouvelle tentative explicite
  cancelled --> queued: nouvelle tentative explicite
  interrupted --> queued: nouvelle tentative explicite
```

Les flèches de relance créent un **nouvel identifiant**, sans réécrire l’ancienne tentative.
Pas de file illimitée : un mutex protège l’admission et `ThreadPoolExecutor(max_workers=1)` exécute
le travail. Une seconde demande reçoit 409, sans détails sur le propriétaire du travail actif.
Un verrou de fichier par base empêche un second processus d’exécuter des tâches sur la même base.

Au premier accès aux jobs après démarrage, l’exécuteur acquiert ce verrou et marque les anciennes
tâches queued/running `interrupted`. Aucune relance automatique. Un second serveur reçoit 503.
Le contexte Flask et la session SQLAlchemy sont propres au thread de travail. Les transactions
de progression sont courtes (au plus une toutes les 150 ms). Le total étant inconnu pendant
le parcours, l’interface montre un compteur, pas un pourcentage inventé.

La demande d’annulation est persistée. Le worker la vérifie aux points de contrôle et avant
la transaction finale. La création du scan et le statut completed sont atomiques ; une tâche
annulée n’enregistre pas de résultat partiel. La limite de fichiers/entrées produit au contraire
un inventaire partiel explicitement signalé. La limite de durée produit un échec sans scan.

## Frontières et limites

Les racines `.env` limitent l’installation ; les bibliothèques limitent chaque compte. Les deux
contrôles se cumulent, y compris au démarrage du travail. Liens/jonctions et dossiers techniques
sont exclus. Le parcours reste exposé au remplacement hostile de chemins par un processus local
pendant la lecture (TOCTOU). Les limites de temps et l’annulation n’interrompent pas un appel disque
bloqué. L’exécuteur ne constitue pas un ordonnanceur distribué ; SQLite et un seul processus API
conviennent au périmètre local de cette phase.

Les rapports sont des instantanés JSON, non chiffrés au repos. `.env` et `instance/` sont exclus de Git.
Les mots de passe sont hachés ; le JWT expire après 30 minutes. La limitation des tentatives de
connexion, les quotas, HTTPS et la rétention restent nécessaires avant un hébergement public.
Le mode visuel est explicite. Le même exécuteur inventorie d’abord le dossier, puis
revalide le chemin de chaque média sélectionné. Le package autonome smartfiles_ai prépare
les images avec Pillow ou prélève des images vidéo avec FFmpeg. Il envoie les pixels
au serveur Ollama sur 127.0.0.1 et valide les réponses. Le rapport JSON du scan conserve
ces observations avec les horodatages, le modèle et sa version. Voir [le TP vision](PHASE_03_VISION.md).
