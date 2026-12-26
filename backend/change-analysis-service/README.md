# change-analysis-service

Microservice **Change Analysis** d'OliveSmart (rapport sprint 2, figures 10, 15, 16 et 19 ; tableaux 24 et 30).

Il reçoit une demande d'analyse (une parcelle, une période), crée un **AnalysisJob** et pilote les étapes longues en
arrière-plan : recherche des images, détection des couronnes, suivi des arbres, calcul des indicateurs de changement,
évaluation du risque. Le client suit l'avancement par polling.

```
PENDING ──> RUNNING ──> COMPLETED
                  └───> FAILED (failureCode)
```

## Endpoints (rapport, tableau 30)

| Méthode | Endpoint | Réponse | Erreurs |
|---|---|---|---|
| `POST` | `/api/tree-changes/jobs` | **202** + `AnalysisJobResponse`, en-tête `Location` | 400, 404, 409, 503 |
| `GET` | `/api/tree-changes/jobs/{jobId}` | 200 : statut du job | 404 |
| `GET` | `/api/tree-changes/jobs/{jobId}/results` | 200 : `ChangeIndicatorsDTO[]`, par `changeScore` décroissant | 404, 409 |
| `GET` | `/api/tree-changes/jobs?parcelId=&status=` | 200 : jobs, les plus récents d'abord | 400 |
| `POST` | `/internal/tree-changes/jobs/{jobId}/complete` | 200 : fin de traitement signalée par un composant interne | 400, 404, 409 |

Toutes les réponses utilisent `ApiResponse` du module `api-contract`.

### Créer une analyse

```json
POST /api/tree-changes/jobs
{ "parcelId": "uuid", "dateFrom": "2019-01-01", "dateTo": "2021-12-31" }
```

Réponse (`AnalysisJobResponse`, section 5.3, complétée par le suivi) :

```json
{ "jobId": "uuid", "parcelId": "uuid", "dateFrom": "2019-01-01", "dateTo": "2021-12-31", "status": "PENDING",
  "createdAt": "...", "startedAt": null, "completedAt": null, "failureCode": null, "statusMessage": null,
  "modelVersion": null }
```

L'utilisateur est lu dans l'en-tête `X-User-Id` (posé par la Gateway après authentification) et gardé dans `createdBy`.

### Résultats

`ChangeIndicatorsDTO` : `{jobId, treeId, crownAreaVariation, vegetationVariation, changeScore, computedAt,
qualityStatus, reliable}`. `qualityStatus` et `reliable` viennent des garde-fous du modèle : un indicateur non fiable
est gardé (traçabilité) mais n'est pas classé par decline-risk-service.

### Codes d'erreur

| HTTP | Code | Cas |
|---|---|---|
| 400 | `INVALID_PERIOD` | `dateFrom` après `dateTo` |
| 400 | `PARCEL_WITHOUT_GEOMETRY` | La parcelle n'a pas de géométrie |
| 400 | `VALIDATION_ERROR`, `INVALID_REQUEST` | Champ manquant ou illisible |
| 404 | `PARCEL_NOT_FOUND`, `JOB_NOT_FOUND` | Parcelle ou job inconnu |
| 409 | `JOB_ALREADY_RUNNING` | Une analyse de la même parcelle et de la même période est en cours |
| 409 | `JOB_NOT_COMPLETED`, `JOB_ALREADY_FINISHED` | Résultats demandés trop tôt ; job déjà terminé |
| 503 | `USER_SERVICE_UNAVAILABLE` | user-service injoignable |

## Orchestration (AnalysisOrchestrator)

Exécutée hors du thread HTTP, déclenchée par RabbitMQ (voir « Communication asynchrone »), 2 analyses en parallèle
par défaut (`olivesmart.analysis.concurrent-jobs`).

| Étape | Appel | Échec possible (`failureCode`) |
|---|---|---|
| 1. Images de la période | `ImageryProviderClient` | `COPERNICUS_UNAVAILABLE`. Moins de 2 images : pas un échec, voir ci-dessous |
| 2. Couronnes | Image Processing Worker `POST /processing/jobs/{jobId}` | code du worker, par exemple `INCOMPATIBLE_RESOLUTION`, `IMAGE_NOT_FOUND` |
| 3. Suivi des arbres | tree-tracking-service `POST /internal/acquisitions/{acquisitionId}/observations`, puis `GET /internal/parcels/{parcelId}/snapshots` | code renvoyé, `TREE_TRACKING_UNAVAILABLE`, `NO_TRACKED_TREE` |
| 4. Indicateurs | Change Detection Worker `POST /change-detection/jobs` | code du worker, par exemple `MODEL_UNAVAILABLE` |
| 5. Risque | decline-risk-service `POST /internal/risk-assessments` | code renvoyé, `DECLINE_RISK_UNAVAILABLE` |

