# Change Analysis Service

## 1. Purpose
Piloter une analyse temporelle d'une parcelle : l'utilisateur donne une parcelle et une période, le service enchaîne la
recherche des images, la détection des couronnes, le suivi des arbres, le calcul des changements et l'évaluation du
risque, puis met les indicateurs à disposition.

## 2. Fundamental Concepts
- **Job asynchrone** : le traitement dure plusieurs minutes ; la requête HTTP rend la main tout de suite (202) avec un
  `jobId`, et le client interroge le statut (polling).
- **Événement et broker** : la demande d'analyse est publiée dans RabbitMQ (`AnalysisRequested`) ; l'orchestrateur la
  consomme quand il a de la place. La file garde les demandes même si le service est occupé ou redémarre.
- **Cycle de vie** : `PENDING -> RUNNING -> COMPLETED` ou `FAILED` avec un `failureCode` stable.
- **Orchestration** : un composant (AnalysisOrchestrator) appelle les autres services dans l'ordre et arrête le job au
  premier échec.
- **Acquisition** : une image d'une date donnée ; une analyse en demande au moins deux.

## 3. Technologies
| Technologie | Pourquoi |
|---|---|
| Spring Boot 4.2, Spring Data JPA, MySQL | Service métier et persistance des jobs |
| RabbitMQ (Spring AMQP) | `AnalysisRequested` : file durable, consommateurs limités, file des messages non traités |
| ThreadPoolTaskExecutor | Mode sans broker (tests) : exécution hors du thread HTTP |
| OpenFeign + Eureka | Appels vers user-service, tree-tracking-service, decline-risk-service |
| Feign avec URL configurée | Appels vers les workers Python (hors Eureka) |
| RestClient | Catalogue STAC Copernicus |
| Spring Security (resource server JWT) | Protection des endpoints du service, en plus de la gateway (sections 2.5 et 5.1) |
| Micrometer, Prometheus, OpenTelemetry | Métriques, traces vers Tempo, logs reliés aux traces (section J) |

## 4. Architecture
```
controllers/   AnalysisJobController
services/      AnalysisJobService (création, consultation), AnalysisOrchestrator (exécution)
repositories/  repositories JPA
entities/      AnalysisJob, AnalysisAcquisitionReference, ChangeIndicators
domains/       AnalysisStatus
dtos/, mappers/, exceptions/, config/ (dont SecurityConfig)
integrations/  clients Feign, imagerie, stub/, messaging/, security/ (jeton de service)
```
Même organisation que field-inspection-service, d'après la section 6.1 du rapport.

## 5. Workflow
1. `POST /api/tree-changes/jobs` : contrôle de la période, lecture de la parcelle (géométrie) dans user-service,
   création du job `PENDING`, publication de `AnalysisRequested` dans RabbitMQ, réponse 202.
2. Le consommateur de la file relit la géométrie de la parcelle et l'orchestrateur passe le job en `RUNNING`.
3. Recherche des acquisitions de la période (archive locale ou Copernicus).
4. Image Processing Worker : observations par acquisition.
5. tree-tracking-service : envoi des lots d'observations, lecture des snapshots de la parcelle.
6. Change Detection Worker : indicateurs par arbre, enregistrés dans `change_indicators`.
7. decline-risk-service : évaluation du risque.
8. Job `COMPLETED` (aussi quand il y a moins de deux images : résultat métier explicite, rapport UC-01) ; en cas d'erreur, `FAILED` avec le code de l'étape (par exemple `INCOMPATIBLE_RESOLUTION`).

## 6. Inputs and Outputs
| Endpoint | Entrée | Sortie |
|---|---|---|
| `POST /api/tree-changes/jobs` | `{parcelId, dateFrom, dateTo}` | 202 + `AnalysisJobResponse` |
| `GET /api/tree-changes/jobs/{jobId}` | | statut, dates, `failureCode`, `statusMessage`, `modelVersion` |
| `GET /api/tree-changes/jobs/{jobId}/results` | | `ChangeIndicatorsDTO[]` (409 si pas terminé) |
| `GET /api/tree-changes/jobs?parcelId=&status=` | filtres | liste des jobs |
| `POST /internal/tree-changes/jobs/{jobId}/complete` | `{status, failureCode, statusMessage}` | job mis à jour |

## 7. Implementation
- Les exceptions métier (`InvalidParcelException`, `AnalysisJobNotFoundException`...) ne connaissent pas HTTP ; le
  `GlobalExceptionHandler` choisit le statut et renvoie `ApiResponse.failure`.
