package ma.olivesmart.decline_risk_service.domains;


import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

/** Demande d'évaluation des indicateurs d'une analyse. */
public record RiskAssessmentCommand(
        UUID analysisJobId,
        UUID parcelId,
        LocalDate analysisDate,
        List<ChangeIndicators> indicators
) {
}
