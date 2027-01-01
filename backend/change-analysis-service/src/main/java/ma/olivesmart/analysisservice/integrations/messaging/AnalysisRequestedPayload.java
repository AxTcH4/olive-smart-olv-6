package ma.olivesmart.analysisservice.integrations.messaging;

import java.time.LocalDate;
import java.util.Map;
import java.util.UUID;

/**
 * Données de l'événement AnalysisRequested (rapport, tableau 27). La géométrie, lue avec le jeton de l'utilisateur
 * à la création, voyage avec l'événement : le consommateur n'a plus à relire la parcelle sans identité d'utilisateur.
 * Elle peut manquer (anciens messages) ; la parcelle est alors relue dans user-service.
 */
public record AnalysisRequestedPayload(UUID jobId, UUID parcelId, LocalDate dateFrom, LocalDate dateTo,
                                       Map<String, Object> parcelGeometry) {

    public AnalysisRequestedPayload(UUID jobId, UUID parcelId, LocalDate dateFrom, LocalDate dateTo) {
        this(jobId, parcelId, dateFrom, dateTo, null);
    }
}
