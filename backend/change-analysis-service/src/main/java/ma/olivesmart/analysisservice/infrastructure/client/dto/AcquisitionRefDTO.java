package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.time.LocalDate;
import java.util.UUID;

public record AcquisitionRefDTO(UUID acquisitionId, LocalDate acquisitionDate, String source,
                                String sourceReference, String imageReference) {
}
