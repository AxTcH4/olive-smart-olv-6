package ma.olivesmart.field_inspection_service.integrations.clients;

import java.util.List;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidate;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;

/** Decline Risk internal endpoint; it answers with an ApiResponse envelope whose {@code data} is the candidate list. */
@FeignClient(name = "DECLINE-RISK-SERVICE", contextId = "declineRisk", url = "${olivesmart.clients.decline-risk.url:}")
public interface RiskCandidatesFeignApi {

    @GetMapping("/internal/inspection-candidates")
    CandidatesEnvelope candidatesEnvelope();

    /** Unwraps the envelope; a missing envelope or null {@code data} yields null (treated as empty by the caller). */
    default List<RiskCandidate> candidates() {
        CandidatesEnvelope envelope = candidatesEnvelope();
        return envelope == null ? null : envelope.data();
    }
}
