package ma.olivesmart.treetrackingservice.domain.model;

import ma.olivesmart.treetrackingservice.domain.exception.InvalidObservationException;
import org.locationtech.jts.geom.*;
import org.locationtech.jts.io.ParseException;
import org.locationtech.jts.io.WKTReader;

import java.util.List;

public record CrownGeometry(Polygon polygon) {

    public static CrownGeometry fromCoordinates(List<List<List<Double>>> rings) {
        if (rings == null || rings.size() != 1 || rings.get(0) == null || rings.get(0).size() < 4) {
            throw new InvalidObservationException("Crown must be one ring of at least 4 points");
        }
        List<List<Double>> ring = rings.get(0);
        Coordinate[] coords = new Coordinate[ring.size()];
        for (int i = 0; i < coords.length; i++) {
            List<Double> p = ring.get(i);
            if (p == null || p.size() < 2 || p.get(0) == null || p.get(1) == null
                    || Math.abs(p.get(0)) > 180 || Math.abs(p.get(1)) > 90) {
                throw new InvalidObservationException("Each point must be a valid [longitude, latitude]");
            }
            coords[i] = new Coordinate(p.get(0), p.get(1));
        }
        if (!coords[0].equals2D(coords[coords.length - 1])) {
            throw new InvalidObservationException("Crown ring must be closed");
        }
        Polygon polygon = new GeometryFactory().createPolygon(coords);
        if (!polygon.isValid() || polygon.getArea() == 0) {
            throw new InvalidObservationException("Invalid crown polygon");
        }
        return new CrownGeometry(polygon);
    }

    public static CrownGeometry fromWkt(String wkt) {
        try {
            return new CrownGeometry((Polygon) new WKTReader().read(wkt));
        } catch (ParseException e) {
            throw new IllegalStateException("Stored geometry is corrupted", e);
        }
    }

    public double iou(CrownGeometry other) {
        double inter = polygon.intersection(other.polygon).getArea();
        double union = polygon.getArea() + other.polygon.getArea() - inter;
        return union == 0 ? 0 : inter / union;
    }

    public double distanceMeters(CrownGeometry other) {
        Point a = polygon.getCentroid();
        Point b = other.polygon.getCentroid();
        double dx = (a.getX() - b.getX()) * 111_320.0 * Math.cos(Math.toRadians(a.getY()));
        double dy = (a.getY() - b.getY()) * 110_540.0;
        return Math.hypot(dx, dy);
    }
}