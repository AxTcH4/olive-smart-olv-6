package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.util.List;
import java.util.UUID;

/** Corps de POST /change-detection/jobs : les snapshots de chaque arbre suivi. */
public record ChangeDetectionRequestDTO(UUID jobId, List<TreeSnapshots> trees) {

    public record TreeSnapshots(UUID treeId, List<SnapshotRef> snapshots) {
    }

    public record SnapshotRef(UUID acquisitionId, UUID observationId) {
    }
}
