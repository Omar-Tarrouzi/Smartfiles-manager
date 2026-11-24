# API v1 - contrat 1.1, application 0.3

Base locale : `http://127.0.0.1:5000/api/v1`. Les routes privées nécessitent
`Authorization: Bearer <access_token>`. OpenAPI complet : [openapi.json](openapi.json).

| Méthode et chemin | Résultat |
|---|---|
| POST /auth/login | 200 : jeton et compte, avec username/password en JSON |
| GET /auth/me | 200 : compte courant |
| POST /auth/logout | 200 : révocation persistante |
| GET /libraries | 200 : bibliothèques attribuées, sans chemins disque |
| POST /libraries/{library_id}/jobs | 202 : tâche acceptée, corps `{}` obligatoire |
| GET /jobs | 200 : les 20 dernières tâches du compte |
| GET /jobs/{job_id} | 200 : état, compteur, erreur éventuelle et scan_id |
| POST /jobs/{job_id}/cancel | 200 : demande d’annulation, corps `{}` |
| POST /jobs/{job_id}/retry | 202 : nouvelle tentative, corps `{}` |
| GET /scans/{scan_id} | 200 : résultat avec rapport |
| GET /history?page=1 | 200 : résultats par pages de 20, has_next |

L’ancien `POST /libraries/{library_id}/scans` est un alias déprécié de `/jobs` : **202 + Job**,
et non plus 201 + Scan. Les consommateurs doivent consulter le job, puis son scan_id.
La réponse 202 comporte `Location: /api/v1/jobs/{id}`. Ni chemin ni limite ne sont acceptés du client.

Exemple de réponse pendant le traitement (identifiants illustratifs) :

```json
{"id": 7, "library": {"id": 1, "name": "Mes médias"}, "state": "running",
 "processed_files": 42, "cancel_requested": false, "scan_id": null,
 "retry_of": null, "error": null}
```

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
Les réponses API sont `Cache-Control: no-store`. Les fichiers source restent en lecture seule.

Public : GET /health (état du processus, pas une garantie de disponibilité du disque/DB), GET /
(ancienne interface HTML). POST /scan historique : 410. Usage local ; HTTPS et protections contre
les tentatives répétées restent à ajouter avant une exposition publique.
