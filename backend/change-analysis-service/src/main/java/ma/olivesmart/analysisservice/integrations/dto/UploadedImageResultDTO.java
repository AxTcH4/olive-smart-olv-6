package ma.olivesmart.analysisservice.integrations.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

import java.util.Map;

/** Image drone enregistrée par l'Image Processing Worker : chemin géoréférencé et emprise WGS 84. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record UploadedImageResultDTO(String imageReference, Map<String, Object> footprint, Integer widthPx,
                                     Integer heightPx, Double gsdM, String crs, String georeferencing) {
}
