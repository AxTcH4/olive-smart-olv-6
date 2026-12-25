package ma.olivesmart.analysisservice.infrastructure.client.stub;

import ma.olivesmart.analysisservice.infrastructure.client.dto.ObservationBatchDTO;
import ma.olivesmart.analysisservice.infrastructure.client.dto.ObservationDTO;
import ma.olivesmart.analysisservice.infrastructure.client.dto.SnapshotDTO;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;

class StubTreeTrackingClientTest {

    private static ObservationDTO at(double lon, double lat) {
        return new ObservationDTO(UUID.randomUUID(), new ObservationDTO.Centroid(lon, lat, "EPSG:4326"), Map.of(), 10.0, Map.of());
    }

    private static ObservationBatchDTO batch(UUID acquisitionId, ObservationDTO... observations) {
        return new ObservationBatchDTO(acquisitionId, LocalDate.now(), "LOCAL_ARCHIVE", null, null, "test", List.of(observations));
    }

    @Test
    void rapprocheLesObservationsProchesEtCreeLesAutres() {
        StubTreeTrackingClient stub = new StubTreeTrackingClient(2.5);
        UUID first = UUID.randomUUID(), second = UUID.randomUUID();
        stub.submitObservations(first, batch(first, at(16.47, 40.76), at(16.4705, 40.76)));
        // ~1 m du premier arbre, puis un arbre nouveau à ~40 m
        stub.submitObservations(second, batch(second, at(16.470012, 40.76), at(16.4710, 40.76)));
        stub.submitObservations(second, batch(second, at(16.47, 40.76)));   // renvoi : ignoré

        List<SnapshotDTO> snapshots = stub.getSnapshots(UUID.randomUUID()).data();
        assertThat(snapshots).hasSize(4);
        UUID tracked = snapshots.get(0).treeId();
        assertThat(snapshots.get(2).treeId()).isEqualTo(tracked);
        assertThat(snapshots.get(3).treeId()).isNotIn(snapshots.get(0).treeId(), snapshots.get(1).treeId());
    }
}
