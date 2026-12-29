export type ApiMode = "mock" | "real";

/** Mock mode is opt-in only: anything other than "mock" talks to the Gateway. */
export const API_MODE: ApiMode =
  process.env.NEXT_PUBLIC_API_MODE === "mock" ? "mock" : "real";

/** Public base URL of the API Gateway (never an individual service). */
export const GATEWAY_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8080"
).replace(/\/+$/, "");

/**
 * Satellite base map of the live detection. It must be the imagery the workers analyse (OLIVESMART_SAT_TILE_URL),
 * so that the trees drawn on the map sit on the crowns the user sees.
 */
export const SATELLITE_TILE_URL =
  process.env.NEXT_PUBLIC_SATELLITE_TILE_URL ||
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
export const SATELLITE_ATTRIBUTION =
  process.env.NEXT_PUBLIC_SATELLITE_ATTRIBUTION || "Imagerie &copy; Esri, Maxar, Earthstar Geographics";

/** Base map. The sprint documentation does not name a tile provider. */
export const TILE_URL =
  process.env.NEXT_PUBLIC_MAP_TILE_URL ||
  "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
