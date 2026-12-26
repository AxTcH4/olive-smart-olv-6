package ma.olivesmart.field_inspection_service.integrations;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import java.util.UUID;

/**
 * Subset of Decline Risk's {@code InspectionCandidateDTO} that Field Inspection consumes: {@code treeId} and
 * {@code riskAnalysisId}. The other producer fields (parcelId, declineScore, status, representativeLatitude,
 * representativeLongitude, evaluatedAt) are intentionally ignored; tree condition is never inferred from them.
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record RiskCandidate(UUID treeId, UUID riskAnalysisId) {}
