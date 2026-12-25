package ma.olivesmart.analysisservice.presentation.dto;

import ma.olivesmart.analysisservice.domain.AnalysisStatus;

import java.time.Instant;
import java.time.LocalDate;
import java.util.UUID;

/** AnalysisJobResponse du rapport (section 5.3), complété par le suivi d'exécution. */
public record AnalysisJobResponse(
        UUID jobId,
        UUID parcelId,
        LocalDate dateFrom,
        LocalDate dateTo,
        AnalysisStatus status,
        Instant createdAt,
        Instant startedAt,
        Instant completedAt,
        String failureCode,
        String statusMessage,
        String modelVersion
) {
}
