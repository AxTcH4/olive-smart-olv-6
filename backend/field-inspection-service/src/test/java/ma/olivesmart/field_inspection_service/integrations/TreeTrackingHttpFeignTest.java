package ma.olivesmart.field_inspection_service.integrations;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.sun.net.httpserver.HttpServer;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreakerRegistry;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import ma.olivesmart.field_inspection_service.config.ResilienceConfig;
import ma.olivesmart.field_inspection_service.exceptions.UpstreamUnavailableException;
import ma.olivesmart.field_inspection_service.integrations.clients.FeignTreeTrackingClient;
import ma.olivesmart.field_inspection_service.integrations.clients.TreeTrackingFeignApi;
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
 * Real HTTP + real Feign against a JDK HttpServer that answers like Tree Tracking's
 * GET /internal/trees/{id}/history (200 empty body, 404 with its TREE_NOT_FOUND error body).
 * Existing adapter tests mock the Feign exception; the real client returns a feign.Response for a 404.
 */
@SpringBootTest(classes = TreeTrackingHttpFeignTest.Slice.class)
class TreeTrackingHttpFeignTest {

    private static final UUID TREE = UUID.randomUUID();
    private static final AtomicInteger STATUS = new AtomicInteger(200);
    private static final AtomicReference<String> BODY = new AtomicReference<>("");
    private static final AtomicReference<String> PATH = new AtomicReference<>();
    private static HttpServer server;

    @Configuration
    @Import({JacksonAutoConfiguration.class, HttpMessageConvertersAutoConfiguration.class, FeignAutoConfiguration.class})
    @EnableFeignClients(clients = TreeTrackingFeignApi.class)
    static class Slice {
        @Bean CircuitBreakerRegistry circuitBreakerRegistry() { return CircuitBreakerRegistry.ofDefaults(); }
        @Bean FeignTreeTrackingClient feignTreeTrackingClient(TreeTrackingFeignApi api, CircuitBreakerRegistry r) {
            return new FeignTreeTrackingClient(api, r);
        }
    }

    @Autowired FeignTreeTrackingClient client;
    @Autowired CircuitBreakerRegistry registry;

    @BeforeAll static void start() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", ex -> {
            PATH.set(ex.getRequestURI().toString());
            byte[] out = BODY.get().getBytes(StandardCharsets.UTF_8);
            ex.getResponseHeaders().add("Content-Type", "application/json");
            ex.sendResponseHeaders(STATUS.get(), out.length == 0 ? -1 : out.length);
            if (out.length > 0) ex.getResponseBody().write(out);
            ex.close();
        });
        server.start();
    }

    @AfterAll static void stop() { server.stop(0); }

    @DynamicPropertySource static void props(DynamicPropertyRegistry r) throws Exception {
        if (server == null) start();
        r.add("olivesmart.clients.tree-tracking.url", () -> "http://127.0.0.1:" + server.getAddress().getPort());
        r.add("spring.main.web-application-type", () -> "none");
    }

    private static void respond(int status, String body) { STATUS.set(status); BODY.set(body); }

    private static final String NOT_FOUND_BODY = "{\"data\":null,\"error\":{\"code\":\"TREE_NOT_FOUND\","
            + "\"message\":\"Tree not found\"},\"message\":\"Tree not found\",\"success\":false}";

    @Test void status200MeansTheTreeExists() {
        respond(200, "");
        assertThat(client.exists(TREE)).isTrue();
        assertThat(PATH.get()).isEqualTo("/internal/trees/" + TREE + "/history");
    }

    @Test void status404MeansTheTreeDoesNotExistAndIsNotAnUpstreamFailure() {
        respond(404, NOT_FOUND_BODY);
        assertThat(client.exists(TREE)).isFalse();
    }

    @Test void repeated404sNeverOpenTheCircuitBreaker() {
        respond(404, NOT_FOUND_BODY);
        for (int i = 0; i < 40; i++) assertThat(client.exists(UUID.randomUUID())).isFalse();
        assertThat(registry.circuitBreaker(ResilienceConfig.TREE_TRACKING).getState())
                .isEqualTo(CircuitBreaker.State.CLOSED);
        respond(200, "");
        assertThat(client.exists(TREE)).isTrue();
    }

    @Test void serverErrorsStayUpstreamUnavailable() {
        respond(500, "{}");
        assertThatThrownBy(() -> client.exists(UUID.randomUUID())).isInstanceOf(UpstreamUnavailableException.class);
        respond(503, "{}");
        assertThatThrownBy(() -> client.exists(UUID.randomUUID())).isInstanceOf(UpstreamUnavailableException.class);
    }

    @Test void clientErrorsOtherThan404StayUpstreamUnavailable() {
        respond(400, "{}");
        assertThatThrownBy(() -> client.exists(UUID.randomUUID())).isInstanceOf(UpstreamUnavailableException.class);
    }
}
