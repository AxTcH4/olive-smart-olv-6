package ma.olivesmart.analysisservice.dtos;

import java.time.LocalDate;
import java.util.Map;
import java.util.UUID;

/** Image drone enregistree : son emprise devient la parcelle cote client. */
public record UploadedImageResponse(UUID imageId, LocalDate acquisitionDate, Map<String, Object> footprint, Double gsdM,
                                    String georeferencing) {
}
