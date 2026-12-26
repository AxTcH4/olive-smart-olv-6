package ma.olivesmart.treetrackingservice.presentation.controller;

import lombok.RequiredArgsConstructor;
import jakarta.validation.Valid;
import ma.olivesmart.contract.ApiResponse;
import ma.olivesmart.treetrackingservice.application.service.TreeMatchingService;
import ma.olivesmart.treetrackingservice.application.service.TreeMatchingService.Extra;
import ma.olivesmart.treetrackingservice.application.service.TreeMatchingService.Tracked;
import ma.olivesmart.treetrackingservice.application.service.TreeQueryService;
import ma.olivesmart.treetrackingservice.domain.exception.InvalidObservationException;
import ma.olivesmart.treetrackingservice.presentation.dto.IngestResponse;
import ma.olivesmart.treetrackingservice.presentation.dto.ObservationBatchRequest;
import ma.olivesmart.treetrackingservice.presentation.dto.ParcelSnapshotResponse;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import tools.jackson.databind.ObjectMapper;

import java.util.HashSet;
import java.util.List;
import java.util.UUID;

/**
 * Inter-service endpoints (spec Table 29, section 5.1): not routed through the Gateway.
 */
@RestController
@RequestMapping("/internal")
@RequiredArgsConstructor
public class InternalTreeController {

    private final TreeMatchingService service;
    private final TreeQueryService queries;
    private final ObjectMapper json;

    /**
     * Table 29: 200 if the tree exists, 404 otherwise (TreeNotFoundException is mapped by
     * GlobalExceptionHandler). The spec defines no response body, so none is returned.
     */
    @GetMapping("/trees/{treeId}/history")
    public ResponseEntity<Void> history(@PathVariable String treeId) {
        service.history(treeId);
        return ResponseEntity.ok().build();
    }

    /** Table 29: "202 ou 200"; processing is synchronous, so 200. */
    @PostMapping("/acquisitions/{acquisitionId}/observations")
    public ResponseEntity<ApiResponse<IngestResponse>> observations(
            @PathVariable UUID acquisitionId, @Valid @RequestBody ObservationBatchRequest request) {
        if (request.acquisitionId() != null && !request.acquisitionId().equals(acquisitionId)) {
            throw new InvalidObservationException("acquisitionId in the body differs from the path");
        }
        var obs = request.observations();
        if (new HashSet<>(obs.stream().map(ObservationBatchRequest.Observation::observationId).toList()).size() != obs.size()) {
            throw new InvalidObservationException("Duplicate observationId in the batch");
        }
        List<Extra> extras = obs.stream().map(o -> new Extra(o.observationId(), o.crownArea(),
                o.vegetationIndices() == null ? null : json.writeValueAsString(o.vegetationIndices()))).toList();
        Tracked tracked;
        try {
            tracked = service.ingest(acquisitionId, request.parcelId(), request.acquisitionDate(), request.source(),
                    request.sourceReference(), request.imageReference(),
                    obs.stream().map(o -> o.crownGeometry().coordinates()).toList(), extras);
        } catch (IllegalArgumentException e) { // malformed polygon
            throw new InvalidObservationException("Invalid crownGeometry: " + e.getMessage());
        }
        var items = new java.util.ArrayList<IngestResponse.Item>();
        for (int i = 0; i < obs.size(); i++) {
            var r = tracked.results().get(i);
            items.add(new IngestResponse.Item(obs.get(i).observationId(), r.treeId(),
                    tracked.snapshots().get(i).getExternalId(), r.newTree(), r.distanceMeters(), r.crownIou(),
                    r.matchingScore()));
        }
        return ResponseEntity.ok(ApiResponse.success("Observations recorded",
                new IngestResponse(acquisitionId, items)));
    }

    /** Table 29: 200 with every snapshot of the parcel, 404 for an unknown parcel. */
    @GetMapping("/parcels/{parcelId}/snapshots")
    public ResponseEntity<ApiResponse<List<ParcelSnapshotResponse>>> parcelSnapshots(@PathVariable UUID parcelId) {
        return ResponseEntity.ok(ApiResponse.success("Snapshots retrieved successfully",
                queries.snapshotsOfParcel(parcelId)));
    }
}
