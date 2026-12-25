package ma.olivesmart.analysisservice.presentation.dto;

import jakarta.validation.constraints.NotNull;
import ma.olivesmart.analysisservice.domain.AnalysisStatus;

/** Corps de POST /internal/tree-changes/jobs/{jobId}/complete : fin de traitement signalée par un composant interne. */
public record CompleteAnalysisJobRequest(
        @NotNull AnalysisStatus status,
        String failureCode,
        String statusMessage
) {
}
