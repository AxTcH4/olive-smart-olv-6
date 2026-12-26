package ma.olivesmart.field_inspection_service.config;

import feign.FeignException;
import io.github.resilience4j.circuitbreaker.CircuitBreakerConfig;
import io.github.resilience4j.circuitbreaker.CircuitBreakerRegistry;
import io.github.resilience4j.micrometer.tagged.TaggedCircuitBreakerMetrics;
import io.micrometer.core.instrument.binder.MeterBinder;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * One independent circuit breaker per downstream dependency. They complement, and never replace, the Feign
 * connect and read timeouts. No retries are configured anywhere (retries amplify load on a failing dependency).
 */
@Configuration
@EnableConfigurationProperties(ResilienceProperties.class)
public class ResilienceConfig {

    public static final String TREE_TRACKING = "treeTracking";
    public static final String DECLINE_RISK = "declineRisk";

    @Bean
    public CircuitBreakerRegistry circuitBreakerRegistry(ResilienceProperties props) {
        CircuitBreakerRegistry registry = CircuitBreakerRegistry.ofDefaults();
        // Tree Tracking answers 404 for an unknown tree: a valid business answer, not a failure of the dependency.
        registry.circuitBreaker(TREE_TRACKING, config(props.treeTracking())
                .ignoreExceptions(FeignException.NotFound.class).build());
        registry.circuitBreaker(DECLINE_RISK, config(props.declineRisk()).build());
        return registry; // both instances are created eagerly so their metrics exist from startup
    }

    @Bean
    MeterBinder circuitBreakerMetrics(CircuitBreakerRegistry registry) {
        return TaggedCircuitBreakerMetrics.ofCircuitBreakerRegistry(registry);
    }

    private static CircuitBreakerConfig.Builder config(ResilienceProperties.Instance p) {
        return CircuitBreakerConfig.custom()
                .slidingWindowType(CircuitBreakerConfig.SlidingWindowType.COUNT_BASED)
                .slidingWindowSize(p.slidingWindowSize())
                .minimumNumberOfCalls(p.minimumNumberOfCalls())
                .failureRateThreshold(p.failureRateThreshold())
                .waitDurationInOpenState(p.waitDurationInOpenState())
                .permittedNumberOfCallsInHalfOpenState(p.permittedCallsInHalfOpenState())
                // Reflect OPEN -> HALF_OPEN in the exported state metric without waiting for the next call.
                .automaticTransitionFromOpenToHalfOpenEnabled(true);
    }
}
