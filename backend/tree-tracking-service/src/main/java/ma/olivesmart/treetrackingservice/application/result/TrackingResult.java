package ma.olivesmart.treetrackingservice.application.result;

import java.util.List;

public record TrackingResult(Long acquisitionId, List<MatchResult> matches) {
}