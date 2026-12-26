package ma.olivesmart.field_inspection_service.dtos;

import ma.olivesmart.field_inspection_service.domains.TreeCondition;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

public record InspectionResponse(UUID id, UUID missionId, UUID treeId, UUID riskAnalysisId, UUID inspectorId,
                                 TreeCondition confirmedCondition, String notes, Instant inspectedAt,
                                 List<PhotoResponse> photos) {}
