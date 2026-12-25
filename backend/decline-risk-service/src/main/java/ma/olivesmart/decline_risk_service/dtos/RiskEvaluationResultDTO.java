package ma.olivesmart.decline_risk_service.dtos;

import java.util.List;
import java.util.UUID;

/** Résultat renvoyé à change-analysis-service après l'évaluation d'une analyse. */
public record RiskEvaluationResultDTO(
        UUID analysisJobId,
        int evaluatedCount,
        int inspectionCandidateCount,
        List<RiskAssessmentResponse> assessments,
        List<SkippedTreeDTO> skipped
) {
}
