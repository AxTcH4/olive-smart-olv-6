package ma.olivesmart.field_inspection_service.controllers;

import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import ma.olivesmart.field_inspection_service.config.SecurityConfig;
import ma.olivesmart.field_inspection_service.services.InspectionService;
import ma.olivesmart.field_inspection_service.exceptions.GlobalExceptionHandler;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

/**
 * Authentication only, with MOCK tokens (jwt() post-processor, mocked decoder). No real issuer is involved,
 * so this proves the 401 gate shape, not integration with a real identity provider. 403 is not exercised: unspecified.
 */
@WebMvcTest(InspectionController.class)
@org.springframework.test.context.ActiveProfiles("test")
@Import({SecurityConfig.class, GlobalExceptionHandler.class})
@TestPropertySource(properties = "olivesmart.security.enabled=true")
class SecurityBehaviourTest {

    @Autowired MockMvc mvc;
    @MockitoBean InspectionService service;
    @MockitoBean JwtDecoder jwtDecoder;

    @Test void noTokenIs401InApiResponseFormat() throws Exception {
        mvc.perform(get("/api/inspections/candidates")).andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.success").value(false)).andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));
    }

    @Test void invalidBearerTokenIs401() throws Exception {
        when(jwtDecoder.decode("garbage")).thenThrow(new org.springframework.security.oauth2.jwt.BadJwtException("bad"));
        mvc.perform(get("/api/inspections/candidates").header("Authorization", "Bearer garbage"))
                .andExpect(status().isUnauthorized());
    }

    @Test void mockAuthenticatedTokenPasses() throws Exception {
        when(service.getCandidates()).thenReturn(List.of());
        mvc.perform(get("/api/inspections/candidates").with(jwt())).andExpect(status().isOk());
    }
}
