# decline-risk-service

Microservice **Decline Risk** d'OliveSmart (rapport sprint 1, section 2.2.4 ; sprint 2, figures 6, 11, 16 et 21).

Il transforme les indicateurs de changement d'une analyse en **score de dépérissement** et en **niveau de risque**
par arbre, garde l'historique des évaluations et fournit la liste priorisée des arbres à inspecter.
Il ne traite aucune image et ne confirme jamais l'état réel d'un arbre : un `HIGH_RISK` signifie qu'une inspection
humaine est utile, pas que l'arbre est malade.

## Endpoints (rapport, tableau 31)

| Méthode | Endpoint | Appelant | Réponse |
|---|---|---|---|
| `POST` | `/internal/risk-assessments` | change-analysis-service | **201** + résultat de l'évaluation |
| `GET` | `/api/trees/{treeId}/risk-assessments` | client web (via la Gateway) | 200 : historique des évaluations de l'arbre |
| `GET` | `/api/parcels/{parcelId}/risk-assessments` | client web (via la Gateway) | 200 : risque courant de chaque arbre de la parcelle |
| `GET` | `/internal/inspection-candidates?parcelId=&limit=` | field-inspection-service | 200 : arbres `INSPECTION_REQUIRED` puis `HIGH_RISK`, par score décroissant |

Toutes les réponses utilisent `ApiResponse` du module `api-contract`.

### `POST /internal/risk-assessments` (RiskAssessmentDTO, section 5.3)

```json
{
  "analysisJobId": "uuid",
  "parcelId": "uuid",
  "analysisDate": "2026-06-01",
  "indicators": [
    { "treeId": "uuid", "changeScore": 0.73, "crownAreaVariation": -0.18, "vegetationVariation": -0.12,
      "reliable": true, "qualityStatus": "ALERT_TO_VERIFY" }
  ]
}
```

`reliable` et `qualityStatus` viennent des garde-fous du modèle (Change Detection Worker). Un indicateur non fiable
n'est pas classé : il est renvoyé dans `skipped` avec sa raison (`UNRELIABLE_BATCH_SUSPENDED`...).

Réponse `data` : `{analysisJobId, evaluatedCount, inspectionCandidateCount, assessments[], skipped[]}` où chaque
évaluation suit `RiskAssessmentResponse` : `{treeId, declineScore, status, evaluatedAt}`.

| HTTP | Code | Cas (UC-04) |
|---|---|---|
| 400 | `INVALID_INDICATORS`, `INVALID_REQUEST` | Indicateurs incomplets, hors bornes, ou même arbre deux fois |
| 404 | `TREE_NOT_FOUND` | Arbre inconnu de tree-tracking-service (rien n'est enregistré) |
| 409 | `INCONSISTENT_TREE_REFERENCE` | L'arbre n'appartient pas à la parcelle de l'analyse (rien n'est enregistré) |
| 503 | `TREE_TRACKING_UNAVAILABLE` | tree-tracking-service injoignable |

Un même `analysisJobId` n'est jamais compté deux fois pour un arbre (`ALREADY_EVALUATED`) : un nouvel envoi après
une erreur réseau ne fausse pas la règle de persistance.

## RiskRuleEngine

1. **Score de dépérissement** : moyenne pondérée de `changeScore`, de la perte de surface de couronne
   (`-crownAreaVariation`) et de la perte de verdure (`-vegetationVariation`), multipliée par un coefficient
   saisonnier du mois de l'analyse, bornée à [0, 1].
2. **Seuils** :

   | Score | Statut |
   |---|---|
   | < 0,5063 | `LOW_RISK` |
   | 0,5063 - 0,7185 | `MODERATE_RISK` |
   | ≥ 0,7185 | `HIGH_RISK` |

3. **Persistance** : un arbre `HIGH_RISK` passe en `INSPECTION_REQUIRED` s'il était déjà à risque élevé à l'analyse
   précédente (2 évaluations consécutives), ou si son score dépasse 0,9308 (alerte forte).

### D'où viennent les valeurs

Le rapport demande que les paramètres soient configurables et ne fixe aucune valeur. Les valeurs initiales viennent
de la calibration du Siamese v2 sur la Validation OQDS, pour ne rien inventer :

- 0,7185 : seuil de décision du modèle (F1 maximal) ;
- 0,5063 et 0,9308 : bornes de la bande d'incertitude G3. Au-dessus de 0,9308, la précision mesurée en Test est 0,72 ;
- poids : 1 pour `changeScore`, 0 pour la surface et la verdure. Ces deux signaux ne sont pas encore calibrés : leur
  poids sera fixé quand les inspections terrain fourniront des étiquettes (données de référence, BF16) ;
- coefficients saisonniers : neutres (1,0) tant qu'aucune série multi-saisons n'est disponible.

Tout est dans `application.yaml`, sous `olivesmart.risk`. `rules-version` doit être changé à chaque modification.

## Modèle de données (rapport, tableau 25)

