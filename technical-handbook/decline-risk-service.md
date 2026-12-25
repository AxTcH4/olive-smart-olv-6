# Decline Risk Service

## 1. Purpose
Transformer les indicateurs de changement d'une analyse en score de dépérissement et en niveau de risque par arbre,
garder l'historique des évaluations et fournir la liste priorisée des arbres à inspecter sur le terrain.

## 2. Fundamental Concepts
- **Score de dépérissement** : nombre entre 0 et 1 calculé à partir des indicateurs ; ce n'est pas une probabilité.
- **Statuts** : `LOW_RISK`, `MODERATE_RISK`, `HIGH_RISK`, `INSPECTION_REQUIRED`. Un statut de risque n'est pas un
  diagnostic : l'état réel (SAIN, STRESSE, MORT) est confirmé par l'inspecteur.
- **Règle de persistance** : une alerte isolée ne suffit pas à déclencher une inspection, sauf si elle est très forte.
- **Chronologie** : chaque évaluation est ajoutée à l'historique de l'arbre et n'est jamais modifiée.
- **Idempotence** : un même `analysisJobId` n'est compté qu'une fois par arbre.

## 3. Technologies
| Technologie | Pourquoi |
|---|---|
| Spring Boot 4.2, Spring Data JPA, MySQL | Service métier et historique |
| `@ConfigurationProperties` | Seuils, poids, persistance et saison configurables sans recompiler |
| OpenFeign + Eureka | Lecture des arbres dans tree-tracking-service |
| RabbitMQ (Spring AMQP) | Publication de `RiskAssessmentCompleted` pour field-inspection-service |
| Spring Security (resource server JWT) | Protection des endpoints du service, en plus de la gateway (sections 2.5 et 5.1) |
| Micrometer, Prometheus, OpenTelemetry | Métriques, traces vers Tempo, logs reliés aux traces (section J) |

## 4. Architecture
```
controllers/   RiskAssessmentController
services/      RiskAssessmentService, RiskRuleEngine
repositories/  repositories JPA
entities/      RiskAnalysis, RiskChronologyEntry
domains/       RiskStatus, ChangeIndicators, RiskAssessmentCommand, RiskEvaluation
dtos/, mappers/, exceptions/, config/ (RiskRuleProperties, SecurityConfig)
integrations/  TreeTrackingClient, stub/, messaging/, security/ (jeton de service)
```
Même organisation que field-inspection-service, d'après la section 6.1 du rapport.

## 5. Workflow
1. change-analysis-service envoie `POST /internal/risk-assessments` avec les indicateurs de l'analyse.
2. Pour chaque arbre : indicateur non fiable -> ignoré ; job déjà compté -> ignoré.
3. Lecture de l'arbre dans tree-tracking-service (parcelle, position) ; arbre inconnu -> 404, arbre d'une autre
   parcelle -> 409 (rapport, UC-04). Dans ces cas, rien n'est enregistré.
4. `RiskRuleEngine` : score = moyenne pondérée des signaux de perte × coefficient saisonnier, puis classement par seuils
   et règle de persistance.
5. Mise à jour du risque courant de l'arbre et ajout d'une entrée de chronologie.
6. Après le commit, publication de `RiskAssessmentCompleted` (RabbitMQ) avec les arbres candidats et leur
   `riskAnalysisId`.
7. field-inspection-service lit `GET /internal/inspection-candidates` (INSPECTION_REQUIRED d'abord, puis par score).

## 6. Inputs and Outputs
| Endpoint | Entrée | Sortie |
|---|---|---|
| `POST /internal/risk-assessments` | `{analysisJobId, parcelId, analysisDate, indicators[]}` | 201 + arbres évalués et ignorés |
| `GET /api/trees/{treeId}/risk-assessments` | | historique `{treeId, declineScore, status, evaluatedAt}[]` |
| `GET /api/parcels/{parcelId}/risk-assessments` | | risque courant de chaque arbre |
| `GET /internal/inspection-candidates?parcelId=&limit=` | | `ApiResponse` : candidats dans `data`, avec position |

Tous les endpoints demandent un jeton ; `/internal/**` n'est appelé que par les autres services.

## 7. Implementation
- Seuils par défaut issus de la calibration du Siamese v2 : 0,5063 (modéré), 0,7185 (élevé), 0,9308 (alerte forte).
- `INSPECTION_REQUIRED` si risque élevé deux analyses de suite, ou score ≥ 0,9308.
- Poids de la surface de couronne et de la verdure à 0 tant qu'ils ne sont pas calibrés avec le terrain.
- Contrainte d'unicité (arbre, analyse) sur la chronologie, colonnes `updatable = false`.
- Sécurité : jetons HS256 de user-service validés avec `JWT_SECRET` ; jeton de service sur l'appel à tree-tracking-service.
- Observabilité : `/actuator/prometheus` (`olivesmart_risk_assessments_total{status}`, `olivesmart_risk_skipped_total{reason}`),
  traces OTLP, `[traceId-spanId]` dans les logs.

## 8. Technical Decisions
- **Valeurs tirées de l'étude du modèle** plutôt qu'inventées : le rapport demande des seuils configurables sans en fixer.
- **Un risque courant par arbre + une chronologie** : lecture rapide de l'état actuel, historique complet conservé.
- **Événement publié après le commit** : un consommateur ne reçoit jamais une évaluation annulée ; si RabbitMQ ne
  répond pas, l'évaluation reste valide et l'endpoint des candidats sert de solution de repli.
- **`ApiResponse` aussi sur `/internal/**`** : le rapport (section 5.1) l'impose pour tous les contrats ; les
  clients lisent `data`.
- **`/actuator/prometheus` ouvert** comme `health`, lu sur le réseau interne, jamais routé par la gateway.
- **Indicateurs non fiables ignorés** : on ne donne pas de statut quand le modèle lui-même signale que l'image est inutilisable.

## 9. Limitations
- Les poids et les coefficients saisonniers devront être recalibrés avec les inspections terrain (données de référence).
- Pas encore de règle par rôle : tout jeton valide est accepté.
- La règle de persistance suppose des analyses régulières ; deux analyses éloignées dans le temps comptent comme consécutives.

## 10. Defense Questions
- *Pourquoi ne pas mettre directement HIGH_RISK en inspection ?* Une alerte isolée peut venir d'une ombre ou d'un
  décalage d'image ; la persistance réduit les fausses alertes.
- *D'où viennent les seuils ?* De la calibration du modèle sur la Validation OQDS, pas du Test.
- *Que se passe-t-il si Tree Tracking ne répond pas ?* 503, rien n'est enregistré, change-analysis marque le job en échec.
- *Pourquoi l'historique est-il immuable ?* Traçabilité : on doit pouvoir expliquer chaque décision d'inspection.
- *Pourquoi protéger `/internal/**` s'il n'est pas exposé ?* Le rapport (section 2.5.3) refuse que la sécurité repose
  seulement sur la gateway : un appel interne doit lui aussi présenter un jeton (utilisateur ou service).
- *Que mesure-t-on ?* Le nombre d'arbres par niveau de risque, et les arbres ignorés par raison. Une hausse soudaine
  de HIGH_RISK se voit dans Grafana.
