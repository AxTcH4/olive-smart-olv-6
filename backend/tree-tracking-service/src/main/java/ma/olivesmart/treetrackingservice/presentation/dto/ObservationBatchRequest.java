package ma.olivesmart.treetrackingservice.presentation.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * ObservationBatchRequest (PDF 5.3) as sent by Change Analysis. acquisitionId in the body is optional and, when
 * present, must equal the path. parcelId is OPTIONAL and not part of the PDF batch: it is only needed to register an
 * acquisition that does not exist yet. Unknown properties (e.g. detector) are ignored.
 */
public record ObservationBatchRequest(
        UUID acquisitionId,
        UUID parcelId,
        @NotNull LocalDate acquisitionDate,
        String source,
        String sourceReference,
        String imageReference,
        @NotEmpty List<@NotNull @Valid Observation> observations) {

    /** centroid is accepted and ignored: it is recomputed from the polygon (its CRS is "defined-by-contract", unspecified). */
    public record Observation(
            @NotNull UUID observationId,
            Object centroid,
            @NotNull @Valid CrownPolygon crownGeometry,
            Double crownArea,
            Map<String, Object> vegetationIndices) {
    }
}