| Table | Contenu |
|---|---|
| `risk_analyses` | Risque courant d'un arbre (un enregistrement par `treeId`) : score, statut, dernière analyse, parcelle et position lues dans tree-tracking-service |
| `risk_chronology_entries` | Une ligne par évaluation, jamais modifiée (`updatable = false`) ; unique par (arbre, analyse) |

`treeId`, `parcelId` et `analysisJobId` sont des identifiants d'autres services : pas de clé étrangère.

## Communication

- Appelle **tree-tracking-service** par OpenFeign (`GET /api/trees/{treeId}`) pour les données de l'arbre
  (rapport, figure 16, étape 7). Timeouts : 2 s de connexion, 5 s de lecture.
- Profil Spring **`stub`** : remplace tree-tracking-service par `StubTreeTrackingClient` (arbres connus, sans
  position) tant que ce service n'est pas livré. À n'utiliser qu'en développement.

- Publie **`RiskAssessmentCompleted`** sur RabbitMQ (rapport, tableau 27 : producteur Decline Risk, consommateur
  Field Inspection) une fois l'évaluation enregistrée. Exchange `olivesmart.events`, clé de routage
  `RiskAssessmentCompleted`, enveloppe commune du rapport (section 4.3.4), `correlationId` = `analysisJobId` :

  ```json
  {"eventId": "uuid", "eventType": "RiskAssessmentCompleted", "occurredAt": "...", "producer": "decline-risk-service",
   "correlationId": "<analysisJobId>",
   "payload": {"analysisJobId": "uuid", "parcelId": "uuid", "evaluatedCount": 245,
               "inspectionCandidates": [{"treeId": "uuid", "riskAnalysisId": "uuid", "declineScore": 0.95,
                                         "status": "INSPECTION_REQUIRED"}]}}
  ```

  Field Inspection crée sa propre file et la lie à cette clé. Si RabbitMQ ne répond pas, l'évaluation reste
  enregistrée et les candidats restent lisibles par `GET /internal/inspection-candidates`.

## Lancer

Prérequis : JDK 25 (le module `api-contract` est compilé pour Java 25), MySQL, RabbitMQ, Eureka
(`docker compose -f ifra/docker-compose.yaml --env-file .env up -d` pour MySQL et RabbitMQ).

```bash
cd backend
mvn -N install && mvn install -f api-contract/pom.xml     # une fois : installe api-contract en local
cd decline-risk-service
mvn spring-boot:run                                        # ou -Dspring-boot.run.profiles=stub
```

| Variable | Défaut |
|---|---|
| `DECLINE_RISK_PORT` | `8084` |
| `DECLINE_RISK_DB_URL` | `jdbc:mysql://localhost:3306/decline_risk_db?createDatabaseIfNotExist=true&serverTimezone=UTC` |
| `DB_USERNAME` / `DB_PASSWORD` | `root` / `MYSQL_ROOT_PASSWORD` (`root` par défaut, comme `ifra/docker-compose.yaml`) |
| `EUREKA_URL` | `http://localhost:8761/eureka/` |
| `MESSAGING_ENABLED` | `true` (`false` : pas de publication, utilisé par les tests) |
| `RABBITMQ_HOST` / `RABBITMQ_PORT` | `localhost` / `5672` |
| `RABBITMQ_USERNAME` / `RABBITMQ_PASSWORD` | `olivesmart` / `olivesmart` (comme `.env.example`) |

## Tests

```bash
mvn test
```

- `RiskRuleEngineTest` : score, poids, coefficient saisonnier, seuils, persistance, alerte forte.
- `RiskAssessmentApiTest` (H2, tree-tracking-service simulé) : évaluation puis consultation, ordre des candidats,
  historique, idempotence, indicateurs invalides, arbre inconnu, arbre d'une autre parcelle, arbre en double.
- `RiskEventPublisherTest` : enveloppe de `RiskAssessmentCompleted`, candidats avec `riskAnalysisId`, broker
  indisponible sans échec de l'évaluation.

## Structure

Organisation par rôles, comme le décrit le rapport (section 6.1 : Controller, Service, Repository, Entity, DTO,
Mapper, et une couche d'intégration dédiée aux clients interservices), avec les mêmes dossiers que
field-inspection-service :

```
controllers/   RiskAssessmentController (endpoints du tableau 31)
services/      RiskAssessmentService, RiskRuleEngine (règles de risque)
repositories/  repositories JPA
entities/      RiskAnalysis, RiskChronologyEntry (tableau 25)
domains/       RiskStatus, ChangeIndicators, RiskAssessmentCommand, RiskEvaluation
dtos/          contrats JSON du rapport (section 5.3)
mappers/       RiskMapper (DTO <-> objets métier)
exceptions/    exceptions métier, GlobalExceptionHandler (exceptions -> ApiResponse)
integrations/  TreeTrackingClient (Feign), stub/
               messaging/ : RiskEventPublisher, IntegrationEvent, RiskAssessmentCompletedPayload
config/        RiskRuleProperties (seuils et poids), RabbitConfig, MessagingProperties
```

Les services ne dépendent pas de HTTP : les statuts HTTP sont choisis uniquement dans
`GlobalExceptionHandler`, et le contrôleur convertit les entités en DTO avec le mapper.
