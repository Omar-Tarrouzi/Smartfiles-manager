# API v1 - contrat 1.5, application 0.4

Base locale : `http://127.0.0.1:5000/api/v1`. Les routes privées nécessitent
`Authorization: Bearer <access_token>`. OpenAPI complet : [openapi.json](openapi.json).

| Méthode et chemin | Résultat |
|---|---|
| POST /auth/login | 200 : jeton et compte, avec username/password en JSON |
| GET /auth/me | 200 : compte courant |
| POST /auth/logout | 200 : révocation persistante |
| GET /libraries | 200 : bibliothèques attribuées, sans chemins disque |
| POST /libraries/{library_id}/jobs | 202 : tâche acceptée, corps `{}` obligatoire |
| POST /libraries/{library_id}/vision-jobs | 202 : inventaire et descriptions visuelles, corps `{}` |
| POST /libraries/{library_id}/selection | 200 : critères et aperçu des fichiers ciblés |
| GET /jobs | 200 : les 20 dernières tâches du compte |
| GET /jobs/{job_id} | 200 : état, compteur, erreur éventuelle et scan_id |
| POST /jobs/{job_id}/cancel | 200 : demande d’annulation, corps `{}` |
| POST /jobs/{job_id}/retry | 202 : nouvelle tentative, corps `{}` |
| GET /libraries/{library_id}/inventory | 200 : dernier inventaire ou null |
| GET /scans/{scan_id}/file?path=… | 200 : fichier inventorié, 409 s’il a changé, 413 au-delà de 16 Mio |
| GET /scans/{scan_id} | 200 : résultat avec rapport |
| POST /scans/{scan_id}/actions | 201 · Préparer une copie, une mise en corbeille, un déplacement ou un renommage |
| POST /actions/{action_id}/execute | 200 : exécuter un plan confirmé, avec les résultats par fichier |
| POST /actions/{action_id}/restore | 200 : restaurer les fichiers disponibles sans écraser |
| GET /actions | 200 : les 100 dernières opérations effectuées du compte |
| GET /history?page=1 | 200 : résultats par pages de 20, has_next |

L’aperçu accepte `{"operation":"delete","kind":"powerpoint","before":"2024-12-06"}`
en mode guidé, ou `{"prompt":"Regroupe mes vidéos de chiens"}` en mode libre. Une action
explicite dans `operation` est prioritaire sur celle proposée par le modèle. `kind`, `keywords`
et `before` sont facultatifs en mode guidé. L’API renvoie au plus 100 lignes, le nombre total et
l’identifiant de l’inventaire. Une demande ambiguë renvoie `needs_clarification` avec une question.
Une bibliothèque sans inventaire renvoie 409. Cette route effectue uniquement une lecture.
`semantic: true` permet la recherche par sens pour Rechercher, Regrouper, Déplacer et Renommer.
`kind: "doublon"` compare des contenus identiques et indique le fichier conservé.
`coverage` expose le nombre de médias compatibles, décrits, en attente et en erreur.

La préparation attend `operation` et `paths` (chemins présents dans le scan).
Pour une copie (`group`) ou un déplacement (`move`), indiquer `destination`, le nom d’un nouveau dossier enfant.
Pour `rename`, fournir dans `names` un nom sans point ni extension par chemin, dans le même ordre.
Le serveur conserve le dossier et l’extension. Le champ `target` de chaque élément indique la cible d’un renommage ou d’un déplacement.

```json
{"operation":"rename","paths":["sub/photo.jpg"],"names":["guitare-rouge"]}
```

Exécution et restauration attendent exactement `{"confirm":true}`. Le plan expire
après 30 minutes. Le statut et les résultats par fichier sont conservés en base.

L’ancien `POST /libraries/{library_id}/scans` est un alias déprécié de `/jobs` : **202 + Job**,
et non plus 201 + Scan. Les consommateurs doivent consulter le job, puis son scan_id.
La réponse 202 comporte `Location: /api/v1/jobs/{id}`. Ni chemin ni limite ne sont acceptés du client.

Exemple de réponse pendant le traitement (identifiants illustratifs) :

```json
{"id": 7, "library": {"id": 1, "name": "Mes médias"}, "state": "running",
 "processed_files": 42, "cancel_requested": false, "scan_id": null,
 "retry_of": null, "error": null}
```

Les tâches exposent aussi `mode` (`inventory` ou `vision`), `processed_media` (médias traités,
y compris les erreurs individuelles) et `total_media` (nul tant que la sélection est inconnue).
En mode visuel, `report.vision` contient `model`, `model_digest`, `pipeline_version`,
`eligible_media` et `items`. Chaque item présente le chemin relatif, sa durée de traitement,
puis une description et des mots-clés ou une erreur. Les vidéos incluent `frames` avec les
horodatages en secondes et les observations correspondantes. La relance conserve le mode.

Les réponses complètes incluent created_at, started_at, finished_at au format UTC ISO 8601.
États : queued, running, completed, failed, cancelled, interrupted. Relance possible uniquement
après failed/cancelled/interrupted ; elle crée un nouveau job lié via retry_of. Un travail déjà
terminé reste terminé si une demande d’annulation arrive trop tard.

400 : entrée incorrecte ; 401 : jeton absent/invalide/expiré/révoqué ; 403 : dossier inaccessible ;
404 : objet absent ou appartenant à un autre compte ; 409 : exécuteur occupé ou relance impossible ;
413 : corps trop volumineux ; 503 : base indisponible ou autre processus possédant le worker.
Les erreurs ont la forme `{"error": "message"}`. Le compteur n’est pas un pourcentage.

Chaque ressource est filtrée par propriétaire, y compris annulation et relance. Au premier accès
aux jobs après arrêt, les anciens travaux actifs passent interrupted. Aucun redémarrage automatique.
Les réponses API sont `Cache-Control: no-store`. La lecture et l’analyse ne modifient pas les fichiers.

Public : GET /health (état du processus, pas une garantie de disponibilité du disque/DB), GET /
(ancienne interface HTML). POST /scan historique : 410. Usage local ; HTTPS et protections contre
les tentatives répétées restent à ajouter avant une exposition publique.

## Corrections du classement

POST /api/v1/libraries/{library_id}/feedback attend le jeton utilisateur et les champs receipt, position (à partir de zéro) et relevant (booléen). Le reçu signé de la recherche expire après 30 minutes. Le service de classement expose POST /feedback et GET /evaluation avec X-API-Key. Les corrections sont remplaçables et le score de Brier est calculé sur les réponses disponibles par version.
