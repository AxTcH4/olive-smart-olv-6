package ma.olivesmart.field_inspection_service.integrations;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import ma.olivesmart.field_inspection_service.exceptions.UpstreamUnavailableException;
import ma.olivesmart.field_inspection_service.integrations.clients.FeignRiskCandidatesClient;
import ma.olivesmart.field_inspection_service.integrations.clients.RiskCandidatesFeignApi;
import io.github.resilience4j.circuitbreaker.CircuitBreakerRegistry;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.http.converter.autoconfigure.HttpMessageConvertersAutoConfiguration;
import org.springframework.boot.jackson.autoconfigure.JacksonAutoConfiguration;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.cloud.openfeign.EnableFeignClients;
import org.springframework.cloud.openfeign.FeignAutoConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

/**
 * Real HTTP + real Feign + Spring Boot's Jackson mapper against a JDK HttpServer returning Decline Risk's actual
 * producer JSON shape. No database, no security, no mocks.
 */
@SpringBootTest(classes = RiskCandidatesHttpFeignTest.Slice.class)
class RiskCandidatesHttpFeignTest {

    private static final UUID TREE = UUID.randomUUID();
    private static final UUID ANALYSIS = UUID.randomUUID();
    private static final AtomicInteger STATUS = new AtomicInteger(200);
    private static final AtomicReference<String> BODY = new AtomicReference<>();
    private static final AtomicReference<String> PATH = new AtomicReference<>();
    private static HttpServer server;

    @Configuration
    @Import({JacksonAutoConfiguration.class, HttpMessageConvertersAutoConfiguration.class, FeignAutoConfiguration.class})
    @EnableFeignClients(clients = RiskCandidatesFeignApi.class)
    static class Slice {
        @Bean CircuitBreakerRegistry circuitBreakerRegistry() { return CircuitBreakerRegistry.ofDefaults(); }
        @Bean FeignRiskCandidatesClient feignRiskCandidatesClient(RiskCandidatesFeignApi api, CircuitBreakerRegistry r) {
            return new FeignRiskCandidatesClient(api, r);
        }
    }

    @Autowired RiskCandidatesFeignApi api;
    @Autowired FeignRiskCandidatesClient client;

    @BeforeAll static void start() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", ex -> {
            PATH.set(ex.getRequestURI().toString());
            byte[] out = BODY.get().getBytes(StandardCharsets.UTF_8);
            ex.getResponseHeaders().add("Content-Type", "application/json");
            ex.sendResponseHeaders(STATUS.get(), out.length);
            ex.getResponseBody().write(out);
            ex.close();
        });
        server.start();
    }

    @AfterAll static void stop() { server.stop(0); }

    @DynamicPropertySource static void props(DynamicPropertyRegistry r) throws Exception {
        if (server == null) start();
        r.add("olivesmart.clients.decline-risk.url", () -> "http://127.0.0.1:" + server.getAddress().getPort());
        r.add("spring.main.web-application-type", () -> "none");
    }

    private static String candidateJson(String tree, String analysis) {
        return "{\"treeId\":" + tree + ",\"parcelId\":\"" + UUID.randomUUID() + "\",\"riskAnalysisId\":" + analysis
                + ",\"declineScore\":0.87,\"status\":\"HIGH_RISK\",\"representativeLatitude\":31.63,"
                + "\"representativeLongitude\":-8.0,\"evaluatedAt\":\"2026-12-01T10:15:30.123456Z\",\"futureField\":1}";
    }

    private static void respond(int status, String body) { STATUS.set(status); BODY.set(body); }

    private static String envelope(String data) {
        return "{\"success\":true,\"message\":\"OK\",\"data\":" + data + ",\"timestamp\":\"2026-12-01T10:15:31Z\",\"error\":null}";
    }

    @Test void unwrapsEnvelopeAndIgnoresProducerOnlyFields() {
        respond(200, envelope("[" + candidateJson("\"" + TREE + "\"", "\"" + ANALYSIS + "\"") + "]"));
        assertThat(client.listCandidates()).containsExactly(new RiskCandidate(TREE, ANALYSIS));
        assertThat(PATH.get()).isEqualTo("/internal/inspection-candidates");
    }

    @Test void emptyDataIsEmptyList() {
        respond(200, envelope("[]"));
        assertThat(client.listCandidates()).isEmpty();
    }

    @Test void nullOrMissingDataIsEmptyList() {
        respond(200, envelope("null"));
        assertThat(client.listCandidates()).isEmpty();
        respond(200, "{\"success\":true,\"message\":\"OK\"}");
        assertThat(client.listCandidates()).isEmpty();
    }

    @Test void feignApiDecodesEnvelopeDirectly() {
        respond(200, envelope("[" + candidateJson("\"" + TREE + "\"", "\"" + ANALYSIS + "\"") + "]"));
        assertThat(api.candidatesEnvelope().success()).isTrue();
        assertThat(api.candidates()).containsExactly(new RiskCandidate(TREE, ANALYSIS));
    }

    @Test void serverErrorMapsToUpstreamUnavailable() {
        respond(503, "{\"success\":false,\"message\":\"down\",\"data\":null,\"error\":{\"code\":\"X\"}}");
        assertThatThrownBy(() -> client.listCandidates()).isInstanceOf(UpstreamUnavailableException.class);
    }

    @Test void candidateMissingRiskAnalysisIdIsContractError() {
        respond(200, envelope("[" + candidateJson("\"" + TREE + "\"", "null") + "]"));
        assertThatThrownBy(() -> client.listCandidates())
                .isInstanceOf(UpstreamUnavailableException.class)
                .hasMessageContaining("contract");
    }

    @Test void bareArrayIsNoLongerAccepted() {
        respond(200, "[" + candidateJson("\"" + TREE + "\"", "\"" + ANALYSIS + "\"") + "]");
        assertThatThrownBy(() -> client.listCandidates()).isInstanceOf(UpstreamUnavailableException.class);
    }
}
