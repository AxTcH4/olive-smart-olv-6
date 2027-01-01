package ma.olivesmart.analysisservice;

import com.nimbusds.jose.jwk.source.ImmutableSecret;
import ma.olivesmart.analysisservice.integrations.security.ServiceTokenInterceptor;
import ma.olivesmart.analysisservice.integrations.security.ServiceTokenProvider;
import feign.RequestTemplate;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.micrometer.metrics.test.autoconfigure.AutoConfigureMetrics;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpHeaders;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;
import org.springframework.test.web.servlet.MockMvc;

import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Sécurité activée avec de vrais jetons HS256 (rapport, sections 2.5 et 5.1) et métriques Prometheus (section J).
 */
@SpringBootTest(properties = "olivesmart.security.enabled=true")
@AutoConfigureMockMvc
@AutoConfigureMetrics
class SecurityAndMetricsTest {

    private static final String SECRET = "test-only-secret-key-for-unit-tests-0123456789";

    private static final String PUBLIC_URL = "/api/tree-changes/jobs";
    private static final String INTERNAL_URL = "/internal/tree-changes/jobs/" + UUID.randomUUID() + "/complete";
    private static final int INTERNAL_EXPECTED_STATUS = 405;

    @Autowired
    private MockMvc mvc;
    @Autowired
    private ServiceTokenProvider serviceTokenProvider;
    @Autowired
    private JwtDecoder jwtDecoder;

    @Test
    void sans_jeton_401_au_format_ApiResponse() throws Exception {
        mvc.perform(get(PUBLIC_URL))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.success").value(false))
                .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));
    }

    @Test
    void jeton_utilisateur_de_user_service_accepte() throws Exception {
        mvc.perform(get(PUBLIC_URL).header(HttpHeaders.AUTHORIZATION, "Bearer " + token(SECRET, "42", "USER")))
                .andExpect(status().isOk());
    }

    @Test
    void jeton_signe_avec_un_autre_secret_refuse() throws Exception {
        mvc.perform(get(PUBLIC_URL).header(HttpHeaders.AUTHORIZATION,
                        "Bearer " + token("un-autre-secret-qui-n-est-pas-celui-de-l-equipe-0123", "42", "USER")))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void endpoint_interne_refuse_sans_jeton_et_accepte_le_jeton_de_service() throws Exception {
        mvc.perform(get(INTERNAL_URL)).andExpect(status().isUnauthorized());
        mvc.perform(get(INTERNAL_URL).header(HttpHeaders.AUTHORIZATION, "Bearer " + serviceTokenProvider.token()))
                .andExpect(status().is(INTERNAL_EXPECTED_STATUS));
    }

    @Test
    void le_jeton_de_service_est_ajoute_aux_appels_feign() {
        RequestTemplate template = new RequestTemplate();
        new ServiceTokenInterceptor(serviceTokenProvider).apply(template);

        String header = template.headers().get(HttpHeaders.AUTHORIZATION).iterator().next();
        Jwt decoded = jwtDecoder.decode(header.substring("Bearer ".length()));
        assertThat(decoded.getSubject()).isEqualTo("change-analysis-service");
        assertThat(decoded.getClaimAsStringList("roles")).containsExactly("SERVICE");
    }

    @Test
    void pendant_une_requete_le_jeton_de_l_utilisateur_est_relaye() {
        org.springframework.mock.web.MockHttpServletRequest request = new org.springframework.mock.web.MockHttpServletRequest();
        request.addHeader(HttpHeaders.AUTHORIZATION, "Bearer jeton-utilisateur");
        org.springframework.web.context.request.RequestContextHolder.setRequestAttributes(
                new org.springframework.web.context.request.ServletRequestAttributes(request));
        try {
            RequestTemplate template = new RequestTemplate();
            new ServiceTokenInterceptor(serviceTokenProvider).apply(template);
            assertThat(template.headers().get(HttpHeaders.AUTHORIZATION)).containsExactly("Bearer jeton-utilisateur");
        } finally {
            org.springframework.web.context.request.RequestContextHolder.resetRequestAttributes();
        }
    }

    @Test
    void sante_et_metriques_prometheus_ouvertes_sans_jeton() throws Exception {
        mvc.perform(get("/actuator/health")).andExpect(status().isOk());
        mvc.perform(get("/actuator/prometheus"))
                .andExpect(status().isOk())
                .andExpect(content().string(org.hamcrest.Matchers.containsString("jvm_memory_used_bytes")))
                .andExpect(content().string(org.hamcrest.Matchers.containsString("application=\"change-analysis-service\"")));
    }

    private static String token(String secret, String subject, String role) {
        SecretKeySpec key = new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256");
        Instant now = Instant.now();
        JwtClaimsSet claims = JwtClaimsSet.builder()
                .issuer("olivesmart-user-service")
                .subject(subject)
                .issuedAt(now)
                .expiresAt(now.plusSeconds(600))
                .claim("roles", List.of(role))
                .build();
        return new NimbusJwtEncoder(new ImmutableSecret<>(key))
                .encode(JwtEncoderParameters.from(JwsHeader.with(MacAlgorithm.HS256).build(), claims)).getTokenValue();
    }
}
