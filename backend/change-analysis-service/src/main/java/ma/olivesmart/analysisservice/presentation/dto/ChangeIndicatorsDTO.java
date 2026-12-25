package ma.olivesmart.analysisservice.presentation.dto;

import java.time.Instant;
import java.util.UUID;

/** ChangeIndicatorsDTO du rapport (section 5.3), avec la décision des garde-fous du modèle. */
public record ChangeIndicatorsDTO(
        UUID jobId,
        UUID treeId,
        Double crownAreaVariation,
        Double vegetationVariation,
        Double changeScore,
        Instant computedAt,
        String qualityStatus,
        Boolean reliable
) {
}
