export type ApiMode = "mock" | "real";

/** Mock mode is opt-in only: anything other than "mock" talks to the Gateway. */
export const API_MODE: ApiMode =
  process.env.NEXT_PUBLIC_API_MODE === "mock" ? "mock" : "real";

/** Public base URL of the API Gateway (never an individual service). */
export const GATEWAY_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8080"
).replace(/\/+$/, "");

/** Base map. The sprint documentation does not name a tile provider. */
export const TILE_URL =
  process.env.NEXT_PUBLIC_MAP_TILE_URL ||
  "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
