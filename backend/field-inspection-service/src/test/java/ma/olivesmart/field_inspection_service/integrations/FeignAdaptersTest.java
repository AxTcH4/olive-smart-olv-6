package ma.olivesmart.field_inspection_service.integrations;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import ma.olivesmart.field_inspection_service.exceptions.UpstreamUnavailableException;
import ma.olivesmart.field_inspection_service.integrations.clients.*;
import feign.FeignException;
import feign.Request;
import feign.RequestTemplate;
import feign.RetryableException;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.junit.jupiter.api.Test;

class FeignAdaptersTest {

    /** Default thresholds (min 5 calls): none of these single-call tests can open a circuit. */
    private static io.github.resilience4j.circuitbreaker.CircuitBreakerRegistry registry() {
        return new ma.olivesmart.field_inspection_service.config.ResilienceConfig().circuitBreakerRegistry(
                new ma.olivesmart.field_inspection_service.config.ResilienceProperties(
                        new ma.olivesmart.field_inspection_service.config.ResilienceProperties.Instance(10, 5, 50f, java.time.Duration.ofSeconds(10), 3),
                        new ma.olivesmart.field_inspection_service.config.ResilienceProperties.Instance(10, 5, 50f, java.time.Duration.ofSeconds(10), 3)));
    }

    private static final UUID TREE = UUID.randomUUID();

    private static Request request() {
        return Request.create(Request.HttpMethod.GET, "http://x/internal", Map.of(), null, StandardCharsets.UTF_8, new RequestTemplate());
    }

    private static feign.Response response(int status) {
        return feign.Response.builder().status(status).request(request()).headers(Map.of()).build();
    }

    private final TreeTrackingFeignApi treeApi = mock(TreeTrackingFeignApi.class);
    private final FeignTreeTrackingClient tree = new FeignTreeTrackingClient(treeApi, registry());

    @Test void history200MeansRecognised() {
        when(treeApi.history(any())).thenReturn(response(200));
        assertThat(tree.exists(TREE)).isTrue();
    }

    @Test void history404MeansNotFound() {
        when(treeApi.history(any())).thenThrow(new FeignException.NotFound("nf", request(), null, Map.of()));
        assertThat(tree.exists(TREE)).isFalse();
    }

    @Test void history5xxIsUpstreamNotNotFound() {
        when(treeApi.history(any())).thenThrow(new FeignException.InternalServerError("boom", request(), null, Map.of()));
        assertThatThrownBy(() -> tree.exists(TREE)).isInstanceOf(UpstreamUnavailableException.class);
    }

    @Test void historyTimeoutAndConnectionFailureAreUpstream() {
        when(treeApi.history(any())).thenThrow(new RetryableException(-1, "Read timed out", Request.HttpMethod.GET,
                new java.net.SocketTimeoutException("t"), (Long) null, request()));
        assertThatThrownBy(() -> tree.exists(TREE)).isInstanceOf(UpstreamUnavailableException.class);
        org.mockito.Mockito.reset(treeApi);
        when(treeApi.history(any())).thenThrow(new IllegalStateException("No instances available for TREE-TRACKING-SERVICE"));
        assertThatThrownBy(() -> tree.exists(TREE)).isInstanceOf(UpstreamUnavailableException.class);
    }

    @Test void historyUnexpectedNon2xxResponseIsUpstream() {
        when(treeApi.history(any())).thenReturn(response(302));
        assertThatThrownBy(() -> tree.exists(TREE)).isInstanceOf(UpstreamUnavailableException.class);
    }

    private final RiskCandidatesFeignApi riskApi = mock(RiskCandidatesFeignApi.class);
    private final FeignRiskCandidatesClient risk = new FeignRiskCandidatesClient(riskApi, registry());

    @Test void candidatesPassThrough() {
        RiskCandidate c = new RiskCandidate(TREE, UUID.randomUUID());
        when(riskApi.candidates()).thenReturn(List.of(c));
        assertThat(risk.listCandidates()).containsExactly(c);
    }

    @Test void candidatesNullBecomesEmptyList() {
        when(riskApi.candidates()).thenReturn(null);
        assertThat(risk.listCandidates()).isEmpty();
    }

    @Test void candidateMissingFieldIsContractMismatch() {
        when(riskApi.candidates()).thenReturn(List.of(new RiskCandidate(TREE, null)));
        assertThatThrownBy(risk::listCandidates).isInstanceOf(UpstreamUnavailableException.class).hasMessageContaining("assumed contract");
    }

    @Test void candidatesFailureIsUpstream() {
        when(riskApi.candidates()).thenThrow(new FeignException.ServiceUnavailable("down", request(), null, Map.of()));
        assertThatThrownBy(risk::listCandidates).isInstanceOf(UpstreamUnavailableException.class);
    }
}
