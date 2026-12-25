package ma.olivesmart.analysisservice.presentation.dto;

import jakarta.validation.constraints.NotNull;

import java.time.LocalDate;
import java.util.UUID;

/** Corps de POST /api/tree-changes/jobs (rapport, section 5.3). */
public record CreateAnalysisJobRequest(
        @NotNull UUID parcelId,
        @NotNull LocalDate dateFrom,
        @NotNull LocalDate dateTo
) {
}
