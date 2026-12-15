# Changelog

## Sélections et opérations

- Regroupement par copie, mise en corbeille confirmée et restauration sans écrasement.
- Aperçu des doublons par empreinte de contenu et référence à la copie conservée.
- Indexation visuelle reprenable, indicateurs de couverture et recherche hybride locale.

## 0.4.0 - Phase 3

- Analyse visuelle locale des images et des images échantillonnées dans les vidéos.
- Mode visuel dans Streamlit, progression et descriptions persistantes avec provenance.
- Package smartfiles-ai distribuable, démo multimédia originale et guide pratique.

## 0.3.0 - Phase 2

- Interface Streamlit authentifiée, progression et historique.
- Jobs durables, un exécuteur borné, annulation, erreurs et relance explicite.
- Migration additive et verrou interprocessus ; anciens comptes et scans conservés.
- Commande locale root-add, tests HTTP/Streamlit et guide illustré.
- Création de scan : HTTP 202 + Job, y compris l’ancien alias POST /scans.


## 0.2.0 — 2026-11-23

- Comptes locaux avec mots de passe hachés, JWT expirables et déconnexion avec révocation persistante.
- Bibliothèques attribuées par compte, scans enregistrés, historique paginé et droits vérifiés côté serveur.
- Migration SQLite, contrat OpenAPI, interface de connexion et guide pédagogique de la phase 1.
- Ancienne route publique `/scan` retirée (410).

## 0.1.0 — 2026-11-16

- Fondations Flask et uv, scanner de métadonnées en lecture seule.
- Dashboard français, racines autorisées, exclusions, limite de scan.
- Tests isolés, CI multi-plateforme et configuration Docker locale.
- Documentation d'architecture, API, feuille de route et lots de commits.
