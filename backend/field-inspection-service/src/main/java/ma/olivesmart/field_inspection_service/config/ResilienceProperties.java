package ma.olivesmart.field_inspection_service.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Circuit breaker settings, one block per downstream dependency. The spec (section 2.6.3, p22) gives no
 * thresholds, so every default here is an engineering ASSUMPTION; see the service README for the reasoning.
 */
@ConfigurationProperties("olivesmart.resilience.circuit-breaker")
public record ResilienceProperties(@DefaultValue Instance treeTracking, @DefaultValue Instance declineRisk) {

    public record Instance(
            /** Number of most recent calls the failure rate is computed over (count-based window). */
            @DefaultValue("10") int slidingWindowSize,
            /** Calls needed before the failure rate is evaluated at all. */
            @DefaultValue("5") int minimumNumberOfCalls,
            /** Failure percentage at or above which the circuit opens. */
            @DefaultValue("50") float failureRateThreshold,
            /** How long the circuit stays OPEN before probing with HALF_OPEN calls. */
            @DefaultValue("10s") Duration waitDurationInOpenState,
            /** Probe calls allowed while HALF_OPEN. */
            @DefaultValue("3") int permittedCallsInHalfOpenState) {
    }
}
