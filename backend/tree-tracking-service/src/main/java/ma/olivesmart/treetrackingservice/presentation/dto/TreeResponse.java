package ma.olivesmart.treetrackingservice.presentation.dto;

import java.util.UUID;

/**
 * Shape read by Decline Risk (TreeDTO). Table 29 defines no body. representative coordinates are the centroid of the
 * tree's latest snapshot; status is null because the PDF defines no status values.
 */
public record TreeResponse(UUID id, UUID parcelId, Double representativeLatitude, Double representativeLongitude,
                           String status) {
}
