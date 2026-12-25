package ma.olivesmart.analysisservice.integrations.messaging;

import java.time.Instant;
import java.util.UUID;

/**
 * Contrat commun d'événement (rapport, section 4.3.4). Le type d'événement sert aussi de clé de routage.
 * correlationId = identifiant du job d'analyse, pour suivre un traitement d'un service à l'autre.
 */
public record IntegrationEvent<T>(
        UUID eventId,
        String eventType,
        Instant occurredAt,
        String producer,
        UUID correlationId,
        T payload
) {
    public static final String PRODUCER = "change-analysis-service";
    public static final String ANALYSIS_REQUESTED = "AnalysisRequested";

    public static <T> IntegrationEvent<T> of(String eventType, UUID correlationId, T payload) {
        return new IntegrationEvent<>(UUID.randomUUID(), eventType, Instant.now(), PRODUCER, correlationId, payload);
    }
}
