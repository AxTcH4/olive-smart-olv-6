package ma.olivesmart.treetrackingservice.presentation.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;

import java.time.LocalDate;
import java.util.List;

public record TrackingRequest(
        @NotNull Long parcelId,
        @NotNull LocalDate acquisitionDate,
        @NotEmpty List<@NotNull @Valid CrownPolygon> crowns) {
}