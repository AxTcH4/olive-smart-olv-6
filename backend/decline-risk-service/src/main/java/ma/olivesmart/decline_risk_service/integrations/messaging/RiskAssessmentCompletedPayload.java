package ma.olivesmart.decline_risk_service.integrations.messaging;

import ma.olivesmart.decline_risk_service.domains.RiskStatus;

import java.util.List;
import java.util.UUID;

/**
 * Données de RiskAssessmentCompleted (rapport, tableau 27) : analyse évaluée et liste des arbres candidats
 * à l'inspection, avec le riskAnalysisId attendu par Field Inspection.
 */
public record RiskAssessmentCompletedPayload(
        UUID analysisJobId,
        UUID parcelId,
        int evaluatedCount,
        List<Candidate> inspectionCandidates
) {
    public record Candidate(UUID treeId, UUID riskAnalysisId, Double declineScore, RiskStatus status) {
    }
}
