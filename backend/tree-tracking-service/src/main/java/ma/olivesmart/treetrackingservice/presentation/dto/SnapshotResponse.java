package ma.olivesmart.treetrackingservice.presentation.dto;

import ma.olivesmart.treetrackingservice.domain.model.TreeSnapshot;

import java.time.LocalDate;

public record SnapshotResponse(Long snapshotId, String treeId, LocalDate acquisitionDate,
                               double centroidLongitude, double centroidLatitude, String crownWkt) {

    public static SnapshotResponse from(TreeSnapshot s) {
        return new SnapshotResponse(s.getId(), s.getTree().getTreeId(),
                s.getAcquisition().getAcquisitionDate(),
                s.getObservation().getCentroidLongitude(), s.getObservation().getCentroidLatitude(),
                s.getObservation().getCrownWkt());
    }
}