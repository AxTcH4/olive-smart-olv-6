package ma.olivesmart.field_inspection_service.mappers;

import ma.olivesmart.field_inspection_service.dtos.*;
import ma.olivesmart.field_inspection_service.entities.InspectionMission;
import ma.olivesmart.field_inspection_service.entities.InspectionPhoto;
import ma.olivesmart.field_inspection_service.entities.TreeInspection;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidate;
import java.util.List;
import org.springframework.stereotype.Component;

@Component
public class InspectionMapper {

    public MissionResponse toResponse(InspectionMission m) {
        return new MissionResponse(m.getId(), m.getTitle(), m.getStatus(), m.getPlannedAt(), m.getCreatedBy());
    }

    public InspectionResponse toResponse(TreeInspection i) {
        List<PhotoResponse> photos = i.getPhotos().stream().map(this::toResponse).toList();
        return new InspectionResponse(i.getId(), i.getMission() == null ? null : i.getMission().getId(), i.getTreeId(),
                i.getRiskAnalysisId(), i.getInspectorId(), i.getConfirmedCondition(), i.getNotes(), i.getInspectedAt(), photos);
    }

    public PhotoResponse toResponse(InspectionPhoto p) {
        return new PhotoResponse(p.getId(), p.getStorageReference(), p.getCapturedAt());
    }

    public CandidateResponse toResponse(RiskCandidate c) {
        return new CandidateResponse(c.treeId(), c.riskAnalysisId());
    }

    public ReferenceLabelResponse toLabel(TreeInspection i) {
        return new ReferenceLabelResponse(i.getId(), i.getTreeId(), i.getRiskAnalysisId(), i.getConfirmedCondition(), i.getInspectedAt());
    }
}
