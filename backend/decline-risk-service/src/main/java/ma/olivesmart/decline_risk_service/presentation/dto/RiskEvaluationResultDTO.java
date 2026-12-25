package ma.olivesmart.decline_risk_service.presentation.dto;

import java.util.List;
import java.util.UUID;

/** Résultat renvoyé à change-analysis-service après l'évaluation d'une analyse. */
public record RiskEvaluationResultDTO(
        UUID analysisJobId,
        int evaluatedCount,
        int inspectionCandidateCount,
        List<RiskAssessmentResponseDTO> assessments,
        List<SkippedTreeDTO> skipped
) {
}
