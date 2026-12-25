package ma.olivesmart.decline_risk_service;

import feign.FeignException;
import feign.Request;
import ma.olivesmart.decline_risk_service.infrastructure.client.RemoteApiResponse;
import ma.olivesmart.decline_risk_service.infrastructure.client.TreeDTO;
import ma.olivesmart.decline_risk_service.infrastructure.client.TreeTrackingClient;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class RiskAssessmentApiTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private TreeTrackingClient treeTrackingClient;

    private final UUID parcelId = UUID.randomUUID();

    @BeforeEach
    void knownTrees() {
        when(treeTrackingClient.getTree(any())).thenAnswer(inv -> {
            UUID id = inv.getArgument(0);
            return new RemoteApiResponse<>(true, "ok", new TreeDTO(id, parcelId, 40.76, 16.47, "TRACKED"));
        });
    }

    private String body(UUID jobId, String indicators) {
        return """
                {"analysisJobId": "%s", "parcelId": "%s", "analysisDate": "2026-06-01", "indicators": [%s]}
                """.formatted(jobId, parcelId, indicators);
    }

    private String indicator(UUID treeId, double score, boolean reliable) {
        return """
                {"treeId": "%s", "changeScore": %s, "crownAreaVariation": -0.2, "vegetationVariation": -0.05,
                 "reliable": %s, "qualityStatus": "%s"}
                """.formatted(treeId, score, reliable, reliable ? "ALERT_TO_VERIFY" : "BATCH_SUSPENDED");
    }

    private void evaluate(UUID jobId, String indicators) throws Exception {
        mvc.perform(post("/internal/risk-assessments").contentType(MediaType.APPLICATION_JSON).content(body(jobId, indicators)))
                .andExpect(status().isCreated());
    }

    @Test
    void evaluationPuisConsultation() throws Exception {
        UUID low = UUID.randomUUID(), high = UUID.randomUUID(), strong = UUID.randomUUID();
        UUID job = UUID.randomUUID();
        mvc.perform(post("/internal/risk-assessments").contentType(MediaType.APPLICATION_JSON)
                        .content(body(job, indicator(low, 0.1, true) + "," + indicator(high, 0.8, true) + ","
                                + indicator(strong, 0.97, true) + "," + indicator(UUID.randomUUID(), 0.9, false))))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.success").value(true))
                .andExpect(jsonPath("$.data.evaluatedCount").value(3))
                .andExpect(jsonPath("$.data.inspectionCandidateCount").value(2))
                .andExpect(jsonPath("$.data.skipped[0].reason").value("UNRELIABLE_BATCH_SUSPENDED"));

        mvc.perform(get("/api/parcels/{id}/risk-assessments", parcelId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.length()").value(3))
                .andExpect(jsonPath("$.data[0].status").value("INSPECTION_REQUIRED"));

        mvc.perform(get("/internal/inspection-candidates").param("parcelId", parcelId.toString()))
                .andExpect(jsonPath("$.data.length()").value(2))
                .andExpect(jsonPath("$.data[0].treeId").value(strong.toString()))
                .andExpect(jsonPath("$.data[0].representativeLatitude").value(40.76))
                .andExpect(jsonPath("$.data[1].status").value("HIGH_RISK"));

        // deuxième analyse : l'alerte persiste, l'arbre passe en inspection ; l'historique garde les deux évaluations
        evaluate(UUID.randomUUID(), indicator(high, 0.75, true));
        mvc.perform(get("/api/trees/{id}/risk-assessments", high))
                .andExpect(jsonPath("$.data.length()").value(2))
                .andExpect(jsonPath("$.data[0].status").value("HIGH_RISK"))
                .andExpect(jsonPath("$.data[1].status").value("INSPECTION_REQUIRED"));
    }

    @Test
    void unMemeJobNEstPasCompteDeuxFois() throws Exception {
        UUID tree = UUID.randomUUID(), job = UUID.randomUUID();
        evaluate(job, indicator(tree, 0.8, true));
        mvc.perform(post("/internal/risk-assessments").contentType(MediaType.APPLICATION_JSON).content(body(job, indicator(tree, 0.8, true))))
                .andExpect(jsonPath("$.data.skipped[0].reason").value("ALREADY_EVALUATED"));
        mvc.perform(get("/api/trees/{id}/risk-assessments", tree)).andExpect(jsonPath("$.data.length()").value(1));
    }

    @Test
    void indicateursIncomplets() throws Exception {
        mvc.perform(post("/internal/risk-assessments").contentType(MediaType.APPLICATION_JSON)
                        .content(body(UUID.randomUUID(), "{\"treeId\": \"" + UUID.randomUUID() + "\", \"changeScore\": 1.7}")))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.success").value(false))
                .andExpect(jsonPath("$.error.code").value("INVALID_INDICATORS"));
    }

    @Test
    void arbreInconnu() throws Exception {
        UUID unknown = UUID.randomUUID();
        Request request = Request.create(Request.HttpMethod.GET, "/api/trees/" + unknown, new HashMap<>(), null,
                StandardCharsets.UTF_8, null);
        when(treeTrackingClient.getTree(unknown)).thenThrow(new FeignException.NotFound("absent", request, null, null));
        mvc.perform(post("/internal/risk-assessments").contentType(MediaType.APPLICATION_JSON)
                        .content(body(UUID.randomUUID(), indicator(unknown, 0.5, true))))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.error.code").value("TREE_NOT_FOUND"));
    }

    @Test
    void arbreDUneAutreParcelle() throws Exception {
        UUID tree = UUID.randomUUID();
        when(treeTrackingClient.getTree(tree)).thenReturn(
                new RemoteApiResponse<>(true, "ok", new TreeDTO(tree, UUID.randomUUID(), 40.0, 16.0, "TRACKED")));
        mvc.perform(post("/internal/risk-assessments").contentType(MediaType.APPLICATION_JSON)
                        .content(body(UUID.randomUUID(), indicator(tree, 0.8, true))))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.error.code").value("INCONSISTENT_TREE_REFERENCE"));
        mvc.perform(get("/api/trees/{id}/risk-assessments", tree)).andExpect(jsonPath("$.data.length()").value(0));
    }

    @Test
    void memeArbreDeuxFois() throws Exception {
        UUID tree = UUID.randomUUID();
        mvc.perform(post("/internal/risk-assessments").contentType(MediaType.APPLICATION_JSON)
                        .content(body(UUID.randomUUID(), indicator(tree, 0.8, true) + "," + indicator(tree, 0.2, true))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.code").value("INVALID_INDICATORS"));
    }
}
