package ma.olivesmart.treetrackingservice;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.time.Instant;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import ma.olivesmart.treetrackingservice.domain.model.Acquisition;
import ma.olivesmart.treetrackingservice.domain.model.TreeObservation;
import ma.olivesmart.treetrackingservice.infrastructure.repository.AcquisitionRepository;
import ma.olivesmart.treetrackingservice.infrastructure.repository.TreeObservationRepository;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/**
 * Table 29 contracts on a real JPA layer (in-memory H2 in MySQL mode, no MySQL needed) and real controllers.
 * The consumer records below replicate, field for field, Change Analysis's ObservationBatchDTO / ObservationDTO /
 * SnapshotDTO and Decline Risk's TreeDTO as read from their source; requests are serialised from them and responses
 * deserialised into them, so a drift in field names or types fails here. The replicas must be kept in sync by hand.
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:tt29;MODE=MySQL;DB_CLOSE_DELAY=-1",
        "spring.datasource.username=sa",
        "spring.datasource.password=",
        "spring.jpa.hibernate.ddl-auto=create-drop",
        "eureka.client.enabled=false",
        "spring.cloud.discovery.enabled=false"
})
@AutoConfigureMockMvc
class Table29EndpointsTest {

    // ---- consumer replicas (Change Analysis)
    record Centroid(double x, double y, String crs) {}
    record ObservationDTO(UUID observationId, Centroid centroid, Map<String, Object> crownGeometry,
                          Double crownArea, Map<String, Double> vegetationIndices) {}
    record ObservationBatchDTO(UUID acquisitionId, LocalDate acquisitionDate, String source, String sourceReference,
                               String imageReference, String detector, List<ObservationDTO> observations) {}
    record SnapshotDTO(UUID id, UUID treeId, UUID acquisitionId, UUID observationId, Instant createdAt) {}
    // ---- consumer replica (Decline Risk)
    record TreeDTO(UUID id, UUID parcelId, Double representativeLatitude, Double representativeLongitude, String status) {}

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper json;
    @Autowired AcquisitionRepository acquisitions;
    @Autowired TreeObservationRepository observationRepo;

    private static final double LON = -7.60000, LAT = 33.50000, SIDE = 0.00005;

    /** Closed GeoJSON square ring, offset in longitude by a number of 0.001-degree steps (about 90 m apart). */
    private static Map<String, Object> square(int offsetSteps) {
        double x = LON + offsetSteps * 0.001;
        List<List<Double>> ring = List.of(List.of(x, LAT), List.of(x + SIDE, LAT), List.of(x + SIDE, LAT + SIDE),
                List.of(x, LAT + SIDE), List.of(x, LAT));
        return Map.of("type", "Polygon", "coordinates", List.of(ring));
    }

    private static ObservationDTO obs(UUID id, int offsetSteps) {
        return new ObservationDTO(id, new Centroid(0, 0, "defined-by-contract"), square(offsetSteps), 12.4,
                Map.of("ndvi", 0.61));
    }

    private ObservationBatchDTO batch(UUID acquisition, String date, ObservationDTO... observations) {
        return new ObservationBatchDTO(acquisition, LocalDate.parse(date), "SENTINEL", "S2-REF", "s3://img", "yolo",
                List.of(observations));
    }

    /** Body exactly as Change Analysis serialises it (no parcelId) plus the optional parcelId when given. */
    private String body(ObservationBatchDTO batch, UUID parcelId) {
        JsonNode node = json.valueToTree(batch);
        if (parcelId != null) ((tools.jackson.databind.node.ObjectNode) node).put("parcelId", parcelId.toString());
        return json.writeValueAsString(node);
    }

    private MvcResult ingest(UUID pathId, String body, int expected) throws Exception {
        return mvc.perform(post("/internal/acquisitions/{id}/observations", pathId)
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().is(expected)).andReturn();
    }

    private JsonNode data(MvcResult r) throws Exception {
        return json.readTree(r.getResponse().getContentAsString()).get("data");
    }

    private List<SnapshotDTO> snapshots(UUID parcel) throws Exception {
        MvcResult r = mvc.perform(get("/internal/parcels/{p}/snapshots", parcel)).andExpect(status().isOk()).andReturn();
        List<SnapshotDTO> out = new ArrayList<>();
        for (JsonNode n : data(r)) out.add(json.treeToValue(n, SnapshotDTO.class));
        return out;
    }

    // ------------------------------------------------------------------ POST /internal/acquisitions/{id}/observations

    @Test void unregisteredAcquisitionWithoutParcelIs404LikeTheRealChangeAnalysisBody() throws Exception {
        UUID acq = UUID.randomUUID();
        MvcResult r = ingest(acq, body(batch(acq, "2026-03-01", obs(UUID.randomUUID(), 0)), null), 404);
        assertThat(json.readTree(r.getResponse().getContentAsString()).at("/error/code").asString())
                .isEqualTo("ACQUISITION_NOT_FOUND");
        assertThat(acquisitions.findByExternalId(acq)).isEmpty();
    }

    @Test void ingestRegistersTheAcquisitionPersistsObservationsAndServesUuidSnapshots() throws Exception {
        UUID parcel = UUID.randomUUID(), acq = UUID.randomUUID(), o1 = UUID.randomUUID(), o2 = UUID.randomUUID();
        MvcResult r = ingest(acq, body(batch(acq, "2026-03-01", obs(o1, 0), obs(o2, 1)), parcel), 200);

        JsonNode res = data(r);
        assertThat(res.get("acquisitionId").asString()).isEqualTo(acq.toString());
        assertThat(res.get("observations")).hasSize(2);
        assertThat(res.get("observations").get(0).get("newTree").asBoolean()).isTrue();
        assertThat(UUID.fromString(res.get("observations").get(0).get("snapshotId").asString())).isNotNull();

        // persistence
        Acquisition saved = acquisitions.findByExternalId(acq).orElseThrow();
        assertThat(saved.getParcelRef()).isEqualTo(parcel);
        assertThat(saved.getAcquisitionDate()).isEqualTo(LocalDate.parse("2026-03-01"));
        assertThat(saved.getSource()).isEqualTo("SENTINEL");
        assertThat(saved.getSourceReference()).isEqualTo("S2-REF");
        assertThat(saved.getImageReference()).isEqualTo("s3://img");
        assertThat(saved.getParcelId()).isNull(); // legacy numeric column untouched
        TreeObservation stored = observationRepo.findAll().stream()
                .filter(o -> o2.equals(o.getExternalId())).findFirst().orElseThrow();
        assertThat(stored.getCrownArea()).isEqualTo(12.4);
        assertThat(stored.getVegetationIndices()).contains("ndvi");

        // what Change Analysis reads
        List<SnapshotDTO> snaps = snapshots(parcel);
        assertThat(snaps).hasSize(2);
        assertThat(snaps).allSatisfy(s -> {
            assertThat(s.acquisitionId()).isEqualTo(acq);
            assertThat(s.id()).isNotNull();
            assertThat(s.treeId()).isNotNull();
            assertThat(s.createdAt()).isNotNull();
        });
        assertThat(snaps).extracting(SnapshotDTO::observationId).containsExactlyInAnyOrder(o1, o2);
    }

    @Test void aLaterAcquisitionMatchesTheSameTreesAndSnapshotsComeBackInDateOrder() throws Exception {
        UUID parcel = UUID.randomUUID(), a1 = UUID.randomUUID(), a2 = UUID.randomUUID();
        ingest(a1, body(batch(a1, "2026-03-01", obs(UUID.randomUUID(), 0), obs(UUID.randomUUID(), 1)), parcel), 200);
        MvcResult r2 = ingest(a2, body(batch(a2, "2026-04-01", obs(UUID.randomUUID(), 0), obs(UUID.randomUUID(), 1)), parcel), 200);

        for (JsonNode item : data(r2).get("observations")) assertThat(item.get("newTree").asBoolean()).isFalse();
        List<SnapshotDTO> snaps = snapshots(parcel);
        assertThat(snaps).hasSize(4);
        assertThat(snaps.subList(0, 2)).allSatisfy(s -> assertThat(s.acquisitionId()).isEqualTo(a1));
        assertThat(snaps.subList(2, 4)).allSatisfy(s -> assertThat(s.acquisitionId()).isEqualTo(a2));
        assertThat(snaps.stream().map(SnapshotDTO::treeId).distinct()).hasSize(2); // identities reused, none invented
    }

    @Test void conflictsAndInvalidBatchesAreRejected() throws Exception {
        UUID parcel = UUID.randomUUID(), a1 = UUID.randomUUID(), o1 = UUID.randomUUID();
        ingest(a1, body(batch(a1, "2026-03-01", obs(o1, 0)), parcel), 200);

        ingest(a1, body(batch(a1, "2026-03-01", obs(UUID.randomUUID(), 0)), null), 409);                  // already ingested
        UUID older = UUID.randomUUID();
        ingest(older, body(batch(older, "2026-02-01", obs(UUID.randomUUID(), 0)), parcel), 409);          // not after last date
        UUID reuse = UUID.randomUUID();
        ingest(reuse, body(batch(reuse, "2026-05-01", obs(o1, 0)), parcel), 409);                         // observationId reused
        UUID dup = UUID.randomUUID(), same = UUID.randomUUID();
        ingest(dup, body(batch(dup, "2026-06-01", obs(same, 0), obs(same, 1)), parcel), 400);             // duplicate in batch
        ingest(UUID.randomUUID(), body(batch(UUID.randomUUID(), "2026-07-01", obs(UUID.randomUUID(), 0)), parcel), 400); // body/path mismatch
        UUID bad = UUID.randomUUID();
        Map<String, Object> open = Map.of("type", "Polygon",
                "coordinates", List.of(List.of(List.of(0.0, 0.0), List.of(1.0, 0.0), List.of(1.0, 1.0), List.of(0.5, 0.5))));
        ingest(bad, body(batch(bad, "2026-08-01", new ObservationDTO(UUID.randomUUID(), null, open, null, null)), parcel), 400); // unclosed ring
        ingest(bad, "{\"acquisitionDate\":\"2026-08-01\",\"observations\":[]}", 400);                     // empty batch
        mvc.perform(post("/internal/acquisitions/not-a-uuid/observations").contentType(MediaType.APPLICATION_JSON)
                .content("{}")).andExpect(status().isBadRequest());

        assertThat(snapshots(parcel)).hasSize(1); // nothing from the rejected requests was kept
        assertThat(acquisitions.findByExternalId(bad)).isEmpty();
        assertThat(acquisitions.findByExternalId(older)).isEmpty();
    }

    // ------------------------------------------------------------------ GET /internal/parcels/{id}/snapshots

    @Test void unknownParcelSnapshotsIs404() throws Exception {
        mvc.perform(get("/internal/parcels/{p}/snapshots", UUID.randomUUID()))
                .andExpect(status().isNotFound()).andExpect(jsonPath("$.error.code").value("PARCEL_NOT_FOUND"));
        mvc.perform(get("/internal/parcels/12/snapshots")).andExpect(status().isBadRequest());
    }

    // ------------------------------------------------------------------ GET /api/trees/{id}, GET /api/parcels/{id}/trees

    @Test void treeAndParcelTreesAreReadableInTheShapeDeclineRiskExpects() throws Exception {
        UUID parcel = UUID.randomUUID(), acq = UUID.randomUUID();
        ingest(acq, body(batch(acq, "2026-03-01", obs(UUID.randomUUID(), 0), obs(UUID.randomUUID(), 1)), parcel), 200);
        UUID treeId = snapshots(parcel).get(0).treeId();

        MvcResult one = mvc.perform(get("/api/trees/{id}", treeId)).andExpect(status().isOk())
                .andExpect(jsonPath("$.success").value(true)).andReturn();
        TreeDTO tree = json.treeToValue(data(one), TreeDTO.class);
        assertThat(tree.id()).isEqualTo(treeId);
        assertThat(tree.parcelId()).isEqualTo(parcel);
        assertThat(tree.representativeLongitude()).isBetween(LON, LON + 0.01); // centroid of the latest snapshot
        assertThat(tree.representativeLatitude()).isBetween(LAT, LAT + 0.01);
        assertThat(tree.status()).isNull(); // the PDF defines no status values

        MvcResult list = mvc.perform(get("/api/parcels/{p}/trees", parcel)).andExpect(status().isOk()).andReturn();
        assertThat(data(list)).hasSize(2);
        assertThat(json.treeToValue(data(list).get(0), TreeDTO.class).parcelId()).isEqualTo(parcel);

        mvc.perform(get("/api/trees/{id}", UUID.randomUUID())).andExpect(status().isNotFound())
                .andExpect(jsonPath("$.success").value(false)).andExpect(jsonPath("$.error.code").value("TREE_NOT_FOUND"));
        mvc.perform(get("/api/parcels/{p}/trees", UUID.randomUUID())).andExpect(status().isOk())
                .andExpect(jsonPath("$.data.length()").value(0));
        mvc.perform(get("/api/parcels/not-a-parcel/trees")).andExpect(status().isBadRequest());
    }

    @Test void legacyNumericParcelFlowStillWorksAndIsListedByItsNumber() throws Exception {
        mvc.perform(post("/api/tracking/match").contentType(MediaType.APPLICATION_JSON).content(
                        "{\"parcelId\":7,\"acquisitionDate\":\"2026-03-01\",\"crowns\":[{\"type\":\"Polygon\","
                                + "\"coordinates\":[[[-7.6,33.5],[-7.59995,33.5],[-7.59995,33.50005],[-7.6,33.50005],[-7.6,33.5]]]}]}"))
                .andExpect(status().isCreated());
        MvcResult list = mvc.perform(get("/api/parcels/7/trees")).andExpect(status().isOk()).andReturn();
        assertThat(data(list)).hasSize(1);
        assertThat(data(list).get(0).get("parcelId").isNull()).isTrue(); // no UUID exists for a numeric parcel: not invented
    }
}
