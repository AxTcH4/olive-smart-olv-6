package ma.olivesmart.treetrackingservice;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import ma.olivesmart.treetrackingservice.application.service.TreeMatchingService;
import ma.olivesmart.treetrackingservice.application.service.TreeQueryService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.micrometer.metrics.test.autoconfigure.AutoConfigureMetrics;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

/**
 * Checks the Actuator exposure configured in application.yaml. The database, JPA and Eureka
 * are switched off so the test needs no MySQL; the web layer and metrics registry are real.
 */
@SpringBootTest(properties = {
        "spring.autoconfigure.exclude="
                + "org.springframework.boot.jdbc.autoconfigure.DataSourceAutoConfiguration,"
                + "org.springframework.boot.hibernate.autoconfigure.HibernateJpaAutoConfiguration,"
                + "org.springframework.boot.data.jpa.autoconfigure.DataJpaRepositoriesAutoConfiguration",
        "eureka.client.enabled=false",
        "spring.cloud.discovery.enabled=false"
})
@AutoConfigureMockMvc
@AutoConfigureMetrics
class PrometheusEndpointTest {

    @Autowired MockMvc mvc;
    // the only bean that needs the (excluded) JPA repositories
    @MockitoBean TreeMatchingService service;
    @MockitoBean TreeQueryService queries;

    @Test
    void prometheusEndpointExposesJvmMetrics() throws Exception {
        String body = mvc.perform(get("/actuator/prometheus")).andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        assertThat(body).contains("jvm_memory_used_bytes");
    }

    @Test
    void healthIsStillExposed() throws Exception {
        mvc.perform(get("/actuator/health")).andExpect(status().isOk());
    }
}
