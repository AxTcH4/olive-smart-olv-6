package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.time.Instant;
import java.util.UUID;

/** TreeSnapshot fourni par tree-tracking-service (rapport, figure 9). */
public record SnapshotDTO(UUID id, UUID treeId, UUID acquisitionId, UUID observationId, Instant createdAt) {
}
