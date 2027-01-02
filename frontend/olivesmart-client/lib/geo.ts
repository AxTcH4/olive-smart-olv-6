import type { PolygonGeometry } from "@/types/domain";

/** Surface d'un polygone en hectares (approximation sphérique, suffisante à l'échelle d'une parcelle). */
export function areaHa(geometry: PolygonGeometry): number {
  const ring = geometry.coordinates[0] ?? [];
  if (ring.length < 4) return 0;
  const R = 6_371_008.8;
  const rad = Math.PI / 180;
  let sum = 0;
  for (let i = 0; i < ring.length - 1; i++) {
    const [lon1, lat1] = ring[i];
    const [lon2, lat2] = ring[i + 1];
    sum += (lon2 - lon1) * rad * (2 + Math.sin(lat1 * rad) + Math.sin(lat2 * rad));
  }
  return Math.abs((sum * R * R) / 2) / 10_000;
}

/** Arrondi lisible d'une surface : 2 décimales sous 10 ha, 1 au-delà. */
export function roundHa(ha: number): number {
  return ha < 10 ? Math.round(ha * 100) / 100 : Math.round(ha * 10) / 10;
}
