package ma.olivesmart.field_inspection_service.integrations;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.awaitility.Awaitility.await;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import feign.FeignException;
import feign.Request;
import feign.RequestTemplate;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreaker.State;
import io.github.resilience4j.circuitbreaker.CircuitBreakerRegistry;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import ma.olivesmart.field_inspection_service.config.ResilienceConfig;
import ma.olivesmart.field_inspection_service.config.ResilienceProperties;
import ma.olivesmart.field_inspection_service.config.ResilienceProperties.Instance;
import ma.olivesmart.field_inspection_service.exceptions.UpstreamUnavailableException;
import ma.olivesmart.field_inspection_service.integrations.clients.FeignRiskCandidatesClient;
import ma.olivesmart.field_inspection_service.integrations.clients.FeignTreeTrackingClient;
import ma.olivesmart.field_inspection_service.integrations.clients.RiskCandidatesFeignApi;
import ma.olivesmart.field_inspection_service.integrations.clients.TreeTrackingFeignApi;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/**
 * State machine behaviour with real Resilience4j and stubbed Feign APIs. Small windows and a short open
 * duration keep it fast; the production defaults live in application.properties.
 */
class CircuitBreakerBehaviourTest {

    private static final UUID TREE = UUID.randomUUID();
    // 4 calls fill the window; 50% failures or more opens it; 300 ms open; 2 probes when HALF_OPEN.
    private static final Instance FAST = new Instance(4, 4, 50f, Duration.ofMillis(300), 2);

    private final TreeTrackingFeignApi treeApi = mock(TreeTrackingFeignApi.class);
    private final RiskCandidatesFeignApi riskApi = mock(RiskCandidatesFeignApi.class);
    private CircuitBreakerRegistry registry;
    private FeignTreeTrackingClient tree;
    private FeignRiskCandidatesClient risk;

    @BeforeEach
    void setUp() {
        registry = new ResilienceConfig().circuitBreakerRegistry(new ResilienceProperties(FAST, FAST));
        tree = new FeignTreeTrackingClient(treeApi, registry);
        risk = new FeignRiskCandidatesClient(riskApi, registry);
    }

    private static Request request() {
        return Request.create(Request.HttpMethod.GET, "http://x/internal", Map.of(), null, StandardCharsets.UTF_8, new RequestTemplate());
    }

    private static feign.Response ok() {
        return feign.Response.builder().status(200).request(request()).headers(Map.of()).build();
    }

    private static FeignException down() {
        return new FeignException.ServiceUnavailable("down", request(), null, Map.of());
    }

    private CircuitBreaker treeBreaker() { return registry.circuitBreaker(ResilienceConfig.TREE_TRACKING); }
    private CircuitBreaker riskBreaker() { return registry.circuitBreaker(ResilienceConfig.DECLINE_RISK); }

    private void openTree() {
        when(treeApi.history(any())).thenThrow(down());
        for (int i = 0; i < 4; i++) assertThatThrownBy(() -> tree.exists(TREE)).isInstanceOf(UpstreamUnavailableException.class);
    }

    private void openRisk() {
        when(riskApi.candidates()).thenThrow(down());
        for (int i = 0; i < 4; i++) assertThatThrownBy(risk::listCandidates).isInstanceOf(UpstreamUnavailableException.class);
    }

    /**
     * For the independence tests: OPEN lasts a minute, so no breaker can reach HALF_OPEN by itself while a test is
     * running. A test moves a breaker to HALF_OPEN explicitly, which keeps these tests free of timing dependence.
     */
    private void useLongOpenWait() {
        Instance held = new Instance(4, 4, 50f, Duration.ofMinutes(1), 2);
        registry = new ResilienceConfig().circuitBreakerRegistry(new ResilienceProperties(held, held));
        tree = new FeignTreeTrackingClient(treeApi, registry);
        risk = new FeignRiskCandidatesClient(riskApi, registry);
    }

    @Test void startsClosedAndStaysClosedOnSuccess() {
        when(treeApi.history(any())).thenAnswer(i -> ok());
        for (int i = 0; i < 10; i++) assertThat(tree.exists(TREE)).isTrue();
        assertThat(treeBreaker().getState()).isEqualTo(State.CLOSED);
    }

