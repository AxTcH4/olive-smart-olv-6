package ma.olivesmart.decline_risk_service.presentation.dto;

import java.util.UUID;

public record SkippedTreeDTO(UUID treeId, String reason) {
}
