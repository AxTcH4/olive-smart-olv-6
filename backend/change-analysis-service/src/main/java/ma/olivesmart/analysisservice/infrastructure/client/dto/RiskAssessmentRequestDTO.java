package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

/** Corps de POST /internal/risk-assessments (RiskAssessmentDTO du rapport, section 5.3). */
public record RiskAssessmentRequestDTO(UUID analysisJobId, UUID parcelId, LocalDate analysisDate, List<Indicator> indicators) {

    public record Indicator(UUID treeId, Double changeScore, Double crownAreaVariation, Double vegetationVariation,
                            Boolean reliable, String qualityStatus) {
    }
}
