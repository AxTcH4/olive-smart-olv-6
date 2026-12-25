package ma.olivesmart.decline_risk_service.dtos;

import ma.olivesmart.decline_risk_service.domains.RiskStatus;

import java.time.Instant;
import java.util.UUID;

/** Arbre à inspecter, lu par field-inspection-service. */
public record InspectionCandidateDTO(
        UUID treeId,
        UUID parcelId,
        UUID riskAnalysisId,
        Double declineScore,
        RiskStatus status,
        Double representativeLatitude,
        Double representativeLongitude,
        Instant evaluatedAt
) {
}
