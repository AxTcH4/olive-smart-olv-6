package ma.olivesmart.field_inspection_service.controllers;

import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.time.Instant;
import java.util.List;
import java.util.UUID;
import ma.olivesmart.field_inspection_service.config.JwtDecoderConfig;
import ma.olivesmart.field_inspection_service.config.JwtDecoderConfigTest;
import ma.olivesmart.field_inspection_service.config.SecurityConfig;
import ma.olivesmart.field_inspection_service.exceptions.GlobalExceptionHandler;
import ma.olivesmart.field_inspection_service.services.InspectionService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

/**
 * Real HS256 decoder (not a mock) behind the unchanged security filter chain, fed with tokens built the way
 * User Service builds them. Authentication only: the access rules are those of SecurityConfig, untouched.
 */
@WebMvcTest(InspectionController.class)
@Import({SecurityConfig.class, JwtDecoderConfig.class, GlobalExceptionHandler.class})
@TestPropertySource(properties = "olivesmart.security.enabled=true")
class JwtSecurityIntegrationTest {

    static final String SECRET = "i-" + UUID.randomUUID() + UUID.randomUUID();
    static final String OTHER_SECRET = "x-" + UUID.randomUUID() + UUID.randomUUID();

    @DynamicPropertySource
    static void secret(DynamicPropertyRegistry registry) {
        registry.add("olivesmart.security.jwt-secret", () -> SECRET);
    }

    @Autowired MockMvc mvc;
    @MockitoBean InspectionService service;

    private static String token(String secret, long issuedOffset, long expiresOffset) {
        Instant now = Instant.now();
        return JwtDecoderConfigTest.userServiceToken(
                secret, now.plusSeconds(issuedOffset), now.plusSeconds(expiresOffset), null);
    }

    @Test void validSharedSecretTokenIsAccepted() throws Exception {
        when(service.getCandidates()).thenReturn(List.of());
        mvc.perform(get("/api/inspections/candidates").header("Authorization", "Bearer " + token(SECRET, 0, 3600)))
                .andExpect(status().isOk());
    }

    @Test void tokenSignedWithAnotherSecretIs401() throws Exception {
        mvc.perform(get("/api/inspections/candidates").header("Authorization", "Bearer " + token(OTHER_SECRET, 0, 3600)))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.success").value(false)).andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));
    }

    @Test void expiredTokenIs401() throws Exception {
        mvc.perform(get("/api/inspections/candidates").header("Authorization", "Bearer " + token(SECRET, -900, -600)))
                .andExpect(status().isUnauthorized());
    }

    @Test void missingTokenIs401() throws Exception {
        mvc.perform(get("/api/inspections/candidates")).andExpect(status().isUnauthorized());
    }

    @Test void healthStaysPublic() throws Exception {
        // The permitted path list is unchanged: /actuator/health needs no token (404 here only because the
        // actuator endpoint is not part of this MVC slice; the point is that it is not 401).
        mvc.perform(get("/actuator/health")).andExpect(status().is(org.hamcrest.Matchers.not(401)));
    }
}
