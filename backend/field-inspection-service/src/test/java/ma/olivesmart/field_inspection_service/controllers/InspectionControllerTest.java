package ma.olivesmart.field_inspection_service.controllers;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import ma.olivesmart.field_inspection_service.config.SecurityConfig;
import ma.olivesmart.field_inspection_service.domains.*;
import ma.olivesmart.field_inspection_service.dtos.*;
import ma.olivesmart.field_inspection_service.exceptions.*;
import ma.olivesmart.field_inspection_service.services.InspectionService;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

/** Public API behaviour with security disabled (the "test"-style insecure flag); security is covered separately. */
@WebMvcTest(InspectionController.class)
@org.springframework.test.context.ActiveProfiles("test")
@Import({SecurityConfig.class, GlobalExceptionHandler.class})
@TestPropertySource(properties = "olivesmart.security.enabled=false")
class InspectionControllerTest {

    @Autowired MockMvc mvc;
    @MockitoBean InspectionService service;
    @MockitoBean JwtDecoder jwtDecoder;

    private static final UUID TREE = UUID.randomUUID();

    @Test void createMissionReturns201() throws Exception {
        UUID id = UUID.randomUUID();
        when(service.createMission(any(), any())).thenReturn(new MissionResponse(id, "A", MissionStatus.PLANNED, null, null));
        mvc.perform(post("/api/inspection-missions").contentType(MediaType.APPLICATION_JSON).content("{\"title\":\"A\"}"))
                .andExpect(status().isCreated()).andExpect(jsonPath("$.status").value("PLANNED"));
    }

    @Test void createMissionWithoutTitleIs400() throws Exception {
        mvc.perform(post("/api/inspection-missions").contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.success").value(false))
                .andExpect(jsonPath("$.error.code").value("VALIDATION_ERROR"));
    }

    @Test void getMissionNotFoundIs404WithApiResponse() throws Exception {
        when(service.getMission(any())).thenThrow(new ResourceNotFoundException("Mission not found"));
        mvc.perform(get("/api/inspection-missions/" + UUID.randomUUID()))
                .andExpect(status().isNotFound()).andExpect(jsonPath("$.error.code").value("NOT_FOUND"));
    }

    @Test void getMissionWithBadIdIs400() throws Exception {
        mvc.perform(get("/api/inspection-missions/not-a-uuid")).andExpect(status().isBadRequest());
    }

    @Test void createInspectionReturns201WithOptionalLinks() throws Exception {
        when(service.createInspection(any(), any())).thenReturn(new InspectionResponse(UUID.randomUUID(), null, TREE, null, null,
                TreeCondition.SAIN, null, Instant.parse("2026-12-25T10:00:00Z"), List.of()));
        mvc.perform(post("/api/inspections").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"treeId\":\"" + TREE + "\",\"confirmedCondition\":\"SAIN\"}"))
                .andExpect(status().isCreated()).andExpect(jsonPath("$.inspectedAt").value("2026-12-25T10:00:00Z"));
    }

    @Test void createInspectionMissingConditionIs400() throws Exception {
        mvc.perform(post("/api/inspections").contentType(MediaType.APPLICATION_JSON).content("{\"treeId\":\"" + TREE + "\"}"))
                .andExpect(status().isBadRequest());
        verifyNoInteractions(service);
    }

    @Test void createInspectionUnknownConditionIs400() throws Exception {
        mvc.perform(post("/api/inspections").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"treeId\":\"" + TREE + "\",\"confirmedCondition\":\"DEAD\"}"))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.error.code").value("MALFORMED_REQUEST"));
    }

    @Test void createInspectionBlankPhotoReferenceIs400() throws Exception {
        mvc.perform(post("/api/inspections").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"treeId\":\"" + TREE + "\",\"confirmedCondition\":\"SAIN\",\"photos\":[{\"storageReference\":\" \"}]}"))
                .andExpect(status().isBadRequest());
    }

    @Test void createInspectionMalformedJsonIs400() throws Exception {
        mvc.perform(post("/api/inspections").contentType(MediaType.APPLICATION_JSON).content("{oops"))
                .andExpect(status().isBadRequest());
    }

    @Test void createInspectionNonJsonIs415() throws Exception {
        mvc.perform(post("/api/inspections").contentType(MediaType.TEXT_PLAIN).content("x"))
                .andExpect(status().isUnsupportedMediaType()).andExpect(jsonPath("$.error.code").value("UNSUPPORTED_MEDIA_TYPE"));
    }

    @Test void createInspectionUnknownTreeIs404() throws Exception {
        when(service.createInspection(any(), any())).thenThrow(new ResourceNotFoundException("Tree not found"));
        mvc.perform(post("/api/inspections").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"treeId\":\"" + TREE + "\",\"confirmedCondition\":\"MORT\"}"))
                .andExpect(status().isNotFound());
    }

    @Test void upstreamUnavailableIs503NotNotFound() throws Exception {
        when(service.getTreeInspections(any())).thenThrow(new UpstreamUnavailableException("down", new RuntimeException("secret detail")));
        mvc.perform(get("/api/trees/" + TREE + "/inspections"))
                .andExpect(status().isServiceUnavailable()).andExpect(jsonPath("$.error.code").value("UPSTREAM_UNAVAILABLE"))
                .andExpect(jsonPath("$.message").value("A dependent service is unavailable"));
    }

    @Test void conflictMapsTo409() throws Exception {
        when(service.createInspection(any(), any())).thenThrow(new ConflictException("inconsistent"));
        mvc.perform(post("/api/inspections").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"treeId\":\"" + TREE + "\",\"confirmedCondition\":\"MORT\"}"))
                .andExpect(status().isConflict());
    }

    @Test void candidatesReturnIdsOnly() throws Exception {
        UUID r = UUID.randomUUID();
        when(service.getCandidates()).thenReturn(List.of(new CandidateResponse(TREE, r)));
        mvc.perform(get("/api/inspections/candidates")).andExpect(status().isOk())
                .andExpect(jsonPath("$[0].treeId").value(TREE.toString())).andExpect(jsonPath("$[0].riskAnalysisId").value(r.toString()))
                .andExpect(jsonPath("$[0].latitude").doesNotExist());
    }

    @Test void referenceDataPassesFiltersAndRejectsBadValues() throws Exception {
        when(service.getReferenceLabels(any())).thenReturn(List.of());
        mvc.perform(get("/api/reference-data/inspections").param("confirmedCondition", "MORT").param("from", "2026-01-01T00:00:00Z"))
                .andExpect(status().isOk());
        verify(service).getReferenceLabels(new ReferenceDataCriteria(null, TreeCondition.MORT, Instant.parse("2026-01-01T00:00:00Z"), null));
        mvc.perform(get("/api/reference-data/inspections").param("confirmedCondition", "ZOMBIE")).andExpect(status().isBadRequest());
        mvc.perform(get("/api/reference-data/inspections").param("from", "yesterday")).andExpect(status().isBadRequest());
    }
}
