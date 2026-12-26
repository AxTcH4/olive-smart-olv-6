package ma.olivesmart.field_inspection_service.integrations.clients;

import io.github.resilience4j.circuitbreaker.CallNotPermittedException;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreakerRegistry;
import java.util.List;
import ma.olivesmart.field_inspection_service.config.ResilienceConfig;
import ma.olivesmart.field_inspection_service.exceptions.UpstreamUnavailableException;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidate;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidatesClient;
import org.springframework.stereotype.Component;

@Component
public class FeignRiskCandidatesClient implements RiskCandidatesClient {

    private final RiskCandidatesFeignApi api;
    private final CircuitBreaker breaker;

    public FeignRiskCandidatesClient(RiskCandidatesFeignApi api, CircuitBreakerRegistry registry) {
        this.api = api;
        this.breaker = registry.circuitBreaker(ResilienceConfig.DECLINE_RISK);
    }

    @Override
    public List<RiskCandidate> listCandidates() {
        List<RiskCandidate> result;
        try {
            result = breaker.executeSupplier(api::candidates);
        } catch (CallNotPermittedException e) {
            throw new UpstreamUnavailableException("Decline Risk circuit breaker is open", e);
        } catch (RuntimeException e) {
            throw new UpstreamUnavailableException("Decline Risk is unavailable", e);
        }
        // A schema mismatch is a contract problem, not an availability problem, so it is checked outside the breaker.
        if (result == null) return List.of();
        for (RiskCandidate c : result) {
            if (c == null || c.treeId() == null || c.riskAnalysisId() == null) {
                throw new UpstreamUnavailableException(
                        "Decline Risk candidate does not match the assumed contract (treeId, riskAnalysisId)", null);
            }
        }
        return List.copyOf(result);
    }
}
