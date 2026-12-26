package ma.olivesmart.treetrackingservice.presentation.dto;

import java.util.List;
import java.util.UUID;

/** Table 29 leaves the POST body undefined; Change Analysis ignores it. Tracking results are returned for traceability. */
public record IngestResponse(UUID acquisitionId, List<Item> observations) {
    public record Item(UUID observationId, String treeId, UUID snapshotId, boolean newTree,
                       Double distanceMeters, Double crownIou, Double matchingScore) {
    }
}
