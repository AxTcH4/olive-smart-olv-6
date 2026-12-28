/**
 * Live detection (workers behind the Gateway, `/api/live/**`). Answers are NDJSON streams: one JSON event per line,
 * read as they arrive so that trees appear on the map while the computation runs.
 */
import { GATEWAY_URL } from "@/lib/config";
import type { PolygonGeometry } from "@/types/domain";
import { ApiRequestError } from "./errors";
import "./gateway"; // registers the access-token provider
import { currentAccessToken } from "./http";

export type LiveTreeState = "VIGOROUS" | "WATCH" | "WEAK" | "UNKNOWN";

export interface LiveTree {
  id: string;
  lat: number;
  lon: number;
  areaM2: number;
  radiusM: number;
  greenness: number;
  score: number;
  state?: LiveTreeState;
  reasons?: string[];
  areaRatio?: number | null;
  greennessZ?: number | null;
}

export interface LiveGap {
  id: string;
  lat: number;
  lon: number;
  state: "MISSING";
}

/** Date and source of the satellite image under the parcel (null when the provider does not say). */
export interface ImageryMetadata {
  date: string | null;
  sensor: string | null;
  provider: string | null;
  resolutionM: number | null;
  accuracyM: number | null;
}

export interface ParcelSummary {
  trees: number;
  densityPerHa: number | null;
  counts: Record<LiveTreeState | "MISSING", number>;
  reference: { medianAreaM2: number | null; medianGreenness: number | null };
  grid: { regular: boolean; regularity?: number; rowSpacingM?: number; treeSpacingM?: number };
  vegetationThreshold?: number;
  rejectedNotVegetation?: number;
}

export type ParcelEvent =
  | { type: "start"; areaHa: number; zoom: number; gsdM: number; tiles: number; source: string }
  | { type: "imagery"; tiles: number; coverage: number; ms: number; metadata: ImageryMetadata | null }
  | { type: "trees"; progress: { done: number; total: number }; trees: LiveTree[] }
  | {
      type: "done";
      trees: Pick<LiveTree, "id" | "state" | "reasons" | "areaRatio" | "greennessZ">[];
      gaps: LiveGap[];
      summary: ParcelSummary;
      timings: { detectionMs: number; totalMs: number };
      detector: string;
    }
  | { type: "metadata"; metadata: ImageryMetadata | null }
  | { type: "error"; code: string; message: string };

/** POSTs `body` and calls `onEvent` for every line of the NDJSON answer, as soon as it is received. */
export async function streamNdjson<E>(
  path: string,
  body: unknown,
  onEvent: (event: E) => void,
  signal?: AbortSignal,
): Promise<void> {
  const headers: Record<string, string> = { "Content-Type": "application/json", Accept: "application/x-ndjson" };
  const token = currentAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let response: Response;
  try {
    response = await fetch(`${GATEWAY_URL}${path}`, { method: "POST", headers, body: JSON.stringify(body), signal });
  } catch (error) {
    if ((error as Error).name === "AbortError") return;
    throw new ApiRequestError(0, "NETWORK_ERROR", "");
  }
  if (!response.ok || !response.body) {
    let code = "HTTP_ERROR";
    let message = "";
    try {
      const envelope = await response.json();
      code = envelope?.error?.code ?? code;
      message = envelope?.message ?? "";
    } catch {
      // non-JSON body
    }
    throw new ApiRequestError(response.status, code, message);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      let newline = buffer.indexOf("\n");
      while (newline >= 0) {
        const line = buffer.slice(0, newline).trim();
        buffer = buffer.slice(newline + 1);
        if (line) onEvent(JSON.parse(line) as E);
        newline = buffer.indexOf("\n");
      }
    }
    if (buffer.trim()) onEvent(JSON.parse(buffer) as E);
  } catch (error) {
    if ((error as Error).name !== "AbortError") throw error;
  }
}

export const detectParcel = (geometry: PolygonGeometry, onEvent: (e: ParcelEvent) => void, signal?: AbortSignal) =>
  streamNdjson<ParcelEvent>("/api/live/parcel-detection", { geometry }, onEvent, signal);

// ------------------------------------------------------------------------------------------------- drone
export interface DroneFrameResult {
  width: number;
  height: number;
  boxes: { box: [number, number, number, number]; score: number }[];
  count: number;
  detectionMs: number;
  gsdCm: number | null;
  warning: string | null;
  georeferenced: boolean;
  footprint?: PolygonGeometry;
  pose?: { lat: number; lon: number; heightM: number; yawDeg: number };
  alignmentM?: { east: number; north: number } | null;
  newTrees?: number;
  flight?: { id: string; frames: number; trees: number };
  trees?: (LiveTree & { views?: number })[];
}

export type DroneDemoEvent =
  | { type: "start"; frames: number; flightId: string }
  | ({ type: "frame"; index: number; total: number; name: string; preview: string } & DroneFrameResult)
  | {
      type: "done";
      frames: number;
      trees: number;
      counts: Record<LiveTreeState, number>;
      seenSeveralTimes: number;
      positionSpreadM: { median: number | null; p90: number | null };
      meanDetectionMs: number;
      totalMs: number;
    }
  | { type: "error"; code: string; message: string };

export const replayDemoFlight = (onEvent: (e: DroneDemoEvent) => void, signal?: AbortSignal) =>
  streamNdjson<DroneDemoEvent>("/api/live/drone/demo", {}, onEvent, signal);

async function postLive<T>(path: string, body?: BodyInit, contentType?: string, signal?: AbortSignal): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (contentType) headers["Content-Type"] = contentType;
  const token = currentAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let response: Response;
  try {
    response = await fetch(`${GATEWAY_URL}${path}`, { method: "POST", headers, body, signal });
  } catch {
    throw new ApiRequestError(0, "NETWORK_ERROR", "");
  }
  const envelope = await response.json().catch(() => null);
  if (!response.ok || !envelope?.success) {
    throw new ApiRequestError(response.status, envelope?.error?.code ?? "HTTP_ERROR", envelope?.message ?? "");
  }
  return envelope.data as T;
}

export const startFlight = () => postLive<{ flightId: string }>("/api/live/drone/flights");

/** Sends one image (drone photo, or a frame captured from a video) and returns its detections. */
export function sendFrame(
  image: Blob,
  params: { flightId?: string; gsdCm?: number },
  signal?: AbortSignal,
): Promise<DroneFrameResult> {
  const q = new URLSearchParams();
  if (params.flightId) q.set("flightId", params.flightId);
  if (params.gsdCm) q.set("gsdCm", String(params.gsdCm));
  const query = q.toString();
  return postLive<DroneFrameResult>(
    `/api/live/drone/frames${query ? `?${query}` : ""}`,
    image,
    image.type || "image/jpeg",
    signal,
  );
}
