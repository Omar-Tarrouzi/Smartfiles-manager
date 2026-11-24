# Phase 2 - une interface connectée et des traitements suivis

Objectif : comprendre comment un clic déclenche un vrai travail sans bloquer la page,
et retrouver le résultat après avoir fermé le navigateur. Cette phase inventorie les
métadonnées réelles ; elle n’analyse pas encore le contenu visuel.

## 1. Démarrer sans perdre la phase 1

Depuis la racine du projet, arrêter puis relancer l’ancien serveur après la mise à jour :

```powershell
uv sync --frozen
uv run flask --app app db upgrade
uv run python app.py
```

Deuxième terminal, même dossier :

```powershell
uv run streamlit run streamlit_app.py
```

Ouvrir http://127.0.0.1:8501. Le compte et le mot de passe de la phase 1 restent valables.
`db upgrade` ajoute la table jobs : il ne recrée pas la base. Ne pas supprimer `instance/`.
Première installation seulement : suivre `init_local.py`, `user-create` et `library-add` du README.

## 2. Passer des exemples à ton dossier

Créer un petit dossier de travail avec quelques fichiers que tu acceptes d’inventorier.
Dans le terminal du serveur (remplacer le chemin et le compte) :

```powershell
uv run flask --app app root-add --path "C:/Users/VotreNom/Pictures/MonDossier"
uv run flask --app app library-add --username omar --name "Mes médias" --path "C:/Users/VotreNom/Pictures/MonDossier"
```

Redémarrer Flask et actualiser Streamlit. La nouvelle bibliothèque apparaît. Le navigateur
envoie son identifiant ; il ne peut pas s’accorder lui-même accès à un chemin arbitraire.
`root-add` conserve le secret et les racines déjà configurées. Une variable d’environnement
du terminal ou Docker reste prioritaire sur `.env` et doit être mise à jour séparément.

## 3. Suivre le trajet d’un clic

```mermaid
sequenceDiagram
  participant U as Streamlit
  participant A as Flask
  participant W as Exécuteur
  participant D as SQLite
  U->>A: POST /libraries/1/jobs + jeton + {}
  A->>D: créer Job queued
  A-->>U: HTTP 202 + identifiant
  A->>W: lancer le parcours du dossier
  W->>D: running + compteur
  loop toutes les 2 secondes
    U->>A: GET /jobs/id
    A-->>U: état + fichiers inventoriés
  end
  W->>D: Scan + completed (une transaction)
  U->>A: GET /scans/scan_id
  A-->>U: inventaire sauvegardé
```

202 signifie « accepté », pas « terminé ». La requête finit avant le traitement. Le job garde
l’état ; le scan garde le résultat. Sur un petit dossier, tout peut finir avant le premier
rafraîchissement : c’est normal, aucun ralentissement artificiel n’est ajouté.

## 4. Comprendre les syntaxes Streamlit utilisées

```python
with st.form("login"):
    username = st.text_input("Identifiant")
    submitted = st.form_submit_button("Se connecter")
```

`with` regroupe les champs ; le formulaire les envoie ensemble lors du clic.
Sans formulaire, chaque interaction peut relancer l’exécution du script.

```python
st.session_state["token"] = data["access_token"]
```

`session_state` conserve une valeur entre les réexécutions d’une même session.
Un jeton dans un cache partagé risquerait de mélanger les comptes : on ne le met pas en cache.

```python
@st.fragment(run_every=2)
def watch_job(job_id):
    job = api(f"/jobs/{job_id}")
    st.metric("Fichiers inventoriés", job["processed_files"])
```

Le décorateur `@` transforme cette fonction en zone réactualisable. Le fragment relit le statut
toutes les deux secondes pendant que la session est active. Il ne lance pas une nouvelle analyse.
`st.rerun()` réexécute l’application ; `st.stop()` arrête le rendu courant après une erreur.
`st.dataframe` présente le rapport et `st.bar_chart` affiche les catégories.

Le projet choisit Streamlit comme interface principale. Gradio reste expliqué dans l’aide-mémoire
du cours ; empiler deux interfaces similaires n’apporterait pas de fonction utile ici.

## 5. Lire le backend sans tout mémoriser

- `frontend/client.py` : appels HTTP, jeton, délais et erreurs.
- `streamlit_app.py` : formulaires, session et affichage.
- `smartfiles/api.py` : contrôle du compte et admission d’une tâche.
- `smartfiles/jobs.py` : exécution, progression, annulation, reprise.
- `smartfiles/scanner.py` : parcours réel en lecture seule.
- `smartfiles/models.py` et `migrations/` : état durable.

`ThreadPoolExecutor(max_workers=1)` fournit un thread de travail. Un mutex refuse les demandes
supplémentaires au lieu de remplir une file. Chaque thread utilise son propre contexte Flask
et sa propre session de base de données. `commit()` rend les changements durables ; `rollback()`
annule la transaction en cours. L’inventaire final et le statut completed sont validés ensemble.

## 6. Annulation, erreur et redémarrage

queued -> running -> completed. Trois sorties sans résultat : cancelled, failed, interrupted.
Le bouton Annuler enregistre une demande ; le worker la respecte au prochain contrôle.
Fermer le navigateur ne demande pas d’annulation : le travail continue sur le serveur.
Après un arrêt du serveur, le premier accès aux tâches marque les anciennes tâches actives
interrupted. Relancer crée un nouveau job avec `retry_of`, sans effacer l’ancienne tentative.

Limites par défaut : 10 000 fichiers, 100 000 entrées parcourues, 120 secondes. Les limites de
nombre produisent un rapport partiel signalé. Le délai produit un échec. L’arrêt est coopératif,
donc pas instantané si un accès disque bloque. Ne lancer qu’une instance API par base.

## 7. TP de vérification

1. Analyser un dossier contenant une image, une vidéo et un document. Vérifier leurs noms,
   tailles et catégories. Aucune description de scène ne doit être affichée en phase 2.
2. Ajouter un fichier dans ce dossier, relancer et comparer les deux inventaires de l’historique.
   L’ancien résultat reste un instantané, le nouveau contient le fichier ajouté.
3. Recharger la page, se reconnecter et ouvrir un ancien résultat : il est toujours là.
4. Sur un dossier suffisamment grand, demander l’annulation. Si le travail finit avant le clic,
   son résultat reste completed ; l’interface ne prétend pas l’avoir annulé après coup.
5. Se connecter à un deuxième compte : ses bibliothèques et résultats sont distincts.

Les tests automatiques contrôlent l’annulation sur un worker volontairement suspendu uniquement
dans le test. Ils contrôlent aussi les erreurs et la reprise, sans ralentir l’application réelle.

```powershell
uv run pytest -q
uv run ruff check .
uv run flask --app app db check
```

## 8. À expliquer au professeur

« Streamlit présente les données, Flask vérifie les droits, l’exécuteur réalise le travail,
SQLite conserve l’état et les résultats. Le traitement est réel et suivi. La même structure
accueillera ensuite l’analyse des images et des extraits vidéo. »

Question de compréhension : pourquoi un travail long ne doit-il pas tourner dans le fragment
Streamlit ? Parce qu’une réexécution de l’interface pourrait le relancer ; son état doit vivre
sur le serveur, indépendamment des interactions du navigateur.

## Références officielles

- [Fragments Streamlit](https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment)
- [Session State](https://docs.streamlit.io/develop/concepts/architecture/session-state)
- [AppTest](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest)
