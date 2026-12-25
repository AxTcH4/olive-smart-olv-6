package ma.olivesmart.analysisservice.infrastructure.client.stub;

import ma.olivesmart.analysisservice.infrastructure.client.ParcelClient;
import ma.olivesmart.analysisservice.infrastructure.client.RemoteApiResponse;
import ma.olivesmart.analysisservice.infrastructure.client.dto.ParcelDTO;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Primary;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.ObjectMapper;

import java.util.Map;
import java.util.UUID;

/**
 * Remplace la lecture des parcelles dans user-service (profil « stub », développement uniquement) :
 * toute parcelle a la géométrie GeoJSON donnée par olivesmart.stub.parcel-geometry.
 */
@Component
@Primary
@Profile("stub")
public class StubParcelClient implements ParcelClient {

    private final Map<String, Object> geometry;

    public StubParcelClient(@Value("${olivesmart.stub.parcel-geometry}") String geometryJson, ObjectMapper objectMapper) {
        this.geometry = objectMapper.readValue(geometryJson, new TypeReference<>() {
        });
    }

    @Override
    public RemoteApiResponse<ParcelDTO> getParcel(UUID parcelId) {
        return new RemoteApiResponse<>(true, "stub", new ParcelDTO(parcelId, null, "Parcelle de démonstration", geometry), null);
    }
}
