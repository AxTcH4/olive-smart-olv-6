"use client";

import L from "leaflet";
import "@geoman-io/leaflet-geoman-free";
import "leaflet/dist/leaflet.css";
import "@geoman-io/leaflet-geoman-free/dist/leaflet-geoman.css";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { SATELLITE_ATTRIBUTION, SATELLITE_TILE_URL } from "@/lib/config";
import type { LiveGap, LiveTree } from "@/lib/api/live";
import { cn } from "@/lib/utils";
import { STATE_COLORS } from "./colors";
import type { PolygonGeometry } from "@/types/domain";

// Carré centré sur (lat, lon), de demi-côté halfM mètres : les arbres sont dessinés en carrés, pas en cercles.
function squareBounds(lat: number, lon: number, halfM: number): L.LatLngBoundsExpression {
  const dLat = halfM / 111_320;
  const dLon = halfM / (111_320 * Math.cos((lat * Math.PI) / 180));
  return [
    [lat - dLat, lon - dLon],
    [lat + dLat, lon + dLon],
  ];
}

export interface SatelliteMapProps {
  /** Parcel outline to show (and to edit when drawing is enabled). */
  parcel?: PolygonGeometry | null;
  onParcelChange?: (geometry: PolygonGeometry | null) => void;
  drawing?: boolean;
  trees?: LiveTree[];
  gaps?: LiveGap[];
  /** Ground footprint of the current drone photo. */
  footprint?: PolygonGeometry | null;
  selectedId?: string | null;
  onSelect?: (id: string) => void;
  /** Changing this value moves the map to the point. */
  flyTo?: { lat: number; lon: number; zoom?: number; key: number } | null;
  className?: string;
}

const text = (value: string) =>
  document.createTextNode(value) as unknown as HTMLElement;
const toLatLngs = (g: PolygonGeometry) =>
  g.coordinates.map((ring) =>
    ring.slice(0, -1).map(([lng, lat]) => L.latLng(lat, lng)),
  );

export default function SatelliteMap({
  parcel,
  onParcelChange,
  drawing = false,
  trees,
  gaps,
  footprint,
  selectedId,
  onSelect,
  flyTo,
  className,
}: SatelliteMapProps) {
  const container = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<L.Map | null>(null);
  const emit = useEffectEvent((g: PolygonGeometry | null) =>
    onParcelChange?.(g),
  );
  const select = useEffectEvent((id: string) => onSelect?.(id));
  const initialParcel = useEffectEvent(() => parcel);

  // Map, satellite layer and drawing tools.
  useEffect(() => {
    const instance = L.map(container.current!, {
      center: [33.8884, -5.4228],
      zoom: 17,
      maxZoom: 20,
      preferCanvas: true,
    });
    L.tileLayer(SATELLITE_TILE_URL, {
      maxZoom: 20,
      maxNativeZoom: 18,
      attribution: SATELLITE_ATTRIBUTION,
    }).addTo(instance);
    L.control.scale({ imperial: false }).addTo(instance);

    if (drawing) {
      let current: L.Polygon | null = null;
      const publish = () =>
        emit(
          current ? (current.toGeoJSON().geometry as PolygonGeometry) : null,
        );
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
      instance.pm.setPathOptions({
        color: "#ffffff",
        weight: 2,
        fillOpacity: 0.05,
      });
      // Polygone libre : autant de points que voulu, terminé par un double-clic (ou un clic sur le premier point).
      instance.pm.setGlobalOptions({ allowSelfIntersection: false, finishOn: "dblclick", snappable: true });
      instance.pm.addControls({
        position: "topleft",
        drawMarker: false,
        drawCircleMarker: false,
        drawPolyline: false,
        drawRectangle: true,
        drawPolygon: true,
        drawCircle: false,
        drawText: false,
        editMode: true,
        dragMode: false,
        cutPolygon: false,
        removalMode: true,
        rotateMode: false,
      });
      instance.on("pm:create", (event) => {
        current?.remove();
        adopt(event.layer as L.Polygon);
        publish();
      });
      const value = initialParcel();
      if (value) {
        const layer = L.polygon(toLatLngs(value), {
          color: "#ffffff",
          weight: 2,
          fillOpacity: 0.05,
        }).addTo(instance);
        adopt(layer);
        instance.fitBounds(layer.getBounds(), {
          padding: [30, 30],
          animate: false,
        });
      }
    }
    setMap(instance);
    return () => {
      instance.stop();
      instance.remove();
      setMap(null);
    };
  }, [drawing]);

  // Parcel shown without drawing tools (drone mode, or a saved parcel).
  useEffect(() => {
    if (!map || drawing || !parcel) return;
    const layer = L.polygon(toLatLngs(parcel), {
      color: "#ffffff",
      weight: 2,
      fillOpacity: 0.05,
      pmIgnore: true,
    }).addTo(map);
    map.fitBounds(layer.getBounds(), { padding: [30, 30], animate: false });
    return () => {
      layer.remove();
    };
  }, [map, drawing, parcel]);

  // Trees and empty planting spots.
  useEffect(() => {
    if (!map) return;
    const group = L.featureGroup().addTo(map);
    trees?.forEach((t) => {
      const state = t.state ?? "PENDING";
      const selected = t.id === selectedId;
      L.rectangle(squareBounds(t.lat, t.lon, Math.max(t.radiusM, 0.8)), {
        color: selected ? "#ffffff" : STATE_COLORS[state],
        weight: selected ? 3 : 1.5,
        fillColor: STATE_COLORS[state],
        fillOpacity: state === "PENDING" ? 0.15 : 0.35,
        pmIgnore: true,
      })
        .bindTooltip(text(t.id))
        .on("click", () => select(t.id))
        .addTo(group);
    });
    gaps?.forEach((g) => {
      L.rectangle(squareBounds(g.lat, g.lon, g.id === selectedId ? 1.6 : 1), {
        color: STATE_COLORS.MISSING,
        weight: 2,
        dashArray: "2 3",
        fillOpacity: 0,
        pmIgnore: true,
      })
        .bindTooltip(text(g.tooltip ?? "Emplacement vide"))
        .on("click", () => select(g.id))
        .addTo(group);
    });
    return () => {
      group.remove();
    };
  }, [map, trees, gaps, selectedId]);

  // Drone photo footprint.
  useEffect(() => {
    if (!map || !footprint) return;
    const layer = L.polygon(toLatLngs(footprint), {
      color: "#ffd43b",
      weight: 2,
      fillOpacity: 0.08,
      pmIgnore: true,
    }).addTo(map);
    return () => {
      layer.remove();
    };
  }, [map, footprint]);

  useEffect(() => {
    if (map && flyTo)
      map.flyTo(
        [flyTo.lat, flyTo.lon],
        flyTo.zoom ?? Math.max(map.getZoom(), 19),
        { duration: 0.6 },
      );
  }, [map, flyTo]);

  return (
    <div
      ref={container}
      className={cn("h-[560px] w-full rounded-lg border", className)}
    />
  );
}
