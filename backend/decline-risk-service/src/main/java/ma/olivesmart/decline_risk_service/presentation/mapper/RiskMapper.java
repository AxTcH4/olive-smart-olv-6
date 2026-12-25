package ma.olivesmart.decline_risk_service.presentation.mapper;

import ma.olivesmart.decline_risk_service.application.RiskAssessmentCommand;
import ma.olivesmart.decline_risk_service.application.RiskEvaluation;
import ma.olivesmart.decline_risk_service.domain.ChangeIndicators;
import ma.olivesmart.decline_risk_service.domain.RiskAnalysis;
import ma.olivesmart.decline_risk_service.domain.RiskChronologyEntry;
import ma.olivesmart.decline_risk_service.presentation.dto.*;
import org.springframework.stereotype.Component;

/** Conversion entre les DTO de l'API et les objets du domaine. */
@Component
public class RiskMapper {

    public RiskAssessmentCommand toCommand(RiskAssessmentRequestDTO request) {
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

    public RiskAssessmentResponseDTO toResponse(RiskAnalysis analysis) {
        return new RiskAssessmentResponseDTO(analysis.getTreeId(), analysis.getDeclineScore(),
                analysis.getStatus(), analysis.getEvaluatedAt());
    }

    public RiskAssessmentResponseDTO toResponse(RiskChronologyEntry entry) {
        return new RiskAssessmentResponseDTO(entry.getRiskAnalysis().getTreeId(), entry.getDeclineScore(),
                entry.getStatus(), entry.getRecordedAt());
    }

    public InspectionCandidateDTO toCandidate(RiskAnalysis analysis) {
        return new InspectionCandidateDTO(analysis.getTreeId(), analysis.getParcelId(), analysis.getId(),
                analysis.getDeclineScore(), analysis.getStatus(), analysis.getRepresentativeLatitude(),
                analysis.getRepresentativeLongitude(), analysis.getEvaluatedAt());
    }
}
