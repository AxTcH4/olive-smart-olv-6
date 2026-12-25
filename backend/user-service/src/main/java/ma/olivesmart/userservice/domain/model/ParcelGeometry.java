package ma.olivesmart.userservice.domain.model;

import ma.olivesmart.userservice.domain.exception.InvalidParcelException;
import org.locationtech.jts.geom.Coordinate;
import org.locationtech.jts.geom.GeometryFactory;
import org.locationtech.jts.geom.Point;
import org.locationtech.jts.geom.Polygon;
import org.locationtech.jts.geom.PrecisionModel;
import org.locationtech.jts.io.ParseException;
import org.locationtech.jts.io.WKTReader;

import java.util.ArrayList;
import java.util.List;

public record ParcelGeometry(String wkt, double areaHectares,
                             double centroidLongitude, double centroidLatitude) {

    private static final GeometryFactory FACTORY = new GeometryFactory(new PrecisionModel(), 4326);

    public static ParcelGeometry fromGeoJsonCoordinates(List<List<List<Double>>> coordinates) {
        if (coordinates == null || coordinates.size() != 1) {
            throw new InvalidParcelException("Polygon must have exactly one ring (holes are not supported)");
        }
        List<List<Double>> ring = coordinates.get(0);
        if (ring == null || ring.size() < 4) {
            throw new InvalidParcelException("Polygon ring needs at least 4 points");
        }

        Coordinate[] coords = new Coordinate[ring.size()];
        for (int i = 0; i < ring.size(); i++) {
            List<Double> point = ring.get(i);
            if (point == null || point.size() < 2 || point.get(0) == null || point.get(1) == null) {
                throw new InvalidParcelException("Each point must be [longitude, latitude]");
            }
            double lon = point.get(0);
            double lat = point.get(1);
            if (lon < -180 || lon > 180 || lat < -90 || lat > 90) {
                throw new InvalidParcelException("Coordinates out of range: longitude in [-180,180], latitude in [-90,90]");
            }
            coords[i] = new Coordinate(lon, lat);
        }
        if (!coords[0].equals2D(coords[coords.length - 1])) {
            throw new InvalidParcelException("Polygon ring must be closed: the first point must be repeated at the end");
        }

        Polygon polygon;
        try {
            polygon = FACTORY.createPolygon(coords);
        } catch (IllegalArgumentException e) {
            throw new InvalidParcelException("Invalid polygon geometry");
        }
        if (!polygon.isValid() || polygon.getArea() == 0) {
            throw new InvalidParcelException("Invalid polygon: self-intersection or zero area");
        }

        Point centroid = polygon.getCentroid();
        return new ParcelGeometry(polygon.toText(),
                areaHectares(coords, centroid.getY()), centroid.getX(), centroid.getY());
    }

    public static List<List<List<Double>>> coordinatesOf(String wkt) {
        try {
            Polygon polygon = (Polygon) new WKTReader(FACTORY).read(wkt);
            List<List<Double>> ring = new ArrayList<>();
            for (Coordinate c : polygon.getExteriorRing().getCoordinates()) {
                ring.add(List.of(c.x, c.y));
            }
            return List.of(ring);
        } catch (ParseException e) {
            throw new IllegalStateException("Stored geometry is corrupted", e);
        }
    }

    // Surface approchée (projection locale en mètres) puis conversion en hectares
    private static double areaHectares(Coordinate[] ring, double referenceLatitude) {
        double kx = 111_320.0 * Math.cos(Math.toRadians(referenceLatitude));
        double ky = 110_540.0;
        double sum = 0;
        for (int i = 0; i < ring.length - 1; i++) {
            double x1 = ring[i].x * kx;
            double y1 = ring[i].y * ky;
            double x2 = ring[i + 1].x * kx;
            double y2 = ring[i + 1].y * ky;
            sum += x1 * y2 - x2 * y1;
        }
        return Math.abs(sum) / 2.0 / 10_000.0;
    }
}