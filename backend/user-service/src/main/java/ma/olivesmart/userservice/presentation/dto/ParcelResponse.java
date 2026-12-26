package ma.olivesmart.userservice.presentation.dto;

import ma.olivesmart.userservice.domain.model.Parcel;
import ma.olivesmart.userservice.domain.model.ParcelGeometry;

import java.time.Instant;

public record ParcelResponse(
        java.util.UUID id,
        java.util.UUID ownerId,
        String name,
        String description,
        GeoJsonPolygon geometry,
        double areaHectares,
        double centroidLongitude,
        double centroidLatitude,
        Instant createdAt,
        Instant updatedAt) {

    public static ParcelResponse from(Parcel p) {
        return new ParcelResponse(
                p.getPublicId(), p.getOwnerPublicId(), p.getName(), p.getDescription(),
                new GeoJsonPolygon("Polygon", ParcelGeometry.coordinatesOf(p.getGeometryWkt())),
                p.getAreaHectares(), p.getCentroidLongitude(), p.getCentroidLatitude(),
                p.getCreatedAt(), p.getUpdatedAt());
    }
}