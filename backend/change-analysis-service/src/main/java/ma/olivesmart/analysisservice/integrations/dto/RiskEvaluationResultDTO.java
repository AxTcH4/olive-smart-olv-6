package ma.olivesmart.analysisservice.integrations.dto;

import java.util.UUID;

public record RiskEvaluationResultDTO(UUID analysisJobId, int evaluatedCount, int inspectionCandidateCount) {
}
