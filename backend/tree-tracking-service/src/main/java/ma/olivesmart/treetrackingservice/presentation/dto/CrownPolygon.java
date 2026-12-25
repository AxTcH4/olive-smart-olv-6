package ma.olivesmart.treetrackingservice.presentation.dto;

import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;

import java.util.List;

public record CrownPolygon(
        @NotNull @Pattern(regexp = "Polygon") String type,
        @NotNull List<List<List<Double>>> coordinates) {
}