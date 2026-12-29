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
  confidence?: number;
  /** Map tooltip; "Emplacement vide" when omitted. */
  tooltip?: string;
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
  grid: {
    regular: boolean;
    regularity?: number;
    rowSpacingM?: number;
    treeSpacingM?: number;
  };
  vegetationThreshold?: number;
  rejectedNotVegetation?: number;
}

export type ParcelEvent =
  | {
      type: "start";
      areaHa: number;
      zoom: number;
      gsdM: number;
      tiles: number;
      source: string;
    }
  | {
      type: "imagery";
      tiles: number;
      coverage: number;
      ms: number;
      metadata: ImageryMetadata | null;
    }
  | {
      type: "trees";
      progress: { done: number; total: number };
      trees: LiveTree[];
    }
  | {
      type: "done";
      trees: Pick<
        LiveTree,
        "id" | "state" | "reasons" | "areaRatio" | "greennessZ"
      >[];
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
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "application/x-ndjson",
  };
  const token = currentAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let response: Response;
  try {
    response = await fetch(`${GATEWAY_URL}${path}`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      signal,
    });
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
    if (response.status === 401) {
      // message de la passerelle en anglais : on garde seulement le message français
      message = "Votre session a peut-être expiré : reconnectez-vous.";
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

export const detectParcel = (
  geometry: PolygonGeometry,
  onEvent: (e: ParcelEvent) => void,
  signal?: AbortSignal,
) =>
  streamNdjson<ParcelEvent>(
    "/api/live/parcel-detection",
    { geometry },
    onEvent,
    signal,
  );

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
  | ({
      type: "frame";
      index: number;
      total: number;
      name: string;
      preview: string;
    } & DroneFrameResult)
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

/** Replays the recorded flight; maxFrames limits the number of photos (all of them when omitted). */
export const replayDemoFlight = (
  onEvent: (e: DroneDemoEvent) => void,
  signal?: AbortSignal,
  maxFrames?: number,
) =>
  streamNdjson<DroneDemoEvent>(
    "/api/live/drone/demo",
    maxFrames ? { maxFrames } : {},
    onEvent,
    signal,
  );

async function postLive<T>(
  path: string,
  body?: BodyInit,
  contentType?: string,
  signal?: AbortSignal,
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (contentType) headers["Content-Type"] = contentType;
  const token = currentAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let response: Response;
  try {
    response = await fetch(`${GATEWAY_URL}${path}`, {
      method: "POST",
      headers,
      body,
      signal,
    });
  } catch {
    throw new ApiRequestError(0, "NETWORK_ERROR", "");
  }
  const envelope = await response.json().catch(() => null);
  if (!response.ok || !envelope?.success) {
    const message =
      response.status === 401
        ? "Votre session a peut-être expiré : reconnectez-vous."
        : (envelope?.message ?? "");
    throw new ApiRequestError(
      response.status,
      envelope?.error?.code ?? "HTTP_ERROR",
      message,
    );
  }
  return envelope.data as T;
}

export const startFlight = () =>
  postLive<{ flightId: string }>("/api/live/drone/flights");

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

// ------------------------------------------------------------------ comparaison de deux dates (Esri Wayback)
export interface ImageryVersion {
  releaseNum: number;
  releaseDate: string;
  title: string;
  captureDate: string | null;
  sensor: string | null;
  provider: string | null;
  resolutionM: number | null;
  accuracyM: number | null;
  sameImageAs: number | null;
}

export interface ImageryVersions {
  versions: ImageryVersion[];
  zoom: number;
  source: string;
}

export type VersionInfo = Omit<ImageryVersion, "title" | "sameImageAs">;

export interface DisappearedTree {
  id: string;
  status: "DISAPPEARED" | "TO_VERIFY";
  /** Position recalée sur l'image récente. */
  lat: number;
  lon: number;
  latBefore: number;
  lonBefore: number;
  scoreBefore: number;
  nearestDetectionAfterM: number | null;
  presenceBefore: number | null;
  presenceAfter: number | null;
  /** Probabilité de disparition du Siamese v2 (null quand la décision vient des règles de contraste). */
  changeProbability?: number | null;
}

export interface ComparisonSummary {
  before: VersionInfo;
  after: VersionInfo;
  yearsBetween: number;
  treesBefore: number;
  treesAfter: number;
  examined: number;
  ignoredEdges: number;
  matched: number;
  presentByImage: number;
  disappeared: number;
  toVerify: number;
  appeared: number;
  disappearedRate: number | null;
  unchangedTilesShare: number;
  matchToleranceM: number;
  shiftM: { east: number; north: number };
  alignmentAmbiguous: boolean;
  /** Qui a tranché : le Siamese v2, ou les règles de contraste (Siamese absent, OpenCV ou recalage ambigu). */
  decision?: "siamese" | "rules";
  /** Seuil de probabilité au-delà duquel le Siamese déclare un arbre disparu. */
  changeThreshold?: number | null;
}

export type ComparisonEvent =
  | {
      type: "start";
      areaHa: number;
      zoom: number;
      gsdM: number;
      tiles: number;
      before: VersionInfo;
      after: VersionInfo;
      source: string;
    }
  | {
      type: "imagery";
      role: "before" | "after";
      version: VersionInfo;
      coverage: number;
      ms: number;
    }
  | { type: "trees"; role: "before" | "after"; count: number }
  | {
      type: "alignment";
      shiftM: { east: number; north: number };
      method: string;
      imageCorrelation: number | null;
      matchedTrees: number;
      matchRate: number;
      ambiguous: boolean;
    }
  | {
      type: "done";
      disappeared: DisappearedTree[];
      toVerify: DisappearedTree[];
      warnings: string[];
      summary: ComparisonSummary;
      timings: { detectionMs: number; decisionMs?: number; totalMs: number };
      detector: string;
    }
  | { type: "error"; code: string; message: string };

/** Versions of the satellite basemap where the image changed at this point, with the real capture date. */
export async function imageryVersions(
  lat: number,
  lon: number,
  signal?: AbortSignal,
): Promise<ImageryVersions> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = currentAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let response: Response;
  try {
    response = await fetch(
      `${GATEWAY_URL}/api/live/imagery-versions?lat=${lat}&lon=${lon}`,
      { headers, signal },
    );
  } catch {
    throw new ApiRequestError(0, "NETWORK_ERROR", "");
  }
  const envelope = await response.json().catch(() => null);
  if (!response.ok || !envelope?.success) {
    const message =
      response.status === 401
        ? "Votre session a peut-être expiré : reconnectez-vous."
        : (envelope?.message ?? "");
    throw new ApiRequestError(
      response.status,
      envelope?.error?.code ?? "HTTP_ERROR",
      message,
    );
  }
  return envelope.data as ImageryVersions;
}

/** Compares two dates on the parcel; without versions, the oldest and the newest distinct images. */
export const compareParcel = (
  geometry: PolygonGeometry,
  versions: [number, number] | null,
  onEvent: (e: ComparisonEvent) => void,
  signal?: AbortSignal,
) =>
  streamNdjson<ComparisonEvent>(
    "/api/live/parcel-comparison",
    versions ? { geometry, versions } : { geometry },
    onEvent,
    signal,
  );
