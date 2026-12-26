package ma.olivesmart.field_inspection_service.integrations.clients;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import java.util.List;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidate;

/** Decline Risk's {@code ApiResponse<List<InspectionCandidateDTO>>} envelope; only {@code data} is consumed. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record CandidatesEnvelope(boolean success, String message, List<RiskCandidate> data) {}
