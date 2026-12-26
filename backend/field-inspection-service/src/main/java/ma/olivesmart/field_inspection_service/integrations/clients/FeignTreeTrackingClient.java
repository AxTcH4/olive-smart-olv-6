package ma.olivesmart.field_inspection_service.integrations.clients;

import feign.FeignException;
import io.github.resilience4j.circuitbreaker.CallNotPermittedException;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreakerRegistry;
import java.util.UUID;
import ma.olivesmart.field_inspection_service.config.ResilienceConfig;
import ma.olivesmart.field_inspection_service.exceptions.UpstreamUnavailableException;
import ma.olivesmart.field_inspection_service.integrations.TreeTrackingClient;
import org.springframework.stereotype.Component;

@Component
public class FeignTreeTrackingClient implements TreeTrackingClient {

    private final TreeTrackingFeignApi api;
    private final CircuitBreaker breaker;

    public FeignTreeTrackingClient(TreeTrackingFeignApi api, CircuitBreakerRegistry registry) {
        this.api = api;
        this.breaker = registry.circuitBreaker(ResilienceConfig.TREE_TRACKING);
    }

    @Override
    public boolean exists(UUID treeId) {
        try {
            return breaker.executeSupplier(() -> remoteExists(treeId));
        } catch (FeignException.NotFound e) { // a business answer; the breaker ignores it
            return false;
        } catch (CallNotPermittedException e) {
            // Fail fast and truthfully: the dependency is not called and no data is invented.
            throw new UpstreamUnavailableException("Tree Tracking circuit breaker is open", e);
        } catch (UpstreamUnavailableException e) {
            throw e;
        } catch (RuntimeException e) { // other statuses, timeouts, connection failures, no instance in discovery
            throw new UpstreamUnavailableException("Tree Tracking is unavailable", e);
        }
    }

    private boolean remoteExists(UUID treeId) {
        try (feign.Response response = api.history(treeId)) {
            if (response.status() >= 200 && response.status() < 300) return true;
            // The Feign API returns a feign.Response, so a 404 is not thrown as FeignException.NotFound:
            // it is Tree Tracking's business answer "unknown tree" (Table 29), not an upstream failure.
            if (response.status() == 404) return false;
            throw new UpstreamUnavailableException("Tree Tracking returned status " + response.status(), null);
        }
    }
}