- Les erreurs des services appelés sont reprises dans `failureCode` (`RemoteCalls`).
- L'identifiant d'acquisition est dérivé de la source, de la référence et de la date : la même image garde le même
  identifiant d'une analyse à l'autre.
- Au redémarrage, un job resté `RUNNING` passe en `FAILED` (`INTERRUPTED`) ; un job `PENDING` attend son message.
- Enveloppe d'événement du rapport (section 4.3.4), `correlationId` = `jobId` ; message rejoué ignoré si le job n'est
  plus `PENDING` ; message illisible envoyé dans la file `.dlq` ; RabbitMQ indisponible -> 503 `MESSAGE_BROKER_UNAVAILABLE`.
- Profil `stub` : remplace user-service et tree-tracking-service tant qu'ils ne sont pas livrés.
- Sécurité : jetons HS256 de user-service validés avec `JWT_SECRET` ; 401 au format `ApiResponse`. Les appels
  Feign portent un jeton de service, puisque le consommateur RabbitMQ n'a pas de jeton utilisateur.
- Observabilité : `/actuator/prometheus` (`olivesmart_analysis_jobs_total`, `olivesmart_analysis_duration_seconds`),
  traces OTLP, `[traceId-spanId]` dans les logs.

## 8. Technical Decisions
- **RabbitMQ pour lancer l'analyse** : le rapport le choisit pour les traitements longs (section 2.3.4). La file
  limite les analyses simultanées et ne perd pas une demande si le service est occupé ; message acquitté en fin de
  traitement (délai d'acquittement de RabbitMQ porté à 2 h dans `ifra/docker-compose.yaml`).
- **Géométrie relue dans user-service** : l'événement ne transporte que les données minimales du tableau 27.
- **Change Analysis transmet les observations à Tree Tracking** (figure 15 et tableau 34 du rapport), le worker ne
  connaît pas Tree Tracking.
- **Archive locale très haute résolution pour la démo** : Sentinel-2 est trop grossier pour les couronnes.
- **JWT HS256 avec le secret partagé** : c'est le choix de user-service, qui émet les jetons, et de la gateway.
- **`/actuator/prometheus` ouvert** comme `health` : Prometheus le lit sur le réseau interne. Il n'est pas routé par
  la gateway.

## 9. Limitations
- Un job interrompu en cours d'exécution n'est pas repris automatiquement (il passe en `FAILED`).
- Les endpoints parcelles de user-service ne sont pas encore spécifiés (`GET /api/parcels/{id}` à confirmer).
- Le profil `stub` fait un suivi d'arbres minimal (plus proche voisin), pas l'algorithme de tree-tracking-service.
- La stack Grafana (Prometheus, Loki, Alloy, Tempo) n'est pas encore dans `ifra/` : le service est prêt à y être branché.
- Pas encore de règle par rôle : tout jeton valide est accepté (les rôles sont lus, `ROLE_SERVICE` compris).

## 10. Defense Questions
- *Pourquoi 202 et pas 200 ?* La ressource n'est pas encore produite ; 202 indique un traitement accepté et en cours.
- *Que se passe-t-il si le worker plante ?* Le job passe en `FAILED` avec le code renvoyé ; il ne reste jamais bloqué.
- *Comment éviter deux analyses identiques en parallèle ?* 409 `JOB_ALREADY_RUNNING` pour la même parcelle et période.
- *Pourquoi les workers ne sont pas dans Eureka ?* Ce sont des composants Python techniques ; leur URL est configurée.
- *Pourquoi RabbitMQ et pas seulement `@Async` ?* La demande survit à un redémarrage, le nombre d'analyses simultanées
  est réglé par les consommateurs, et d'autres services peuvent écouter les événements.
- *Et si le même message arrive deux fois ?* Le job n'est plus `PENDING`, le message est ignoré.
- *Pourquoi protéger le service alors que la gateway vérifie déjà le jeton ?* Le rapport (section 2.5.3) demande que
  la sécurité ne repose pas seulement sur la gateway. Un appel direct au service, sans passer par elle, est refusé.
- *Comment un service s'authentifie-t-il auprès d'un autre ?* Avec un jeton court (rôle `SERVICE`), signé avec le
  même secret que user-service.
- *Comment suivre une analyse de bout en bout ?* Avec une seule trace : `traceparent` passe par Feign, par RabbitMQ
  et par les workers Python. Dans Grafana, on passe d'un log (`traceId`) à sa trace dans Tempo.
