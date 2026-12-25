package ma.olivesmart.decline_risk_service.integrations.messaging;

import java.time.Instant;
import java.util.UUID;

/**
 * Contrat commun d'événement (rapport, section 4.3.4). Le type d'événement sert aussi de clé de routage.
 * correlationId = identifiant du job d'analyse.
 */
public record IntegrationEvent<T>(
        UUID eventId,
        String eventType,
        Instant occurredAt,
        String producer,
        UUID correlationId,
        T payload
) {
    public static final String PRODUCER = "decline-risk-service";
    public static final String RISK_ASSESSMENT_COMPLETED = "RiskAssessmentCompleted";

    public static <T> IntegrationEvent<T> of(String eventType, UUID correlationId, T payload) {
        return new IntegrationEvent<>(UUID.randomUUID(), eventType, Instant.now(), PRODUCER, correlationId, payload);
    }
}
