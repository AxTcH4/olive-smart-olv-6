package ma.olivesmart.decline_risk_service.presentation.dto;

import ma.olivesmart.decline_risk_service.domain.RiskStatus;

import java.time.Instant;
import java.util.UUID;

/** RiskAssessmentResponse du rapport (section 5.3). */
public record RiskAssessmentResponseDTO(
        UUID treeId,
        Double declineScore,
        RiskStatus status,
        Instant evaluatedAt
) {
}
