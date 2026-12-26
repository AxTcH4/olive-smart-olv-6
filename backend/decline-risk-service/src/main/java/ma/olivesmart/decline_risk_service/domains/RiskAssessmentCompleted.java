package ma.olivesmart.decline_risk_service.domains;

import java.util.UUID;

/** Fait métier interne : une évaluation a été enregistrée. Publié vers RabbitMQ après le commit. */
public record RiskAssessmentCompleted(UUID parcelId, RiskEvaluation evaluation) {
}
