package ma.olivesmart.analysisservice;

import com.jayway.jsonpath.JsonPath;
import feign.FeignException;
import feign.Request;
import ma.olivesmart.analysisservice.integrations.ChangeDetectionClient;
import ma.olivesmart.analysisservice.integrations.DeclineRiskClient;
import ma.olivesmart.analysisservice.integrations.ImageProcessingClient;
import ma.olivesmart.analysisservice.integrations.ImageryProviderClient;
import ma.olivesmart.analysisservice.integrations.ParcelClient;
import ma.olivesmart.analysisservice.integrations.RemoteApiResponse;
import ma.olivesmart.analysisservice.integrations.TreeTrackingClient;
import ma.olivesmart.analysisservice.integrations.dto.AcquisitionCandidate;
import ma.olivesmart.analysisservice.integrations.dto.ChangeDetectionRequestDTO;
import ma.olivesmart.analysisservice.integrations.dto.ChangeDetectionResultDTO;
import ma.olivesmart.analysisservice.integrations.dto.ObservationBatchDTO;
import ma.olivesmart.analysisservice.integrations.dto.ParcelDTO;
import ma.olivesmart.analysisservice.integrations.dto.ProcessingJobRequestDTO;
import ma.olivesmart.analysisservice.integrations.dto.ProcessingResultDTO;
import ma.olivesmart.analysisservice.integrations.dto.RiskAssessmentDTO;
import ma.olivesmart.analysisservice.integrations.dto.RiskEvaluationResultDTO;
import ma.olivesmart.analysisservice.integrations.dto.SnapshotDTO;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
class AnalysisJobApiTest {

    private static final Map<String, Object> GEOMETRY = Map.of("type", "Polygon",
            "coordinates", List.of(List.of(List.of(16.47, 40.76), List.of(16.48, 40.76), List.of(16.48, 40.77), List.of(16.47, 40.76))));

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private ParcelClient parcelClient;
    @MockitoBean
    private ImageryProviderClient imageryProvider;
    @MockitoBean
    private ImageProcessingClient imageProcessingClient;
    @MockitoBean
    private TreeTrackingClient treeTrackingClient;
    @MockitoBean
    private ChangeDetectionClient changeDetectionClient;
    @MockitoBean
    private DeclineRiskClient declineRiskClient;

    private final UUID parcelId = UUID.randomUUID();
    private final UUID treeA = UUID.randomUUID();
    private final UUID treeB = UUID.randomUUID();

    private static <T> RemoteApiResponse<T> ok(T data) {
        return new RemoteApiResponse<>(true, "ok", data, null);
    }

