package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.util.Map;
import java.util.UUID;

public record ObservationDTO(UUID observationId, Centroid centroid, Map<String, Object> crownGeometry,
                             Double crownArea, Map<String, Double> vegetationIndices) {

    public record Centroid(double x, double y, String crs) {
    }
}
