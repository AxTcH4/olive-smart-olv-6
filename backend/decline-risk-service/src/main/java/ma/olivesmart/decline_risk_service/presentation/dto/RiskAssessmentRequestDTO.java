package ma.olivesmart.decline_risk_service.presentation.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;

import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

/** Corps de POST /internal/risk-assessments (RiskAssessmentDTO du rapport, section 5.3). */
public record RiskAssessmentRequestDTO(
        @NotNull UUID analysisJobId,
        UUID parcelId,
        LocalDate analysisDate,
        @NotEmpty List<@Valid ChangeIndicatorDTO> indicators
) {
}
