# Phase 1 — comprendre les comptes, les droits et la persistance

Version 0.2, 23 novembre 2026. Cette phase fonctionne sans IA. Elle prépare le chemin par lequel les futures analyses d'images et de vidéos seront conservées et protégées.

## 1. Le résultat que tu dois savoir expliquer

« L'utilisateur se connecte, reçoit un jeton temporaire, choisit une bibliothèque qui lui appartient, puis lance une analyse. Le serveur vérifie ses droits et enregistre un instantané du résultat. L'utilisateur peut le retrouver après un redémarrage. »

```mermaid
sequenceDiagram
    participant U as Navigateur
    participant A as API Flask
    participant D as SQLite
    participant S as Scanner
    U->>A: POST /auth/login (identifiant, mot de passe)
    A->>D: Trouver le compte
    A-->>U: Jeton signé, valable 30 minutes
    U->>A: POST /libraries/1/scans + jeton
    A->>D: Bibliothèque 1 ET propriétaire connecté
    A->>S: Lire les métadonnées du dossier autorisé
    S-->>A: Rapport
    A->>D: Enregistrer le scan
    A-->>U: 201 + rapport et identifiant du scan
```

Le chemin du dossier est une configuration du serveur. L'utilisateur ne peut pas accéder à n'importe quel dossier en changeant une valeur dans son navigateur.

## 2. Les notions, avec leur utilité

| Notion | Explication | Exemple SmartFiles |
|---|---|---|
| API | Contrat de communication par HTTP | POST login ; GET history |
| Modèle ORM | Classe Python représentant une table | `User`, `Library`, `Scan` |
| Clé primaire | Identifiant unique d'une ligne | `Library.id` |
| Clé étrangère | Lien entre deux tables | `Library.owner_id` pointe vers `User.id` |
| Migration | Version du schéma de la base | Création des quatre tables |
| Authentification | Vérifier qui demande | Mot de passe correct → jeton |
| Autorisation | Vérifier ce que la personne peut consulter | Bibliothèque appartenant au compte |
| Hachage de mot de passe | Stocker une empreinte résistante plutôt que le secret | Werkzeug génère et vérifie le hash |
| JWT | Jeton signé avec identité et expiration | En-tête `Authorization: Bearer ...` |
| Révocation | Refuser un jeton encore non expiré | Déconnexion mémorisée en base |

Un JWT est signé, pas chiffré : ne pas y mettre de mot de passe, clé API ou données privées. Un identifiant numérique n'est pas un secret ; c'est le contrôle du propriétaire qui protège la ressource.

## 3. Lire le code dans cet ordre

1. `smartfiles/models.py` : les tables et leurs liens.
2. `smartfiles/extensions.py` : objets partagés `db`, `migrate`, `jwt`.
3. `smartfiles/__init__.py` : `create_app()` relie configuration, extensions et routes.
4. `smartfiles/auth.py` : connexion, chargement de l'utilisateur et déconnexion.
5. `smartfiles/api.py` : contrôle des droits, scanner et historique.
6. `smartfiles/cli.py` : création locale des comptes et attribution des dossiers.
7. `tests/test_auth_history.py` : démonstration automatique de l'isolation et de la persistance.

La ligne essentielle de l'autorisation est la combinaison des deux conditions dans la requête :

```python
Library.id == library_id,
Library.owner_id == current_user.id
```

Si on conserve uniquement l'identifiant, un compte pourrait essayer celui d'un autre. L'API renvoie 404 pour une ressource absente **ou** appartenant à quelqu'un d'autre, afin de ne pas confirmer son existence.

## 4. Préparer ta première session

Ouvrir un terminal PowerShell dans `projet-smartfiles` et exécuter :

```powershell
uv sync --frozen
uv run python scripts/init_local.py
uv run flask --app app db upgrade
uv run flask --app app user-create --username omar
uv run flask --app app library-add --username omar --name Demo --path ./demo
uv run python app.py
```

| Commande | Pourquoi |
|---|---|
| `uv sync --frozen` | Installer les versions fixées dans le lockfile |
| `init_local.py` | Créer un secret de signature propre à cette installation dans `.env` |
| `db upgrade` | Appliquer les migrations sans recréer les tables existantes |
| `user-create` | Saisir un mot de passe masqué et stocker son hash |
| `library-add` | Attribuer explicitement un dossier autorisé au compte |
| `python app.py` | Démarrer Flask sur l'ordinateur local |

Choisir un mot de passe de 12 caractères minimum. Ne pas le placer directement dans une commande avec `--password`, même si Click accepte cette option : il apparaîtrait dans l'historique du terminal. Utiliser la saisie interactive.

La clé `.env` et la base `instance/smartfiles.sqlite3` restent hors de Git. Ce sont des données d'exécution. Les migrations, elles, doivent être versionnées : elles expliquent comment recréer le schéma.

## 5. Manipulation guidée — environ 15 minutes

