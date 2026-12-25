package ma.olivesmart.treetrackingservice.presentation.controller;

import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import ma.olivesmart.contract.ApiResponse;
import ma.olivesmart.treetrackingservice.application.result.TrackingResult;
import ma.olivesmart.treetrackingservice.application.service.TreeMatchingService;
import ma.olivesmart.treetrackingservice.presentation.dto.*;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
public class TrackingController {

    private final TreeMatchingService service;

    @PostMapping("/tracking/match")
    public ResponseEntity<ApiResponse<TrackingResult>> match(@Valid @RequestBody TrackingRequest request) {
        TrackingResult result = service.match(request.parcelId(), request.acquisitionDate(),
                request.crowns().stream().map(CrownPolygon::coordinates).toList());
        return ResponseEntity.status(HttpStatus.CREATED)
                .body(ApiResponse.success("Observations matched successfully", result));
    }

    @GetMapping("/trees/{treeId}/snapshots")
    public ResponseEntity<ApiResponse<List<SnapshotResponse>>> history(@PathVariable String treeId) {
        List<SnapshotResponse> list = service.history(treeId).stream().map(SnapshotResponse::from).toList();
        return ResponseEntity.ok(ApiResponse.success("Snapshots retrieved successfully", list));
    }
}