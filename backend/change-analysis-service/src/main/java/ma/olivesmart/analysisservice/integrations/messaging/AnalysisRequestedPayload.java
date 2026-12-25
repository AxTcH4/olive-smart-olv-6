package ma.olivesmart.analysisservice.integrations.messaging;

import java.time.LocalDate;
import java.util.UUID;

/** Données minimales de l'événement AnalysisRequested (rapport, tableau 27). */
public record AnalysisRequestedPayload(UUID jobId, UUID parcelId, LocalDate dateFrom, LocalDate dateTo) {
}