1. Ouvrir http://127.0.0.1:5000 et se connecter avec ton compte.
2. Choisir Demo, lancer un scan. Le dossier fourni contient trois fichiers fictifs.
3. Observer que l'analyse apparaît dans l'historique. Ouvrir cette ligne : elle recharge un instantané, pas un nouveau scan.
4. Arrêter le serveur avec Ctrl+C, puis relancer `uv run python app.py`.
5. Recharger la page, se reconnecter, retrouver le même historique.
6. Se déconnecter : le jeton de cette session est révoqué, même si quelqu'un le rejoue avant son expiration.

Pourquoi faut-il se reconnecter après un rechargement de page ? Le jeton est volontairement conservé uniquement dans la mémoire JavaScript de cette page. Les données de l'historique, elles, sont dans SQLite.

## 6. Voir l'API sans l'interface

Serveur en cours d'exécution, ouvrir un second terminal :

```powershell
$credentials = Get-Credential -UserName omar -Message 'Compte SmartFiles local'
$loginBody = @{
  username = $credentials.UserName
  password = $credentials.GetNetworkCredential().Password
} | ConvertTo-Json
$session = Invoke-RestMethod http://127.0.0.1:5000/api/v1/auth/login -Method Post -ContentType application/json -Body $loginBody
$headers = @{Authorization = "Bearer $($session.access_token)"}
$libraries = Invoke-RestMethod http://127.0.0.1:5000/api/v1/libraries -Headers $headers
$libraries.items
$libraryId = $libraries.items[0].id
Invoke-RestMethod "http://127.0.0.1:5000/api/v1/libraries/$libraryId/scans" -Method Post -ContentType application/json -Body '{}' -Headers $headers
Invoke-RestMethod http://127.0.0.1:5000/api/v1/history -Headers $headers
Invoke-RestMethod http://127.0.0.1:5000/api/v1/auth/logout -Method Post -ContentType application/json -Body '{}' -Headers $headers
```

Ne pas afficher ou partager `$session.access_token`. Le jeton est un droit d'accès temporaire. Un appel suivant à `/history` avec le même jeton doit échouer en 401.

Codes à retenir : 200 = lecture/connexion réussie ; 201 = scan enregistré ; 400 = entrée invalide ; 401 = connexion manquante/invalide ; 403 = dossier devenu inaccessible ; 404 = ressource absente ou non autorisée.

## 7. Tests à exécuter et à comprendre

```powershell
uv run pytest tests/test_auth_history.py -q
uv run pytest -q
uv run ruff check .
uv run flask --app app db check
```

Les tests créent Alice et Bob dans des dossiers temporaires. Ils prouvent qu'Alice ne voit pas le dossier de Bob et inversement ; qu'un jeton expiré ou révoqué échoue ; qu'un redémarrage conserve l'historique ; que le navigateur ne peut pas envoyer un nouveau chemin à scanner.

Le test de liens peut être sauté sur Windows si la création de liens symboliques n'est pas autorisée. Un test sauté n'est pas une validation réussie de ce cas sur cette machine.

Exercice facultatif : créer un compte `visiteur` avec `user-create`, sans lui attribuer de bibliothèque. Après connexion, il doit voir une liste vide et aucun scan d'Omar. Ne pas lui attribuer Demo si le but est de tester deux bibliothèques distinctes.

## 8. Avant de passer à la phase suivante

Tu dois pouvoir expliquer ces quatre réponses avec tes mots :

- Pourquoi cacher un bouton ne protège pas une API ? Parce qu'une requête HTTP peut être envoyée sans l'interface.
- Pourquoi le scan reçoit-il un identifiant de bibliothèque ? Pour retrouver une autorisation déjà définie côté serveur.
- Pourquoi le mot de passe ne se trouve-t-il pas dans la table en clair ? La vérification utilise un hash.
- Pourquoi le résultat reste-t-il après redémarrage ? Le rapport est enregistré dans SQLite ; la page ne fait que l'afficher.

La phase suivante introduira le client Streamlit et le suivi des traitements. La logique des droits restera dans Flask : changer l'interface ne doit pas permettre de contourner la sécurité.

## 9. Limites connues de cette phase

Le scan est synchrone, il peut prendre du temps sur un grand dossier. Le nombre de résultats est plafonné, mais pas encore le temps total de parcours. Il n'y a pas d'analyse de contenu IA, ni de modification des fichiers source.

Les scans conservent un instantané complet de métadonnées ; une politique de rétention et la séparation des fichiers en table dédiée viendront avec les volumes plus grands. L'historique liste 20 scans par page.

Pas d'inscription publique, récupération de compte, limitation des tentatives de connexion ou chiffrement du disque. L'application reste une démonstration locale ; la gestion de comptes ne la transforme pas automatiquement en service public.

Sources officielles : [Flask-SQLAlchemy](https://flask-sqlalchemy.palletsprojects.com/en/stable/quickstart/), [Flask-Migrate](https://flask-migrate.readthedocs.io/en/latest/), [révocation JWT](https://flask-jwt-extended.readthedocs.io/en/stable/blocklist_and_token_revoking.html).
