package ma.olivesmart.userservice.presentation.dto;

import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;

import java.util.List;

public record GeoJsonPolygon(
        @NotNull @Pattern(regexp = "Polygon", message = "type must be Polygon") String type,
        @NotNull List<List<List<Double>>> coordinates) {
}