package ma.olivesmart.field_inspection_service.controllers;

import ma.olivesmart.field_inspection_service.config.AuthenticatedIdentity;
import ma.olivesmart.field_inspection_service.domains.TreeCondition;
import ma.olivesmart.field_inspection_service.dtos.*;
import ma.olivesmart.field_inspection_service.services.InspectionService;
import jakarta.validation.Valid;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;

@RestController
public class InspectionController {

    private final InspectionService service;

    public InspectionController(InspectionService service) {
        this.service = service;
    }

    @GetMapping("/api/inspections/candidates")
    public List<CandidateResponse> candidates() {
        return service.getCandidates();
    }

    @PostMapping("/api/inspection-missions")
    @ResponseStatus(HttpStatus.CREATED)
    public MissionResponse createMission(@Valid @RequestBody CreateMissionRequest request,
                                         @AuthenticationPrincipal Jwt jwt) {
        return service.createMission(request, AuthenticatedIdentity.fromJwt(jwt));
    }

    @GetMapping("/api/inspection-missions/{missionId}")
    public MissionResponse getMission(@PathVariable UUID missionId) {
        return service.getMission(missionId);
    }

    @PostMapping("/api/inspections")
    @ResponseStatus(HttpStatus.CREATED)
    public InspectionResponse createInspection(@Valid @RequestBody CreateInspectionRequest request,
                                             @AuthenticationPrincipal Jwt jwt) {
        return service.createInspection(request, AuthenticatedIdentity.fromJwt(jwt));
    }

    @GetMapping("/api/trees/{treeId}/inspections")
    public List<InspectionResponse> treeInspections(@PathVariable UUID treeId) {
        return service.getTreeInspections(treeId);
    }

    @GetMapping("/api/reference-data/inspections")
    public List<ReferenceLabelResponse> referenceData(
            @RequestParam(required = false) UUID treeId,
            @RequestParam(required = false) TreeCondition confirmedCondition,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant to) {
        return service.getReferenceLabels(new ReferenceDataCriteria(treeId, confirmedCondition, from, to));
    }
}
