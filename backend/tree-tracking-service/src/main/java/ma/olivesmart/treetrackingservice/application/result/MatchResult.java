package ma.olivesmart.treetrackingservice.application.result;

public record MatchResult(int observationIndex, String treeId, Long snapshotId, boolean newTree,
                          Double distanceMeters, Double crownIou, Double matchingScore) {
}