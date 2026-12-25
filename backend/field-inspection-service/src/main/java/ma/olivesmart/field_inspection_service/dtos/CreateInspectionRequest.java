package ma.olivesmart.field_inspection_service.dtos;

import ma.olivesmart.field_inspection_service.domains.TreeCondition;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import java.util.List;
import java.util.UUID;

/** U3 (approved): missionId and riskAnalysisId are optional. */
public record CreateInspectionRequest(
        UUID missionId,
        @NotNull UUID treeId,
        UUID riskAnalysisId,
        @NotNull TreeCondition confirmedCondition,
        String notes,
        @Valid List<PhotoRequest> photos) {}
