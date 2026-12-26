package ma.olivesmart.field_inspection_service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import ma.olivesmart.field_inspection_service.exceptions.UpstreamUnavailableException;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidate;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidatesClient;
import ma.olivesmart.field_inspection_service.integrations.TreeTrackingClient;
import ma.olivesmart.field_inspection_service.repositories.InspectionRepository;
import ma.olivesmart.field_inspection_service.repositories.MissionRepository;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

/** Full context on real MySQL (test DB) with the two sibling clients replaced by test doubles. */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class FieldInspectionServiceApplicationTests {

    @Autowired MockMvc mvc;
    @Autowired InspectionRepository inspections;
    @Autowired MissionRepository missions;
    @MockitoBean TreeTrackingClient tree;
    @MockitoBean RiskCandidatesClient risk;

    private static final UUID TREE = UUID.randomUUID();
    private static final UUID USER = UUID.randomUUID();

    /** A token as the corrected User Service will issue it: the subject is the user's UUID. */
    private static org.springframework.test.web.servlet.request.RequestPostProcessor user() {
        return jwt().jwt(j -> j.subject(USER.toString()));
    }

    @BeforeEach void clean() { inspections.deleteAll(); missions.deleteAll(); } // test database only (TestDatabaseGuard)

    @Test void contextLoadsAndSecurityGateIsOn() throws Exception {
        mvc.perform(get("/api/inspections/candidates")).andExpect(status().isUnauthorized());
    }

    @Test void endToEndFlowOnMySql() throws Exception {
        when(tree.exists(any())).thenReturn(true);
        MvcResult m = mvc.perform(post("/api/inspection-missions").with(user()).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"title\":\"Block A\",\"plannedAt\":\"2026-12-30T08:00:00Z\"}"))
                .andExpect(status().isCreated()).andExpect(jsonPath("$.status").value("PLANNED"))
                .andExpect(jsonPath("$.createdBy").value(USER.toString())).andReturn();
        String missionId = com.jayway.jsonpath.JsonPath.read(m.getResponse().getContentAsString(), "$.id");

        mvc.perform(get("/api/inspection-missions/" + missionId).with(jwt())).andExpect(status().isOk());
        mvc.perform(post("/api/inspections").with(user()).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"missionId\":\"" + missionId + "\",\"treeId\":\"" + TREE + "\",\"confirmedCondition\":\"MORT\","
                                + "\"photos\":[{\"storageReference\":\"s3://p\"}]}"))
                .andExpect(status().isCreated()).andExpect(jsonPath("$.photos[0].storageReference").value("s3://p"))
                .andExpect(jsonPath("$.inspectorId").value(USER.toString()))
                .andExpect(jsonPath("$.missionId").value(missionId));
        mvc.perform(get("/api/trees/" + TREE + "/inspections").with(jwt())).andExpect(status().isOk())
                .andExpect(jsonPath("$[0].confirmedCondition").value("MORT"));
        mvc.perform(get("/api/reference-data/inspections").with(jwt()).param("confirmedCondition", "MORT"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.length()").value(1));
        assertThat(inspections.count()).isEqualTo(1);
    }

    @Test void unknownMissionIs404AndUnknownTreeIs404() throws Exception {
        mvc.perform(get("/api/inspection-missions/" + UUID.randomUUID()).with(jwt())).andExpect(status().isNotFound());
        when(tree.exists(any())).thenReturn(false);
        mvc.perform(post("/api/inspections").with(user()).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"treeId\":\"" + TREE + "\",\"confirmedCondition\":\"SAIN\"}"))
                .andExpect(status().isNotFound());
        assertThat(inspections.count()).isZero();
    }

    @Test void siblingDownGives503AndNoRowIsWritten() throws Exception {
        when(tree.exists(any())).thenThrow(new UpstreamUnavailableException("down", null));
        mvc.perform(post("/api/inspections").with(user()).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"treeId\":\"" + TREE + "\",\"confirmedCondition\":\"SAIN\"}"))
                .andExpect(status().isServiceUnavailable());
        mvc.perform(get("/api/trees/" + TREE + "/inspections").with(jwt())).andExpect(status().isServiceUnavailable());
        when(risk.listCandidates()).thenThrow(new UpstreamUnavailableException("down", null));
        mvc.perform(get("/api/inspections/candidates").with(jwt())).andExpect(status().isServiceUnavailable());
        assertThat(inspections.count()).isZero();
    }

    @Test void candidatesAreIdsOnly() throws Exception {
        UUID r = UUID.randomUUID();
        when(risk.listCandidates()).thenReturn(List.of(new RiskCandidate(TREE, r)));
        mvc.perform(get("/api/inspections/candidates").with(jwt())).andExpect(status().isOk())
                .andExpect(jsonPath("$[0].riskAnalysisId").value(r.toString()));
    }
}
