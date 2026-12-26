package ma.olivesmart.field_inspection_service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import io.github.resilience4j.circuitbreaker.CircuitBreaker.State;
import io.github.resilience4j.circuitbreaker.CircuitBreakerRegistry;
import ma.olivesmart.field_inspection_service.config.ResilienceConfig;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.micrometer.metrics.test.autoconfigure.AutoConfigureMetrics;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;

/**
 * Full context with the REAL Feign clients pointed at a closed port (see application-test.properties), the real
 * circuit breakers, security enabled, and metrics export on. Nothing about the dependencies is mocked.
 */
@SpringBootTest(properties = {
        "olivesmart.resilience.circuit-breaker.decline-risk.sliding-window-size=2",
        "olivesmart.resilience.circuit-breaker.decline-risk.minimum-number-of-calls=2",
        "olivesmart.resilience.circuit-breaker.decline-risk.wait-duration-in-open-state=60s"})
@AutoConfigureMockMvc
@AutoConfigureMetrics
@ActiveProfiles("test")
class ResilienceIntegrationTest {

    @Autowired MockMvc mvc;
    @Autowired CircuitBreakerRegistry registry;

    @Test void upstreamFailureKeepsThe503ContractBeforeAndAfterTheCircuitOpens() throws Exception {
        for (int i = 0; i < 4; i++) {
            mvc.perform(get("/api/inspections/candidates").with(jwt()))
                    .andExpect(status().isServiceUnavailable())
                    .andExpect(jsonPath("$.success").value(false))
                    .andExpect(jsonPath("$.error.code").value("UPSTREAM_UNAVAILABLE"));
        }
        assertThat(registry.circuitBreaker(ResilienceConfig.DECLINE_RISK).getState()).isEqualTo(State.OPEN);
        // Independent: nothing called Tree Tracking, so its circuit is untouched.
        assertThat(registry.circuitBreaker(ResilienceConfig.TREE_TRACKING).getState()).isEqualTo(State.CLOSED);
    }

    @Test void prometheusEndpointRequiresAuthenticationWhenSecurityIsOn() throws Exception {
        mvc.perform(get("/actuator/prometheus")).andExpect(status().isUnauthorized());
    }

    @Test void healthStaysPublic() throws Exception {
        mvc.perform(get("/actuator/health")).andExpect(status().isOk());
    }

    @Test void authenticatedPrometheusScrapeExportsHttpJvmAndCircuitBreakerMetrics() throws Exception {
        mvc.perform(get("/api/inspections/candidates").with(jwt())); // generate one HTTP sample
        String body = mvc.perform(get("/actuator/prometheus").with(jwt())).andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        // Metric names below were read from this service's real /actuator/prometheus output, not assumed.
        assertThat(body).contains("http_server_requests_seconds_count{")
                .contains("jvm_memory_used_bytes{")
                .contains("resilience4j_circuitbreaker_state{name=\"treeTracking\"")
                .contains("resilience4j_circuitbreaker_state{name=\"declineRisk\"")
                .contains("resilience4j_circuitbreaker_not_permitted_calls_total{");
    }
}
