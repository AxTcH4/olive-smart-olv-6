package ma.olivesmart.decline_risk_service.dtos;

import ma.olivesmart.decline_risk_service.domains.RiskStatus;

import java.time.Instant;
import java.util.UUID;

/** RiskAssessmentResponse du rapport (section 5.3). */
public record RiskAssessmentResponse(
        UUID treeId,
        Double declineScore,
        RiskStatus status,
        Instant evaluatedAt
) {
}
