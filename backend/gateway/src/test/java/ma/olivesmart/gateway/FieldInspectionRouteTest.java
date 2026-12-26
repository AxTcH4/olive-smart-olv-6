package ma.olivesmart.gateway;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.cloud.gateway.handler.RoutePredicateHandlerMapping;
import org.springframework.cloud.gateway.route.Route;
import org.springframework.cloud.gateway.support.ServerWebExchangeUtils;
import org.springframework.http.HttpMethod;
import org.springframework.mock.http.server.reactive.MockServerHttpRequest;
import org.springframework.mock.web.server.MockServerWebExchange;

/**
 * Route selection through the Gateway's own RoutePredicateHandlerMapping, the component that picks the route
 * for each request. No downstream service, Eureka or network is involved, so this proves which route the
 * Gateway selects, not that a running Gateway reaches a running Field Inspection Service.
 */
@SpringBootTest(properties = {"eureka.client.enabled=false", "spring.cloud.discovery.enabled=false"})
class FieldInspectionRouteTest {

    private static final String FIELD_INSPECTION = "field-inspection-service";

    @Autowired RoutePredicateHandlerMapping handlerMapping;

    /** The route id the Gateway selects for the request, or null when no route matches. */
    private String selectedRouteId(HttpMethod method, String path) {
        MockServerWebExchange exchange = MockServerWebExchange.from(MockServerHttpRequest.method(method, path).build());
        handlerMapping.getHandler(exchange).block();
        Route route = exchange.getAttribute(ServerWebExchangeUtils.GATEWAY_ROUTE_ATTR);
        return route == null ? null : route.getId();
    }

    private Route selectedRoute(HttpMethod method, String path) {
        MockServerWebExchange exchange = MockServerWebExchange.from(MockServerHttpRequest.method(method, path).build());
        handlerMapping.getHandler(exchange).block();
        return exchange.getAttribute(ServerWebExchangeUtils.GATEWAY_ROUTE_ATTR);
    }

    /** The six endpoints of Table 32 (Catalogue REST, Field Inspection Service). */
    @ParameterizedTest(name = "{0} {1} -> field-inspection-service")
    @CsvSource({
            "GET,  /api/inspections/candidates",
            "POST, /api/inspection-missions",
            "GET,  /api/inspection-missions/3f2c1a",
            "POST, /api/inspections",
            "GET,  /api/trees/abc/inspections",
            "GET,  /api/reference-data/inspections"})
    void everyTable32EndpointIsRoutedToFieldInspection(String method, String path) {
        assertThat(selectedRouteId(HttpMethod.valueOf(method), path)).isEqualTo(FIELD_INSPECTION);
    }

    @Test
    void routeTargetsTheEurekaServiceNameWithExplicitPriority() {
        Route route = selectedRoute(HttpMethod.GET, "/api/inspections/candidates");
        assertThat(route.getUri()).isEqualTo(URI.create("lb://FIELD-INSPECTION-SERVICE"));
        // The route also sits first in the YAML list, so selection alone cannot tell position from priority.
        // Pinning the order keeps precedence independent of list position if routes are reordered later.
        assertThat(route.getOrder()).isEqualTo(-10);
    }

    /** /api/trees/** (Tree Tracking) also matches this path; the Field Inspection route must be the one selected. */
    @Test
    void treeInspectionHistoryIsSelectedOverTheBroaderTreesRoute() {
        assertThat(selectedRouteId(HttpMethod.GET, "/api/trees/abc/inspections")).isEqualTo(FIELD_INSPECTION);
    }

    @ParameterizedTest(name = "{0} -> {1}")
    @CsvSource({
            "/api/trees/abc,                  tree-tracking-service",
            "/api/trees/abc/snapshots,        tree-tracking-service",
            "/api/trees/abc/inspections/x,    tree-tracking-service",
            "/api/tracking/match,             tree-tracking-service",
            "/api/users/1,                    user-service",
            "/api/parcels/p1,                 user-service",
            "/api/trees/abc/risk-assessments, decline-risk-service",
            "/api/parcels/p1/risk-assessments, decline-risk-service",
            "/api/tree-changes/x,             change-analysis-service"})
    void otherPathsStayOnTheirExistingRoutes(String path, String expectedRouteId) {
        assertThat(selectedRouteId(HttpMethod.GET, path)).isEqualTo(expectedRouteId);
    }

    @Test
    void unrelatedPathsMatchNoRoute() {
        assertThat(selectedRouteId(HttpMethod.GET, "/api/unknown")).isNull();
    }
}
