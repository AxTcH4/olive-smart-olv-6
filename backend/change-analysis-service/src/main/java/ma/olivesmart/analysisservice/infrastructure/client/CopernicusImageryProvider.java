package ma.olivesmart.analysisservice.infrastructure.client;

import ma.olivesmart.analysisservice.domain.exception.AnalysisFailureException;
import ma.olivesmart.analysisservice.infrastructure.client.dto.AcquisitionCandidate;
import ma.olivesmart.analysisservice.infrastructure.config.ImageryProperties;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import tools.jackson.databind.JsonNode;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.*;

/**
 * Recherche des scènes Sentinel-2 L2A dans le catalogue STAC public du Copernicus Data Space.
 * Une seule scène est gardée par jour. Attention : à 10 m par pixel, Sentinel-2 ne distingue pas
 * les couronnes d'oliviers ; le worker refuse ces images (INCOMPATIBLE_RESOLUTION).
 */
@Component
@ConditionalOnProperty(prefix = "olivesmart.imagery", name = "provider", havingValue = "copernicus")
public class CopernicusImageryProvider implements ImageryProviderClient {

    private final ImageryProperties.Copernicus properties;
    private final RestClient restClient;

    public CopernicusImageryProvider(ImageryProperties imageryProperties, RestClient.Builder builder) {
        this.properties = imageryProperties.getCopernicus();
        this.restClient = builder.build();
    }

    @Override
    public List<AcquisitionCandidate> findAcquisitions(Map<String, Object> parcelGeometry, LocalDate dateFrom, LocalDate dateTo) {
        Map<String, Object> body = Map.of(
                "collections", List.of(properties.getCollection()),
                "intersects", parcelGeometry,
                "datetime", dateFrom + "T00:00:00Z/" + dateTo + "T23:59:59Z",
                "limit", properties.getMaxResults(),
                "filter-lang", "cql2-json",
                "filter", Map.of("op", "<=", "args", List.of(Map.of("property", "eo:cloud_cover"), properties.getMaxCloudCover())),
                "sortby", List.of(Map.of("field", "properties.datetime", "direction", "asc")),
                "fields", Map.of("include", List.of("id", "properties.datetime"), "exclude", List.of("assets", "links", "geometry")));
        JsonNode response;
        try {
            response = restClient.post().uri(properties.getStacUrl())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(body)
                    .retrieve()
                    .body(JsonNode.class);
        } catch (RestClientException e) {
            throw new AnalysisFailureException("COPERNICUS_UNAVAILABLE", "Catalogue Copernicus injoignable : " + e.getMessage());
        }
        Map<LocalDate, AcquisitionCandidate> byDay = new TreeMap<>();
        if (response != null) {
            for (JsonNode feature : response.path("features")) {
                LocalDate day = OffsetDateTime.parse(feature.path("properties").path("datetime").asString()).toLocalDate();
                byDay.putIfAbsent(day, new AcquisitionCandidate("SENTINEL2", feature.path("id").asString(), day, null));
            }
        }
        return new ArrayList<>(byDay.values());
    }
}
