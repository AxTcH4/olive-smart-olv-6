package ma.olivesmart.decline_risk_service.mappers;

import ma.olivesmart.decline_risk_service.dtos.ChangeIndicatorDTO;
import ma.olivesmart.decline_risk_service.dtos.InspectionCandidateDTO;
import ma.olivesmart.decline_risk_service.dtos.RiskAssessmentDTO;
import ma.olivesmart.decline_risk_service.dtos.RiskAssessmentResponse;
import ma.olivesmart.decline_risk_service.dtos.RiskEvaluationResultDTO;
import ma.olivesmart.decline_risk_service.dtos.SkippedTreeDTO;
import ma.olivesmart.decline_risk_service.domains.RiskAssessmentCommand;
import ma.olivesmart.decline_risk_service.domains.RiskEvaluation;
import ma.olivesmart.decline_risk_service.domains.ChangeIndicators;
import ma.olivesmart.decline_risk_service.entities.RiskAnalysis;
import ma.olivesmart.decline_risk_service.entities.RiskChronologyEntry;
import org.springframework.stereotype.Component;

/** Conversion entre les DTO de l'API et les objets du domaine. */
@Component
public class RiskMapper {

    public RiskAssessmentCommand toCommand(RiskAssessmentDTO request) {
        return new RiskAssessmentCommand(request.analysisJobId(), request.parcelId(), request.analysisDate(),
                request.indicators().stream().map(this::toDomain).toList());
    }

    private ChangeIndicators toDomain(ChangeIndicatorDTO dto) {
        return new ChangeIndicators(dto.treeId(), dto.changeScore(), dto.crownAreaVariation(), dto.vegetationVariation(),
                dto.isReliable(), dto.qualityStatus());
    }

    public RiskEvaluationResultDTO toResult(RiskEvaluation evaluation) {
        return new RiskEvaluationResultDTO(evaluation.analysisJobId(), evaluation.evaluated().size(),
                (int) evaluation.inspectionCandidateCount(),
                evaluation.evaluated().stream().map(this::toResponse).toList(),
                evaluation.skipped().stream().map(s -> new SkippedTreeDTO(s.treeId(), s.reason())).toList());
    }

    public RiskAssessmentResponse toResponse(RiskAnalysis analysis) {
        return new RiskAssessmentResponse(analysis.getTreeId(), analysis.getDeclineScore(),
                analysis.getStatus(), analysis.getEvaluatedAt());
    }

    public RiskAssessmentResponse toResponse(RiskChronologyEntry entry) {
        return new RiskAssessmentResponse(entry.getRiskAnalysis().getTreeId(), entry.getDeclineScore(),
                entry.getStatus(), entry.getRecordedAt());
    }

    public InspectionCandidateDTO toCandidate(RiskAnalysis analysis) {
        return new InspectionCandidateDTO(analysis.getTreeId(), analysis.getParcelId(), analysis.getId(),
                analysis.getDeclineScore(), analysis.getStatus(), analysis.getRepresentativeLatitude(),
                analysis.getRepresentativeLongitude(), analysis.getEvaluatedAt());
    }
}
