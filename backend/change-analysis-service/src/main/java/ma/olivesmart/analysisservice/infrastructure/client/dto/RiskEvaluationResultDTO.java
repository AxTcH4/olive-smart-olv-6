package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.util.UUID;

public record RiskEvaluationResultDTO(UUID analysisJobId, int evaluatedCount, int inspectionCandidateCount) {
}
