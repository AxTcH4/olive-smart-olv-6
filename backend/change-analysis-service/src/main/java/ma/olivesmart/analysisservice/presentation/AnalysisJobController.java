package ma.olivesmart.analysisservice.presentation;

import jakarta.validation.Valid;
import ma.olivesmart.analysisservice.application.AnalysisJobService;
import ma.olivesmart.analysisservice.application.AnalysisOrchestrator;
import ma.olivesmart.analysisservice.domain.AnalysisStatus;
import ma.olivesmart.analysisservice.presentation.dto.AnalysisJobResponse;
import ma.olivesmart.analysisservice.presentation.dto.ChangeIndicatorsDTO;
import ma.olivesmart.analysisservice.presentation.dto.CompleteAnalysisJobRequest;
import ma.olivesmart.analysisservice.presentation.dto.CreateAnalysisJobRequest;
import ma.olivesmart.analysisservice.presentation.mapper.AnalysisMapper;
import ma.olivesmart.contract.ApiResponse;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

/** Endpoints du catalogue REST du Change Analysis Service (rapport, tableau 30). */
@RestController
public class AnalysisJobController {

    private final AnalysisJobService jobService;
    private final AnalysisOrchestrator orchestrator;
    private final AnalysisMapper mapper;

    public AnalysisJobController(AnalysisJobService jobService, AnalysisOrchestrator orchestrator, AnalysisMapper mapper) {
        this.jobService = jobService;
        this.orchestrator = orchestrator;
        this.mapper = mapper;
    }

    /** Crée le job et rend la main tout de suite (202) ; l'analyse continue en arrière-plan. */
    @PostMapping("/api/tree-changes/jobs")
    public ResponseEntity<ApiResponse<AnalysisJobResponse>> create(
            @Valid @RequestBody CreateAnalysisJobRequest request,
            @RequestHeader(value = "X-User-Id", required = false) UUID userId) {
        AnalysisJobService.CreatedJob created = jobService.create(request.parcelId(), request.dateFrom(), request.dateTo(), userId);
        orchestrator.run(created.job().getId(), created.parcelGeometry());
        return ResponseEntity.status(HttpStatus.ACCEPTED)
                .location(URI.create("/api/tree-changes/jobs/" + created.job().getId()))
                .body(ApiResponse.success("Analyse créée", mapper.toResponse(created.job())));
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
