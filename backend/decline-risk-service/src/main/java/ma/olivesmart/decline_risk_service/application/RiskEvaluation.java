package ma.olivesmart.decline_risk_service.application;

import ma.olivesmart.decline_risk_service.domain.RiskAnalysis;
import ma.olivesmart.decline_risk_service.domain.RiskStatus;

import java.util.List;
import java.util.UUID;

/** Résultat de l'évaluation d'une analyse : arbres évalués et arbres ignorés avec leur raison. */
public record RiskEvaluation(UUID analysisJobId, List<RiskAnalysis> evaluated, List<SkippedTree> skipped) {

    public record SkippedTree(UUID treeId, String reason) {
    }

    public long inspectionCandidateCount() {
        return evaluated.stream()
                .filter(r -> r.getStatus() == RiskStatus.HIGH_RISK || r.getStatus() == RiskStatus.INSPECTION_REQUIRED)
                .count();
    }
}
