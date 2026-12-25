package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.util.List;
import java.util.UUID;

public record ProcessingResultDTO(UUID jobId, List<ObservationBatchDTO> batches, List<String> warnings) {
}
