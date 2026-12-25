package ma.olivesmart.field_inspection_service.dtos;

import ma.olivesmart.field_inspection_service.domains.TreeCondition;
import java.time.Instant;
import java.util.UUID;

public record ReferenceLabelResponse(UUID inspectionId, UUID treeId, UUID riskAnalysisId,
                                     TreeCondition confirmedCondition, Instant inspectedAt) {}
