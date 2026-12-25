package ma.olivesmart.field_inspection_service.integrations.clients;

import java.util.List;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidate;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;

/** Documented internal endpoint (Table 31, p45). Response schema is NOT documented: RiskCandidate is an assumption (U7). */
@FeignClient(name = "DECLINE-RISK-SERVICE", contextId = "declineRisk", url = "${olivesmart.clients.decline-risk.url:}")
public interface RiskCandidatesFeignApi {

    @GetMapping("/internal/inspection-candidates")
    List<RiskCandidate> candidates();
}
