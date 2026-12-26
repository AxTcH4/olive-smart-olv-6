package ma.olivesmart.analysisservice.controllers;

import jakarta.validation.Valid;
import ma.olivesmart.analysisservice.services.AnalysisJobService;
import ma.olivesmart.analysisservice.services.AnalysisLauncher;
import ma.olivesmart.analysisservice.domains.AnalysisStatus;
import ma.olivesmart.analysisservice.dtos.AnalysisJobResponse;
import ma.olivesmart.analysisservice.dtos.ChangeIndicatorsDTO;
import ma.olivesmart.analysisservice.dtos.CompleteAnalysisJobRequest;
import ma.olivesmart.analysisservice.dtos.CreateAnalysisJobRequest;
import ma.olivesmart.analysisservice.mappers.AnalysisMapper;
import ma.olivesmart.contract.ApiResponse;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

/** Endpoints du catalogue REST du Change Analysis Service (rapport, tableau 30). */
@RestController
public class AnalysisJobController {

    private final AnalysisJobService jobService;
    private final AnalysisLauncher launcher;
    private final AnalysisMapper mapper;

    public AnalysisJobController(AnalysisJobService jobService, AnalysisLauncher launcher, AnalysisMapper mapper) {
        this.jobService = jobService;
        this.launcher = launcher;
        this.mapper = mapper;
    }

    /** Crée le job et rend la main tout de suite (202) ; l'analyse continue en arrière-plan. */
    @PostMapping("/api/tree-changes/jobs")
    public ResponseEntity<ApiResponse<AnalysisJobResponse>> create(
            @Valid @RequestBody CreateAnalysisJobRequest request,
            @RequestHeader(value = "X-User-Id", required = false) UUID userId,
            @AuthenticationPrincipal Jwt jwt) {
        AnalysisJobService.CreatedJob created = jobService.create(request.parcelId(), request.dateFrom(), request.dateTo(),
                requester(jwt, userId));
        launcher.launch(created.job(), created.parcelGeometry());
        return ResponseEntity.status(HttpStatus.ACCEPTED)
                .location(URI.create("/api/tree-changes/jobs/" + created.job().getId()))
                .body(ApiResponse.success("Analyse créée", mapper.toResponse(created.job())));
    }

    /** Auteur de la demande : le sujet du jeton s'il est un UUID, sinon l'en-tête X-User-Id. */
    private static UUID requester(Jwt jwt, UUID headerUserId) {
        if (jwt != null && jwt.getSubject() != null) {
            try {
                return UUID.fromString(jwt.getSubject());
            } catch (IllegalArgumentException ignored) {
                // identifiant numérique de user-service : pas encore un UUID (rapport, section 3.2)
            }
        }
        return headerUserId;
    }

    @GetMapping("/api/tree-changes/jobs/{jobId}")
    public ApiResponse<AnalysisJobResponse> get(@PathVariable UUID jobId) {
        return ApiResponse.success("Statut de l'analyse", mapper.toResponse(jobService.get(jobId)));
    }

    @GetMapping("/api/tree-changes/jobs/{jobId}/results")
    public ApiResponse<List<ChangeIndicatorsDTO>> results(@PathVariable UUID jobId) {
        return ApiResponse.success("Indicateurs de changement",
                jobService.results(jobId).stream().map(mapper::toDTO).toList());
    }

    @GetMapping("/api/tree-changes/jobs")
    public ApiResponse<List<AnalysisJobResponse>> list(@RequestParam(required = false) UUID parcelId,
                                                       @RequestParam(required = false) AnalysisStatus status) {
        return ApiResponse.success("Analyses", jobService.list(parcelId, status).stream().map(mapper::toResponse).toList());
    }

    @PostMapping("/internal/tree-changes/jobs/{jobId}/complete")
    public ApiResponse<AnalysisJobResponse> complete(@PathVariable UUID jobId,
                                                     @Valid @RequestBody CompleteAnalysisJobRequest request) {
        return ApiResponse.success("Fin de traitement enregistrée", mapper.toResponse(
                jobService.complete(jobId, request.status(), request.failureCode(), request.statusMessage())));
    }
}
