package ma.olivesmart.treetrackingservice.presentation.dto;

import java.time.Instant;
import java.util.UUID;

/** Shape read by Change Analysis (SnapshotDTO). */
public record ParcelSnapshotResponse(UUID id, UUID treeId, UUID acquisitionId, UUID observationId, Instant createdAt) {
}