    @Test void repeatedFailuresOpenTheCircuitAndStopCallingTheDependency() {
        openTree();
        assertThat(treeBreaker().getState()).isEqualTo(State.OPEN);
        verify(treeApi, times(4)).history(any());

        // While OPEN the dependency is not called and the caller still gets the same truthful failure type.
        for (int i = 0; i < 5; i++) assertThatThrownBy(() -> tree.exists(TREE)).isInstanceOf(UpstreamUnavailableException.class);
        verify(treeApi, times(4)).history(any());
    }

    @Test void opensToHalfOpenAfterTheWaitDuration() {
        openTree();
        await().atMost(Duration.ofSeconds(3)).untilAsserted(() ->
                assertThat(treeBreaker().getState()).isEqualTo(State.HALF_OPEN));
    }

    @Test void recoversToClosedWhenProbesSucceed() {
        openTree();
        await().atMost(Duration.ofSeconds(3)).until(() -> treeBreaker().getState() == State.HALF_OPEN);
        org.mockito.Mockito.reset(treeApi);
        when(treeApi.history(any())).thenAnswer(i -> ok());
        assertThat(tree.exists(TREE)).isTrue();
        assertThat(tree.exists(TREE)).isTrue();
        assertThat(treeBreaker().getState()).isEqualTo(State.CLOSED);
    }

    @Test void failedProbesReopenTheCircuit() {
        java.util.List<String> transitions = new java.util.concurrent.CopyOnWriteArrayList<>();
        treeBreaker().getEventPublisher().onStateTransition(e -> transitions.add(e.getStateTransition().name()));
        openTree();
        await().atMost(Duration.ofSeconds(3)).until(() -> treeBreaker().getState() == State.HALF_OPEN);
        assertThatThrownBy(() -> tree.exists(TREE)).isInstanceOf(UpstreamUnavailableException.class);
        assertThatThrownBy(() -> tree.exists(TREE)).isInstanceOf(UpstreamUnavailableException.class);
        assertThat(transitions).containsSubsequence("CLOSED_TO_OPEN", "OPEN_TO_HALF_OPEN", "HALF_OPEN_TO_OPEN");
    }

    @Test void notFoundIsABusinessAnswerAndNeverOpensTheCircuit() {
        when(treeApi.history(any())).thenThrow(new FeignException.NotFound("nf", request(), null, Map.of()));
        for (int i = 0; i < 20; i++) assertThat(tree.exists(TREE)).isFalse();
        assertThat(treeBreaker().getState()).isEqualTo(State.CLOSED);
        verify(treeApi, times(20)).history(any());
    }

    @Test void theTwoDependenciesAreIndependent() {
        useLongOpenWait();
        openTree();
        when(riskApi.candidates()).thenReturn(List.of());
        assertThat(risk.listCandidates()).isEmpty();
        assertThat(riskBreaker().getState()).isEqualTo(State.CLOSED);

        when(riskApi.candidates()).thenThrow(down());
        for (int i = 0; i < 4; i++) assertThatThrownBy(risk::listCandidates).isInstanceOf(UpstreamUnavailableException.class);
        assertThat(riskBreaker().getState()).isEqualTo(State.OPEN);
        // 1 success + 3 failures filled the 4-call window (75% failures) and opened it, so the 4th failing call was
        // rejected without reaching the dependency.
        verify(riskApi, times(4)).candidates();
        assertThatThrownBy(risk::listCandidates).isInstanceOf(UpstreamUnavailableException.class);
        verify(riskApi, times(4)).candidates(); // still not called while OPEN

        // Decline Risk opening did not touch Tree Tracking: still OPEN, and still rejecting without calling its dependency.
        assertThat(treeBreaker().getState()).isEqualTo(State.OPEN);
        assertThatThrownBy(() -> tree.exists(TREE)).isInstanceOf(UpstreamUnavailableException.class);
        verify(treeApi, times(4)).history(any());

        // Recovery of Decline Risk does not depend on Tree Tracking's circuit.
        riskBreaker().transitionToHalfOpenState();
        org.mockito.Mockito.reset(riskApi);
        when(riskApi.candidates()).thenReturn(List.of());
        risk.listCandidates();
        risk.listCandidates();
        assertThat(riskBreaker().getState()).isEqualTo(State.CLOSED);
        assertThat(treeBreaker().getState()).isEqualTo(State.OPEN); // and Decline Risk closing did not touch it either
    }

