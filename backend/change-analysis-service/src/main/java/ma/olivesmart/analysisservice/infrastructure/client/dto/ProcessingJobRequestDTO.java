package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.util.List;
import java.util.Map;
import java.util.UUID;

/** Corps de POST /processing/jobs/{jobId} (Image Processing Worker). */
public record ProcessingJobRequestDTO(UUID parcelId, Map<String, Object> parcelGeometry, List<AcquisitionRefDTO> acquisitions) {
}
