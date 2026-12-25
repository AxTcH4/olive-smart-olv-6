package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.util.Map;
import java.util.UUID;

/** Parcelle lue dans user-service ; geometry est un Polygon GeoJSON en WGS 84. */
public record ParcelDTO(UUID id, UUID userId, String name, Map<String, Object> geometry) {
}