    @BeforeEach
    void dependencies() {
        when(parcelClient.getParcel(any())).thenAnswer(inv -> ok(new ParcelDTO(inv.getArgument(0), null, "P1", GEOMETRY)));
        when(imageryProvider.findAcquisitions(any(), any(), any())).thenReturn(List.of(
                new AcquisitionCandidate("LOCAL_ARCHIVE", "oqds-2019", LocalDate.of(2019, 6, 1), "/data/2019.tif"),
                new AcquisitionCandidate("LOCAL_ARCHIVE", "oqds-2021", LocalDate.of(2021, 6, 1), "/data/2021.tif")));
        when(imageProcessingClient.process(any(), any())).thenAnswer(inv -> {
            ProcessingJobRequestDTO request = inv.getArgument(1);
            List<ObservationBatchDTO> batches = request.acquisitions().stream()
                    .map(a -> new ObservationBatchDTO(a.acquisitionId(), a.acquisitionDate(), a.source(), a.sourceReference(),
                            a.imageReference(), "opencv-dog", List.of(new ma.olivesmart.analysisservice.integrations.dto.ObservationDTO(
                            UUID.randomUUID(), null, java.util.Map.of(), 1.0, java.util.Map.of()))))
                    .toList();
            return ok(new ProcessingResultDTO(inv.getArgument(0), batches, List.of()));
        });
        when(treeTrackingClient.submitObservations(any(), any())).thenReturn(ok(null));
        when(treeTrackingClient.getSnapshots(any())).thenAnswer(inv -> {
            UUID a2019 = acquisitionIdOf("oqds-2019", "2019-06-01"), a2021 = acquisitionIdOf("oqds-2021", "2021-06-01");
            return ok(List.of(
                    new SnapshotDTO(UUID.randomUUID(), treeA, a2019, UUID.randomUUID(), null),
                    new SnapshotDTO(UUID.randomUUID(), treeA, a2021, UUID.randomUUID(), null),
                    new SnapshotDTO(UUID.randomUUID(), treeB, a2019, UUID.randomUUID(), null),
                    new SnapshotDTO(UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), null)));
        });
        when(changeDetectionClient.detect(any())).thenAnswer(inv -> {
            ChangeDetectionRequestDTO request = inv.getArgument(0);
            return ok(new ChangeDetectionResultDTO(request.jobId(), "siamese_v2", 0.7185, List.of(
                    new ChangeDetectionResultDTO.TreeIndicators(treeA, null, null, 0.12, 0.05, 0.01, "NO_ALERT", true),
                    new ChangeDetectionResultDTO.TreeIndicators(treeB, null, null, 0.96, -1.0, -0.2, "STRONG_ALERT", true)),
                    List.of()));
        });
        when(declineRiskClient.evaluate(any())).thenAnswer(inv -> {
            RiskAssessmentDTO request = inv.getArgument(0);
            return ok(new RiskEvaluationResultDTO(request.analysisJobId(), request.indicators().size(), 1));
        });
    }

    private UUID acquisitionIdOf(String reference, String date) {
        return UUID.nameUUIDFromBytes(("LOCAL_ARCHIVE:" + reference + ":" + date + ":" + parcelId).getBytes(StandardCharsets.UTF_8));
    }

    private String createJob(String from, String to) throws Exception {
        String response = mvc.perform(post("/api/tree-changes/jobs").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"parcelId\": \"%s\", \"dateFrom\": \"%s\", \"dateTo\": \"%s\"}".formatted(parcelId, from, to)))
                .andExpect(status().isAccepted())
                .andExpect(header().exists("Location"))
                .andExpect(jsonPath("$.data.status").value("PENDING"))
                .andReturn().getResponse().getContentAsString();
        return JsonPath.read(response, "$.data.jobId");
    }

    private String waitForEnd(String jobId) throws Exception {
        for (int i = 0; i < 100; i++) {
            String body = mvc.perform(get("/api/tree-changes/jobs/{id}", jobId)).andReturn().getResponse().getContentAsString();
            String status = JsonPath.read(body, "$.data.status");
            if (status.equals("COMPLETED") || status.equals("FAILED")) {
                return body;
            }
            Thread.sleep(50);
        }
        throw new AssertionError("L'analyse ne s'est pas terminée");
    }

    @Test
    void analyseCompletePuisResultats() throws Exception {
        String jobId = createJob("2019-01-01", "2021-12-31");
        String body = waitForEnd(jobId);
        assertThat((String) JsonPath.read(body, "$.data.status")).isEqualTo("COMPLETED");
        assertThat((String) JsonPath.read(body, "$.data.modelVersion")).isEqualTo("siamese_v2");

        mvc.perform(get("/api/tree-changes/jobs/{id}/results", jobId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.length()").value(2))
                .andExpect(jsonPath("$.data[0].treeId").value(treeB.toString()))
                .andExpect(jsonPath("$.data[0].changeScore").value(0.96));

        // les snapshots d'acquisitions étrangères au job ne sont pas transmis au worker
        ArgumentCaptor<ChangeDetectionRequestDTO> detection = ArgumentCaptor.forClass(ChangeDetectionRequestDTO.class);
        verify(changeDetectionClient).detect(detection.capture());
        assertThat(detection.getValue().trees()).hasSize(2);
        verify(treeTrackingClient, times(2)).submitObservations(any(), any());

        ArgumentCaptor<RiskAssessmentDTO> risk = ArgumentCaptor.forClass(RiskAssessmentDTO.class);
        verify(declineRiskClient).evaluate(risk.capture());
        assertThat(risk.getValue().analysisDate()).isEqualTo(LocalDate.of(2021, 6, 1));

        mvc.perform(get("/api/tree-changes/jobs").param("parcelId", parcelId.toString()).param("status", "COMPLETED"))
                .andExpect(jsonPath("$.data.length()").value(1));
        mvc.perform(post("/internal/tree-changes/jobs/{id}/complete", jobId).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"status\": \"FAILED\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.error.code").value("JOB_ALREADY_FINISHED"));
    }

    @Test
    void erreurDuWorkerTransmiseDansLeFailureCode() throws Exception {
        Request request = Request.create(Request.HttpMethod.POST, "/processing/jobs", new HashMap<>(), null, StandardCharsets.UTF_8, null);
        byte[] body = """
                {"success": false, "message": "Résolution 10 m incompatible", "data": null,
                 "error": {"code": "INCOMPATIBLE_RESOLUTION", "details": null}}
                """.getBytes(StandardCharsets.UTF_8);
        doThrow(new FeignException.UnprocessableEntity("422", request, body, null))
                .when(imageProcessingClient).process(any(), any());
        String result = waitForEnd(createJob("2019-01-01", "2021-12-31"));
        assertThat((String) JsonPath.read(result, "$.data.status")).isEqualTo("FAILED");
        assertThat((String) JsonPath.read(result, "$.data.failureCode")).isEqualTo("INCOMPATIBLE_RESOLUTION");
        verify(declineRiskClient, never()).evaluate(any());
    }

    @Test
    void uneSeuleImageTermineLeJobSansIndicateur() throws Exception {
        doReturn(List.of(new AcquisitionCandidate("LOCAL_ARCHIVE", "oqds-2019", LocalDate.of(2019, 6, 1), "/data/2019.tif")))
                .when(imageryProvider).findAcquisitions(any(), any(), any());
        String jobId = createJob("2019-01-01", "2019-12-31");
        String result = waitForEnd(jobId);
        // rapport, UC-01 : résultat métier explicite, pas un échec ; l'image unique est tout de même analysée (détection et suivi)
        assertThat((String) JsonPath.read(result, "$.data.status")).isEqualTo("COMPLETED");
        assertThat((String) JsonPath.read(result, "$.data.statusMessage")).contains("détecté(s)").contains("Une seule image");
        mvc.perform(get("/api/tree-changes/jobs/{id}/results", jobId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.length()").value(0));
        verify(imageProcessingClient).process(any(), any());
        verify(changeDetectionClient, never()).detect(any());
    }

    @Test
    void resultatsDemandesTropTot() throws Exception {
        doAnswer(inv -> {
            Thread.sleep(500);
            return List.of();
        }).when(imageryProvider).findAcquisitions(any(), any(), any());
        String jobId = createJob("2019-01-01", "2021-12-31");
        mvc.perform(get("/api/tree-changes/jobs/{id}/results", jobId))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.error.code").value("JOB_NOT_COMPLETED"));
        waitForEnd(jobId);
    }

    @Test
    void periodeInvalide() throws Exception {
        mvc.perform(post("/api/tree-changes/jobs").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"parcelId\": \"%s\", \"dateFrom\": \"2021-01-01\", \"dateTo\": \"2019-01-01\"}".formatted(parcelId)))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.success").value(false))
                .andExpect(jsonPath("$.error.code").value("INVALID_PERIOD"));
        mvc.perform(post("/api/tree-changes/jobs").contentType(MediaType.APPLICATION_JSON).content("{\"dateFrom\": \"2021-01-01\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.code").value("VALIDATION_ERROR"));
    }

    @Test
    void parcelleInconnue() throws Exception {
        Request request = Request.create(Request.HttpMethod.GET, "/api/parcels", new HashMap<>(), null, StandardCharsets.UTF_8, null);
        doThrow(new FeignException.NotFound("absent", request, null, null)).when(parcelClient).getParcel(eq(parcelId));
        mvc.perform(post("/api/tree-changes/jobs").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"parcelId\": \"%s\", \"dateFrom\": \"2019-01-01\", \"dateTo\": \"2021-01-01\"}".formatted(parcelId)))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.error.code").value("PARCEL_NOT_FOUND"));
    }

    @Test
    void jobInconnu() throws Exception {
        mvc.perform(get("/api/tree-changes/jobs/{id}", UUID.randomUUID()))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.error.code").value("JOB_NOT_FOUND"));
    }
}
