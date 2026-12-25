package ma.olivesmart.decline_risk_service.presentation;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import ma.olivesmart.contract.ApiResponse;
import ma.olivesmart.decline_risk_service.application.RiskAssessmentService;
import ma.olivesmart.decline_risk_service.presentation.dto.InspectionCandidateDTO;
import ma.olivesmart.decline_risk_service.presentation.dto.RiskAssessmentRequestDTO;
import ma.olivesmart.decline_risk_service.presentation.dto.RiskAssessmentResponseDTO;
import ma.olivesmart.decline_risk_service.presentation.dto.RiskEvaluationResultDTO;
import ma.olivesmart.decline_risk_service.presentation.mapper.RiskMapper;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

/** Endpoints du catalogue REST du Decline Risk Service (rapport, tableau 31). */
@RestController
@Validated
public class RiskAssessmentController {

    private final RiskAssessmentService riskAssessmentService;
    private final RiskMapper riskMapper;

    public RiskAssessmentController(RiskAssessmentService riskAssessmentService, RiskMapper riskMapper) {
        this.riskAssessmentService = riskAssessmentService;
        this.riskMapper = riskMapper;
    }

    /** Appelé par change-analysis-service avec les indicateurs d'une analyse. */
    @PostMapping("/internal/risk-assessments")
    public ResponseEntity<ApiResponse<RiskEvaluationResultDTO>> evaluate(@Valid @RequestBody RiskAssessmentRequestDTO request) {
        RiskEvaluationResultDTO result = riskMapper.toResult(riskAssessmentService.evaluate(riskMapper.toCommand(request)));
        String message = result.evaluatedCount() + " arbre(s) évalué(s), " + result.skipped().size() + " ignoré(s)";
        return ResponseEntity.status(HttpStatus.CREATED).body(ApiResponse.success(message, result));
    }

    @GetMapping("/api/trees/{treeId}/risk-assessments")
    public ApiResponse<List<RiskAssessmentResponseDTO>> treeHistory(@PathVariable UUID treeId) {
        return ApiResponse.success("Historique des risques de l'arbre",
                riskAssessmentService.treeHistory(treeId).stream().map(riskMapper::toResponse).toList());
    }

    @GetMapping("/api/parcels/{parcelId}/risk-assessments")
    public ApiResponse<List<RiskAssessmentResponseDTO>> parcelRisks(@PathVariable UUID parcelId) {
        return ApiResponse.success("Risques courants de la parcelle",
                riskAssessmentService.parcelRisks(parcelId).stream().map(riskMapper::toResponse).toList());
    }

    /** Liste priorisée des arbres à inspecter, lue par field-inspection-service. */
    @GetMapping("/internal/inspection-candidates")
    public ApiResponse<List<InspectionCandidateDTO>> inspectionCandidates(
            @RequestParam(required = false) UUID parcelId,
            @RequestParam(defaultValue = "100") @Min(1) @Max(1000) int limit) {
        return ApiResponse.success("Arbres à inspecter",
                riskAssessmentService.inspectionCandidates(parcelId, limit).stream().map(riskMapper::toCandidate).toList());
    }
}
