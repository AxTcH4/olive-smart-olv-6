package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.util.List;
import java.util.UUID;

public record ChangeDetectionResultDTO(UUID jobId, String modelVersion, Double threshold,
                                       List<TreeIndicators> indicators, List<String> warnings) {

    public record TreeIndicators(UUID treeId, UUID fromAcquisitionId, UUID toAcquisitionId, Double changeScore,
                                 Double crownAreaVariation, Double vegetationVariation, String qualityStatus,
                                 Boolean reliable) {
    }
}
