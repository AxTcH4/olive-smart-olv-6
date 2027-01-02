"use client";

import L from "leaflet";
import "@geoman-io/leaflet-geoman-free";
import "leaflet/dist/leaflet.css";
import "@geoman-io/leaflet-geoman-free/dist/leaflet-geoman.css";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { SATELLITE_ATTRIBUTION, SATELLITE_TILE_URL } from "@/lib/config";
import { cn } from "@/lib/utils";
import type { PolygonGeometry } from "@/types/domain";

export interface MapShape {
  id: string;
  name: string;
  geometry: PolygonGeometry;
}

export interface MapPoint {
  id: string;
  latitude: number;
  longitude: number;
  label: string;
  color?: string;
}

export interface LeafletMapProps {
  shapes?: MapShape[];
  points?: MapPoint[];
  /** Enables drawing, editing and removal of a single parcel polygon. */
  editable?: { value?: PolygonGeometry; onChange: (geometry: PolygonGeometry | null) => void };
  className?: string;
}

const STROKE = "#3f6b2a";
// Fond satellite, comme la vue d'ensemble et la détection en direct : les couronnes restent visibles.
const OUTLINE = "#ffffff";
// Text is passed as a node so that labels are never interpreted as HTML.
const text = (value: string) => document.createTextNode(value) as unknown as HTMLElement;
const toLatLngs = (geometry: PolygonGeometry) =>
  geometry.coordinates.map((ring) => ring.slice(0, -1).map(([lng, lat]) => L.latLng(lat, lng)));

export default function LeafletMap({ shapes, points, editable, className }: LeafletMapProps) {
  const container = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<L.Map | null>(null);
  const isEditable = !!editable;
  const initialValue = useEffectEvent(() => editable?.value);
  const emit = useEffectEvent((geometry: PolygonGeometry | null) => editable?.onChange(geometry));

  useEffect(() => {
    const instance = L.map(container.current!, { center: [31.628, -9.611], zoom: 15 });
    L.tileLayer(SATELLITE_TILE_URL, {
      maxZoom: 20,
      maxNativeZoom: 18,
      attribution: SATELLITE_ATTRIBUTION,
    }).addTo(instance);

    if (isEditable) {
      let current: L.Polygon | null = null;
      const publish = () =>
        emit(current ? (current.toGeoJSON().geometry as PolygonGeometry) : null);
      const adopt = (layer: L.Polygon) => {
        current = layer;
        layer.on("pm:edit pm:dragend", publish);
        layer.on("pm:remove", () => {
          if (current !== layer) return;
          current = null;
          publish();
        });
      };

      instance.pm.setLang("fr");
      instance.pm.setPathOptions({ color: OUTLINE });
      instance.pm.setGlobalOptions({ allowSelfIntersection: false });
      instance.pm.addControls({
        position: "topleft",
        drawMarker: false,
        drawCircleMarker: false,
        drawPolyline: false,
        drawRectangle: false,
        drawPolygon: true,
        drawCircle: false,
        drawText: false,
        editMode: true,
        dragMode: false,
        cutPolygon: false,
        removalMode: true,
        rotateMode: false,
      });
      // `null`, not `undefined`, on removal: React Hook Form ignores `undefined`.
      // A parcel has one contour: a new drawing replaces the previous one.
      instance.on("pm:create", (event) => {
        current?.remove();
        adopt(event.layer as L.Polygon);
        publish();
      });

      const value = initialValue();
      if (value) {
        const layer = L.polygon(toLatLngs(value), { color: OUTLINE, weight: 2, fillOpacity: 0.05 }).addTo(instance);
        adopt(layer);
        instance.fitBounds(layer.getBounds(), { padding: [30, 30], animate: false });
      }
    }

    setMap(instance);
    return () => {
      // Pending animations would otherwise run against a removed map.
      instance.stop();
      instance.remove();
      setMap(null);
    };
  }, [isEditable]);

  useEffect(() => {
    if (!map) return;
    const group = L.featureGroup().addTo(map);
    shapes?.forEach((shape) => {
      L.polygon(toLatLngs(shape.geometry), { color: OUTLINE, weight: 2, fillOpacity: 0.05, pmIgnore: true })
        .bindTooltip(text(shape.name))
        .addTo(group);
    });
    points?.forEach((point) => {
      // Arbre dessiné en carré, comme dans la détection en direct.
      L.marker([point.latitude, point.longitude], {
        icon: L.divIcon({
          className: "",
          html: `<span style="display:block;width:9px;height:9px;background:${point.color ?? STROKE};border:1px solid #fff;box-shadow:0 0 0 1px rgba(0,0,0,.25)"></span>`,
          iconSize: [9, 9],
          iconAnchor: [4.5, 4.5],
        }),
        keyboard: false,
        pmIgnore: true,
      })
        .bindTooltip(text(point.label))
        .addTo(group);
    });
    if (group.getLayers().length) map.fitBounds(group.getBounds(), { padding: [30, 30], maxZoom: 18, animate: false });
    return () => {
      group.remove();
    };
  }, [map, shapes, points]);

  return (
    <div
      ref={container}
      role="region"
      aria-label="Carte"
      className={cn("isolate h-96 w-full rounded-lg border", className)}
    />
  );
}
