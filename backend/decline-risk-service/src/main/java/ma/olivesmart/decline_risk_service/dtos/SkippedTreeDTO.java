package ma.olivesmart.decline_risk_service.dtos;

import java.util.UUID;

public record SkippedTreeDTO(UUID treeId, String reason) {
}