    @Test void treeTrackingStaysUsableWhileDeclineRiskIsOpen() {
        useLongOpenWait();
        openRisk();
        assertThat(riskBreaker().getState()).isEqualTo(State.OPEN);
        verify(riskApi, times(4)).candidates();

        // The open Decline Risk circuit rejects without calling its dependency.
        for (int i = 0; i < 3; i++) assertThatThrownBy(risk::listCandidates).isInstanceOf(UpstreamUnavailableException.class);
        verify(riskApi, times(4)).candidates();

        // Tree Tracking is unaffected: its dependency is called and answers, and its circuit stays CLOSED.
        when(treeApi.history(any())).thenAnswer(i -> ok());
        for (int i = 0; i < 3; i++) assertThat(tree.exists(TREE)).isTrue();
        verify(treeApi, times(3)).history(any());
        assertThat(treeBreaker().getState()).isEqualTo(State.CLOSED);

        // Decline Risk recovers on its own through HALF_OPEN; Tree Tracking keeps its state.
        riskBreaker().transitionToHalfOpenState();
        assertThat(treeBreaker().getState()).isEqualTo(State.CLOSED);
        org.mockito.Mockito.reset(riskApi);
        when(riskApi.candidates()).thenReturn(List.of());
        risk.listCandidates();
        risk.listCandidates();
        assertThat(riskBreaker().getState()).isEqualTo(State.CLOSED);
        assertThat(treeBreaker().getState()).isEqualTo(State.CLOSED);
    }

    @Test void eachBreakerRecoversThroughHalfOpenWithoutAffectingTheOther() {
        useLongOpenWait();
        openTree();
        openRisk();
        assertThat(treeBreaker().getState()).isEqualTo(State.OPEN);
        assertThat(riskBreaker().getState()).isEqualTo(State.OPEN);

        // Tree Tracking recovers first; Decline Risk stays OPEN and still does not call its dependency.
        treeBreaker().transitionToHalfOpenState();
        assertThat(riskBreaker().getState()).isEqualTo(State.OPEN);
        org.mockito.Mockito.reset(treeApi);
        when(treeApi.history(any())).thenAnswer(i -> ok());
        assertThat(tree.exists(TREE)).isTrue();
        assertThat(tree.exists(TREE)).isTrue();
        assertThat(treeBreaker().getState()).isEqualTo(State.CLOSED);
        assertThat(riskBreaker().getState()).isEqualTo(State.OPEN);
        assertThatThrownBy(risk::listCandidates).isInstanceOf(UpstreamUnavailableException.class);
        verify(riskApi, times(4)).candidates();

        // Decline Risk then recovers on its own; Tree Tracking is still CLOSED and usable.
        riskBreaker().transitionToHalfOpenState();
        assertThat(treeBreaker().getState()).isEqualTo(State.CLOSED);
        org.mockito.Mockito.reset(riskApi);
        when(riskApi.candidates()).thenReturn(List.of());
        risk.listCandidates();
        risk.listCandidates();
        assertThat(riskBreaker().getState()).isEqualTo(State.CLOSED);
        assertThat(treeBreaker().getState()).isEqualTo(State.CLOSED);
        assertThat(tree.exists(TREE)).isTrue();
    }

    @Test void contractMismatchIsNotCountedAsAnAvailabilityFailure() {
        when(riskApi.candidates()).thenReturn(List.of(new RiskCandidate(TREE, null)));
        for (int i = 0; i < 8; i++) assertThatThrownBy(risk::listCandidates).isInstanceOf(UpstreamUnavailableException.class);
        assertThat(riskBreaker().getState()).isEqualTo(State.CLOSED);
    }

    @Test void noFabricatedDataWhenOpen() {
        when(riskApi.candidates()).thenThrow(down());
        for (int i = 0; i < 4; i++) assertThatThrownBy(risk::listCandidates).isInstanceOf(UpstreamUnavailableException.class);
        // An open circuit must raise the failure, never return an empty or default list.
        assertThatThrownBy(risk::listCandidates).isInstanceOf(UpstreamUnavailableException.class).hasCauseInstanceOf(
                io.github.resilience4j.circuitbreaker.CallNotPermittedException.class);
    }
}
