package ma.olivesmart.analysisservice.infrastructure.client;

import ma.olivesmart.analysisservice.infrastructure.client.dto.ObservationBatchDTO;
import ma.olivesmart.analysisservice.infrastructure.client.dto.SnapshotDTO;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;

import java.util.List;
import java.util.UUID;

/** Endpoints internes de tree-tracking-service (rapport, tableau 29). */
@FeignClient(name = "tree-tracking-service", primary = false)
public interface TreeTrackingClient {

    @PostMapping("/internal/acquisitions/{acquisitionId}/observations")
    RemoteApiResponse<Object> submitObservations(@PathVariable("acquisitionId") UUID acquisitionId,
                                                 @RequestBody ObservationBatchDTO batch);

    @GetMapping("/internal/parcels/{parcelId}/snapshots")
    RemoteApiResponse<List<SnapshotDTO>> getSnapshots(@PathVariable("parcelId") UUID parcelId);
}
