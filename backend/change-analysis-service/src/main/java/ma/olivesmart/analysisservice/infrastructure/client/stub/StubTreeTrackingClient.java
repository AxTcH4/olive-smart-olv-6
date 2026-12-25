package ma.olivesmart.analysisservice.infrastructure.client.stub;

import ma.olivesmart.analysisservice.infrastructure.client.RemoteApiResponse;
import ma.olivesmart.analysisservice.infrastructure.client.TreeTrackingClient;
import ma.olivesmart.analysisservice.infrastructure.client.dto.ObservationBatchDTO;
import ma.olivesmart.analysisservice.infrastructure.client.dto.ObservationDTO;
import ma.olivesmart.analysisservice.infrastructure.client.dto.SnapshotDTO;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Primary;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;

import java.time.Instant;
import java.util.*;

/**
 * Remplace tree-tracking-service (profil « stub », développement uniquement), pour une seule parcelle.
 * Rapprochement minimal : une observation est rattachée à l'arbre connu le plus proche à moins de
 * match-distance-m mètres, sinon elle crée un nouvel arbre. Le vrai suivi (correspondances, ambiguïtés)
 * est la responsabilité de tree-tracking-service.
 */
@Component
@Primary
@Profile("stub")
public class StubTreeTrackingClient implements TreeTrackingClient {

    private static final double METERS_PER_DEGREE = 111_320.0;

    private final double matchDistanceM;
    private final Map<UUID, double[]> lastPosition = new LinkedHashMap<>();
    private final Map<UUID, List<SnapshotDTO>> snapshotsByAcquisition = new LinkedHashMap<>();

    public StubTreeTrackingClient(@Value("${olivesmart.stub.match-distance-m:2.5}") double matchDistanceM) {
        this.matchDistanceM = matchDistanceM;
    }

    @Override
    public synchronized RemoteApiResponse<Object> submitObservations(UUID acquisitionId, ObservationBatchDTO batch) {
        if (snapshotsByAcquisition.containsKey(acquisitionId)) {
            return new RemoteApiResponse<>(true, "déjà enregistré", null, null);
        }
        Set<UUID> matchedThisAcquisition = new HashSet<>();
        List<SnapshotDTO> created = new ArrayList<>();
        for (ObservationDTO observation : batch.observations()) {
            double lon = observation.centroid().x(), lat = observation.centroid().y();
            UUID treeId = nearestTree(lon, lat, matchedThisAcquisition);
            if (treeId == null) {
                treeId = UUID.randomUUID();
            }
            matchedThisAcquisition.add(treeId);
            lastPosition.put(treeId, new double[]{lon, lat});
            created.add(new SnapshotDTO(UUID.randomUUID(), treeId, acquisitionId, observation.observationId(), Instant.now()));
        }
        snapshotsByAcquisition.put(acquisitionId, created);
        return new RemoteApiResponse<>(true, created.size() + " snapshot(s)", null, null);
    }

    @Override
    public synchronized RemoteApiResponse<List<SnapshotDTO>> getSnapshots(UUID parcelId) {
        List<SnapshotDTO> all = snapshotsByAcquisition.values().stream().flatMap(List::stream).toList();
        return new RemoteApiResponse<>(true, "stub", all, null);
    }

    private UUID nearestTree(double lon, double lat, Set<UUID> excluded) {
        UUID best = null;
        double bestDistance = matchDistanceM;
        for (Map.Entry<UUID, double[]> tree : lastPosition.entrySet()) {
            if (excluded.contains(tree.getKey())) {
                continue;
            }
            double dx = (tree.getValue()[0] - lon) * METERS_PER_DEGREE * Math.cos(Math.toRadians(lat));
            double dy = (tree.getValue()[1] - lat) * METERS_PER_DEGREE;
            double distance = Math.hypot(dx, dy);
            if (distance <= bestDistance) {
                bestDistance = distance;
                best = tree.getKey();
            }
        }
        return best;
    }
}