- **Moins de deux images sur la période** (rapport, UC-01) : le job se termine en `COMPLETED`, sans indicateur,
  avec un `statusMessage` explicite. `FAILED` est réservé à l'échec d'un worker ou d'une source.
- Les lots d'observations sont transmis à tree-tracking-service **par ce service** (figure 15 et tableau 34),
  dans l'ordre chronologique des acquisitions.
- L'identifiant d'une acquisition est dérivé de sa source, de sa référence et de sa date : la même image garde le même
  identifiant d'une analyse à l'autre.
- Seuls les snapshots des acquisitions du job sont envoyés au Change Detection Worker.
- Au redémarrage du service, un job resté `PENDING` ou `RUNNING` passe en `FAILED` (`INTERRUPTED`).

## Communication asynchrone (RabbitMQ)

Le rapport choisit RabbitMQ pour les traitements longs (section 2.3.4) et propose l'événement `AnalysisRequested`
(tableau 27 : producteur Change Analysis, consommateur l'orchestrateur d'analyse).

1. `POST /api/tree-changes/jobs` enregistre le job `PENDING` et publie `AnalysisRequested` sur l'exchange topic
   `olivesmart.events` (clé de routage = type d'événement), puis répond 202.
2. `AnalysisRequestedListener` consomme la file durable `change-analysis.analysis-requested`, relit la géométrie de
   la parcelle dans user-service et exécute l'analyse. Le message est acquitté à la fin : la file garde les demandes
   si le service est occupé ou redémarre.

Enveloppe commune (rapport, section 4.3.4) :

```json
{
  "eventId": "uuid",
  "eventType": "AnalysisRequested",
  "occurredAt": "2026-12-25T18:49:20Z",
  "producer": "change-analysis-service",
  "correlationId": "<jobId>",
  "payload": {"jobId": "uuid", "parcelId": "uuid", "dateFrom": "2019-01-01", "dateTo": "2021-12-31"}
}
```

Fiabilité (rapport, section 2.3.5) :

| Cas | Comportement |
|---|---|
| message rejoué pour un job qui n'est plus `PENDING` | ignoré : pas de double traitement |
| message illisible ou incomplet | rejeté vers `change-analysis.analysis-requested.dlq` (exchange `olivesmart.events.dlx`) |
| RabbitMQ indisponible à la création | job `FAILED` (`MESSAGE_BROKER_UNAVAILABLE`), réponse 503 |
| redémarrage du service | un job `RUNNING` commencé avant passe en `FAILED` (`INTERRUPTED`) ; un job `PENDING` attend son message |
| suivi d'un traitement | `correlationId` = `jobId`, repris par decline-risk-service dans `RiskAssessmentCompleted` |

Sans broker (`MESSAGING_ENABLED=false`, utilisé par les tests), l'analyse part sur un exécuteur local : même cycle
de vie du job.

## Sources d'images

`olivesmart.imagery.provider` :

| Valeur | Source | Remarque |
|---|---|---|
| `local-archive` (défaut) | Liste d'images très haute résolution (`olivesmart.imagery.local-archive`) | Démo : orthophotos OQDS WorldView-2 à 0,5 m. Les chemins doivent être autorisés côté worker (`OLIVESMART_IMAGE_ROOTS`) |
| `copernicus` | Catalogue STAC public Copernicus Data Space, Sentinel-2 L2A, filtre nuages ≤ 20 % | À 10 m par pixel, une couronne d'olivier (3 à 6 m) n'est pas visible : le worker refuse ces images avec `INCOMPATIBLE_RESOLUTION`. Le job passe en `FAILED` avec ce code, au lieu de produire de faux résultats |

```yaml
olivesmart:
  imagery:
    provider: local-archive
    local-archive:
      - reference: oqds-wv2-2019
        date: 2019-06-15
        path: C:/data/oqds/raster_data/2019_WV2_RGB.tif
      - reference: oqds-wv2-2021
        date: 2021-06-15
        path: C:/data/oqds/raster_data/2021_WV2_RGB.tif
```

## Modèle de données (rapport, tableau 24)

| Table | Contenu |
|---|---|
| `analysis_jobs` | `AnalysisJob` : parcelle, période, statut, dates, `failureCode`, plus `statusMessage` et `modelVersion` (reproductibilité) |
| `analysis_acquisitions` | `AnalysisAcquisitionReference` : acquisitions utilisées par chaque job |
| `change_indicators` | `ChangeIndicators` : un enregistrement par (job, arbre) |

## Profil `stub` (développement)

Tant que user-service et tree-tracking-service ne sont pas livrés, le profil `stub` les remplace :

- `StubParcelClient` : toute parcelle a la géométrie `olivesmart.stub.parcel-geometry` (voir `application-stub.yaml`) ;
- `StubTreeTrackingClient` : suivi en mémoire, pour une seule parcelle. Une observation est rattachée à l'arbre le plus
  proche à moins de 2,5 m, sinon elle crée un arbre. Ce n'est pas l'algorithme de tree-tracking-service.

## Sécurité (rapport, sections 2.5 et 5.1)

Le service protège ses propres endpoints, en plus de la gateway (Spring Security, resource server JWT).

- Jetons **HS256** signés avec `JWT_SECRET`, le même secret que user-service (qui émet les jetons) et la gateway.
  Le claim `roles` devient `ROLE_USER`, `ROLE_ADMIN` ou `ROLE_SERVICE`.
- `/api/**` et `/internal/**` : jeton obligatoire, sinon **401** `UNAUTHENTICATED` au format `ApiResponse`.
- `/internal/**` n'est pas routé par la gateway : seuls les autres services l'appellent.
- Appels sortants (Feign) : le service ajoute un **jeton de service** court (5 min, sujet `change-analysis-service`, rôle `SERVICE`),
  signé avec le même secret. C'est nécessaire hors d'une requête utilisateur, par exemple dans le consommateur RabbitMQ.
- Ouverts sans jeton : `/actuator/health`, `/actuator/info`, `/actuator/prometheus`, pour la supervision.
  **Ne pas les router par la gateway.**
- `OLIVESMART_SECURITY_ENABLED=false` coupe le contrôle (tests, démonstration locale), comme dans field-inspection-service.

## Observabilité (rapport, section J)

- **Métriques** : `GET /actuator/prometheus` (Micrometer), étiquette `application="change-analysis-service"`. En plus des métriques
  JVM, HTTP, RabbitMQ et Feign :
  - `olivesmart_analysis_jobs_total{status, failure_code}` : analyses terminées (COMPLETED, FAILED) ;
  - `olivesmart_analysis_duration_seconds{status}` : durée d'exécution, de RUNNING à la fin.
- **Traces** : Micrometer Tracing avec le pont OpenTelemetry, export OTLP/HTTP vers Tempo (`OTEL_TRACES_ENDPOINT`).
  L'en-tête `traceparent` suit les appels Feign et les messages RabbitMQ (`observation-enabled`). Une analyse forme
  donc une seule trace : HTTP, `AnalysisRequested`, consommateur, workers Python, decline-risk-service, puis
  `RiskAssessmentCompleted`.
- **Logs** : sortie standard, avec `[traceId-spanId]` sur chaque ligne. Alloy les collecte vers Loki, et on passe
  d'un log à sa trace dans Grafana.
- Mêmes propriétés que field-inspection-service : échantillonnage `TRACING_SAMPLING_PROBABILITY` (0.1). Les
  métriques et les logs ne partent pas en OTLP, puisque Prometheus et Alloy les récupèrent eux-mêmes.

## Lancer

Prérequis : JDK 17 ou plus (Java 17, comme les autres services et `api-contract`), MySQL, RabbitMQ, Eureka, `python-workers` démarré.
MySQL et RabbitMQ : `docker compose -f ifra/docker-compose.yaml --env-file .env up -d` (console RabbitMQ sur
http://localhost:15672).

```bash
cd backend
mvn -N install && mvn install -f api-contract/pom.xml     # une fois
cd change-analysis-service
mvn spring-boot:run                                        # ou -Dspring-boot.run.profiles=stub
```

| Variable | Défaut |
|---|---|
| `CHANGE_ANALYSIS_PORT` | `8082` |
| `CHANGE_ANALYSIS_DB_URL` | `jdbc:mysql://localhost:3306/change_analysis_db?createDatabaseIfNotExist=true&serverTimezone=UTC` |
| `DB_USERNAME` / `DB_PASSWORD` | `root` / `MYSQL_ROOT_PASSWORD` (`root` par défaut, comme `ifra/docker-compose.yaml`) |
| `EUREKA_URL` | `http://localhost:8761/eureka/` |
| `WORKERS_URL` | `http://localhost:8000` |
| `IMAGERY_PROVIDER` | `local-archive` |
| `MESSAGING_ENABLED` | `true` (`false` : exécuteur local, sans RabbitMQ) |
| `RABBITMQ_HOST` / `RABBITMQ_PORT` | `localhost` / `5672` |
| `RABBITMQ_USERNAME` / `RABBITMQ_PASSWORD` | `olivesmart` / `olivesmart` (comme `.env.example`) |
| `JWT_SECRET` | secret de développement de `.env.example` ; le même dans tous les services |
| `OLIVESMART_SECURITY_ENABLED` | `true` |
| `OTEL_TRACES_ENDPOINT` | `http://localhost:4318/v1/traces` (Tempo) |
| `TRACING_SAMPLING_PROBABILITY` | `0.1` |

Timeouts de lecture : 30 min pour le traitement d'image, 10 min pour la détection de changement.

## Tests

```bash
mvn test
```

- `AnalysisJobApiTest` (H2, dépendances simulées) : analyse complète puis résultats, filtrage des snapshots, code
  d'erreur du worker repris dans `failureCode`, une seule image (COMPLETED sans indicateur), résultats demandés trop tôt, période invalide, parcelle inconnue, job inconnu,
  fin de traitement refusée sur un job terminé.
- `AnalysisRequestedMessagingTest` : enveloppe de l'événement, broker indisponible (503), job exécuté, message rejoué
  ignoré, parcelle illisible, message illisible vers la file des messages non traités.
- `StubTreeTrackingClientTest`, `StubProfileTest` : profil de développement.
- `SecurityAndMetricsTest` (sécurité activée, vrais jetons HS256) : 401 sans jeton et avec un mauvais secret, jeton
  user-service accepté, `/internal/**` accepté avec le jeton de service, jeton ajouté aux appels Feign,
  `/actuator/prometheus` ouvert.

Essai avec sécurité et traces (RabbitMQ, collecteur OTLP local, workers, decline-risk-service, ce service) : 401 sans
jeton, 202 avec un jeton user-service, job `COMPLETED` (339 comparés, 245 évalués, 11 à inspecter). L'appel à
decline-risk-service passe avec le jeton de service. Une seule trace contient les 3 services, de la requête HTTP
jusqu'à `RiskAssessmentCompleted`.

Essai avec RabbitMQ 4.4 (conteneur de `ifra/docker-compose.yaml`) : création du job (202), `AnalysisRequested`
consommé, job `COMPLETED` avec le même résultat que ci-dessous, puis `RiskAssessmentCompleted` publié par
decline-risk-service avec le même `correlationId` (11 candidats). Message illisible -> `.dlq` ; message rejoué ->
ignoré ; RabbitMQ arrêté -> 503 `MESSAGE_BROKER_UNAVAILABLE`.

Essai de bout en bout (workers + decline-risk-service + ce service, profil `stub`, bloc OQDS 2838_18045 de 250 m,
images 2019 et 2021) : job `COMPLETED`, 339 arbres comparés, 245 évalués, 11 à inspecter ; 94 indicateurs
`IMAGE_UNUSABLE` non classés. Sur le bloc 2841_18043 (26 % d'arbres morts), le garde-fou G4 suspend le lot
(`BATCH_SUSPENDED`) : le taux d'alerte sort de la plage calibrée et aucun risque n'est attribué.

## Structure

Organisation par rôles, comme le décrit le rapport (section 6.1 : Controller, Service, Repository, Entity, DTO,
Mapper, et une couche d'intégration dédiée aux clients interservices), avec les mêmes dossiers que
field-inspection-service :

```
controllers/   AnalysisJobController (endpoints du tableau 30)
services/      AnalysisJobService (création, consultation), AnalysisOrchestrator (exécution),
               AnalysisLauncher (RabbitMQ ou exécuteur local)
repositories/  repositories JPA
entities/      AnalysisJob, AnalysisAcquisitionReference, ChangeIndicators
domains/       AnalysisStatus
dtos/          contrats JSON du rapport (section 5.3)
mappers/       AnalysisMapper (entités -> DTO)
exceptions/    exceptions métier, GlobalExceptionHandler (exceptions -> ApiResponse)
integrations/  ParcelClient, TreeTrackingClient, DeclineRiskClient (Feign + Eureka),
               ImageProcessingClient, ChangeDetectionClient (Feign, URL des workers),
               ImageryProviderClient (archive locale, Copernicus), RemoteCalls, dto/, stub/
               messaging/ : EventPublisher, RabbitAnalysisLauncher, AnalysisRequestedListener, IntegrationEvent
               security/ : ServiceTokenProvider, ServiceTokenInterceptor (jeton de service pour Feign)
config/        SecurityConfig (JWT), RabbitMQ (exchange, files), exécuteur local, propriétés
```

Les services ne dépendent pas de HTTP : les statuts HTTP sont choisis uniquement dans
`GlobalExceptionHandler`, et le contrôleur convertit les entités en DTO avec le mapper.
