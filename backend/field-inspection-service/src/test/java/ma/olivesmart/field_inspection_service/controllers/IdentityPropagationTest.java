package ma.olivesmart.field_inspection_service.controllers;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import java.util.UUID;
import ma.olivesmart.field_inspection_service.config.SecurityConfig;
import ma.olivesmart.field_inspection_service.domains.MissionStatus;
import ma.olivesmart.field_inspection_service.dtos.MissionResponse;
import ma.olivesmart.field_inspection_service.exceptions.GlobalExceptionHandler;
import ma.olivesmart.field_inspection_service.services.InspectionService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.RequestPostProcessor;

/** Security ON: the JWT subject must be a UUID and is passed to the service as createdBy / inspectorId. */
@WebMvcTest(InspectionController.class)
@Import({SecurityConfig.class, GlobalExceptionHandler.class})
class IdentityPropagationTest {

    private static final String MISSION = "{\"title\":\"Block A\"}";
    private static final String INSPECTION = "{\"treeId\":\"" + UUID.randomUUID() + "\",\"confirmedCondition\":\"SAIN\"}";

    @Autowired MockMvc mvc;
    @MockitoBean InspectionService service;
    @MockitoBean JwtDecoder jwtDecoder;

    private static RequestPostProcessor subject(String sub) { return jwt().jwt(j -> j.subject(sub)); }

    @Test void uuidSubjectIsPassedAsCreatedByAndInspectorId() throws Exception {
        UUID user = UUID.randomUUID();
        when(service.createMission(any(), eq(user))).thenReturn(
                new MissionResponse(UUID.randomUUID(), "Block A", MissionStatus.PLANNED, null, user));
        mvc.perform(post("/api/inspection-missions").with(subject(user.toString()))
                        .contentType(MediaType.APPLICATION_JSON).content(MISSION))
                .andExpect(status().isCreated()).andExpect(jsonPath("$.createdBy").value(user.toString()));
        mvc.perform(post("/api/inspections").with(subject(user.toString()))
                .contentType(MediaType.APPLICATION_JSON).content(INSPECTION));
        verify(service).createMission(any(), eq(user));
        verify(service).createInspection(any(), eq(user));
    }

    @Test void uppercaseUuidSubjectIsAccepted() throws Exception {
        UUID user = UUID.randomUUID();
        mvc.perform(post("/api/inspections").with(subject(user.toString().toUpperCase()))
                .contentType(MediaType.APPLICATION_JSON).content(INSPECTION));
        verify(service).createInspection(any(), eq(user));
    }

    @Test void numericSubjectIsRejectedNotConvertedAndNothingIsSaved() throws Exception {
        for (String path : List.of("/api/inspection-missions", "/api/inspections")) {
            mvc.perform(post(path).with(subject("42")).contentType(MediaType.APPLICATION_JSON)
                            .content(path.endsWith("missions") ? MISSION : INSPECTION))
                    .andExpect(status().isUnauthorized())
                    .andExpect(jsonPath("$.success").value(false))
                    .andExpect(jsonPath("$.error.code").value("INVALID_IDENTITY"));
        }
        verify(service, never()).createMission(any(), any());
        verify(service, never()).createInspection(any(), any());
    }

    @Test void nonCanonicalUuidShapesAreRejected() throws Exception {
        for (String sub : List.of("1-1-1-1-1", "not-a-uuid", " ", "{" + UUID.randomUUID() + "}")) {
            mvc.perform(post("/api/inspections").with(subject(sub))
                            .contentType(MediaType.APPLICATION_JSON).content(INSPECTION))
                    .andExpect(status().isUnauthorized()).andExpect(jsonPath("$.error.code").value("INVALID_IDENTITY"));
        }
        verify(service, never()).createInspection(any(), any());
    }

    @Test void tokenWithoutSubjectIsRejected() throws Exception {
        mvc.perform(post("/api/inspections").with(jwt().jwt(j -> j.claims(c -> c.remove("sub"))))
                        .contentType(MediaType.APPLICATION_JSON).content(INSPECTION))
                .andExpect(status().isUnauthorized()).andExpect(jsonPath("$.error.code").value("INVALID_IDENTITY"));
        verify(service, never()).createInspection(any(), any());
    }

    @Test void readsDoNotNeedAUuidIdentity() throws Exception {
        when(service.getCandidates()).thenReturn(List.of());
        mvc.perform(get("/api/inspections/candidates").with(subject("42"))).andExpect(status().isOk());
    }
}
