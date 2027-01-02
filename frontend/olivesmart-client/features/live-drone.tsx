"use client";

import { Film, ImageUp, Play, Plane, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ErrorAlert } from "@/components/common";
import { SatelliteMap, STATE_COLORS } from "@/components/live";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
import {
  replayDemoFlight,
  sendFrame,
  startFlight,
  type DroneDemoEvent,
  type DroneFrameResult,
  type LiveTree,
} from "@/lib/api/live";
import { formatNumber, liveTreeState } from "@/lib/labels";
import type { PolygonGeometry } from "@/types/domain";

type Source = "demo" | "photos" | "video";

interface Shown {
  image: string;
  result: DroneFrameResult;
  label: string;
}

interface FlightStats {
  frames: number;
  total?: number;
  trees: number;
  lastMs?: number;
  done?: Extract<DroneDemoEvent, { type: "done" }>;
}

export function DroneMode() {
  const [source, setSource] = useState<Source>("demo");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [shown, setShown] = useState<Shown | null>(null);
  const [trees, setTrees] = useState<LiveTree[]>([]);
  const [footprint, setFootprint] = useState<PolygonGeometry | null>(null);
  const [stats, setStats] = useState<FlightStats>({ frames: 0, trees: 0 });
  const [flyTo, setFlyTo] = useState<{
    lat: number;
    lon: number;
    zoom?: number;
    key: number;
  } | null>(null);
  const [gsdCm, setGsdCm] = useState("");
  const [demoFrames, setDemoFrames] = useState(12);
  const objectUrls = useRef<string[]>([]);
  // libère les images locales affichées (photos et vidéo) quand on change de vol ou quitte la page
  const keepUrl = (url: string) => {
    objectUrls.current.push(url);
    return url;
  };
  useEffect(
    () => () => objectUrls.current.forEach((u) => URL.revokeObjectURL(u)),
    [],
  );
  const abort = useRef<AbortController | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const [videoUrl, setVideoUrl] = useState<string | null>(null);

  useEffect(() => () => abort.current?.abort(), []);

  const reset = () => {
    abort.current?.abort();
    const c = new AbortController();
    abort.current = c;
    setError(null);
    setShown(null);
    setTrees([]);
    setFootprint(null);
    setStats({ frames: 0, trees: 0 });
    return c;
  };

  const onFrame = (
    result: DroneFrameResult,
    image: string,
    label: string,
    first: boolean,
  ) => {
    setShown({ image, result, label });
    if (result.trees) setTrees(result.trees);
    if (result.footprint) setFootprint(result.footprint);
    if (first && result.pose)
      setFlyTo({
        lat: result.pose.lat,
        lon: result.pose.lon,
        zoom: 18,
        key: Date.now(),
      });
    setStats((s) => ({
      ...s,
      frames: s.frames + 1,
      trees: result.flight?.trees ?? s.trees,
      lastMs: result.detectionMs,
    }));
  };

  // Real flight replayed as if it were live.
  const runDemo = async () => {
    const c = reset();
    setRunning(true);
    try {
      await replayDemoFlight(
        (e) => {
          if (e.type === "start")
            setStats({ frames: 0, total: e.frames, trees: 0 });
          else if (e.type === "frame")
            onFrame(
              e,
              e.preview,
              `${e.name} · photo ${e.index}/${e.total}`,
              e.index === 1,
            );
          else if (e.type === "done")
            setStats((s) => ({ ...s, done: e, trees: e.trees }));
          else if (e.type === "error") setError(new Error(e.message));
        },
        c.signal,
        demoFrames,
      );
    } catch (e) {
      setError(e);
    } finally {
      setRunning(false);
    }
  };

  // Drone photos chosen by the user, sent one by one in shooting order.
  const runPhotos = async (files: FileList | null) => {
    if (!files?.length) return;
    const c = reset();
    setRunning(true);
    const list = [...files].sort((a, b) => a.name.localeCompare(b.name));
    objectUrls.current.forEach((u) => URL.revokeObjectURL(u));
    objectUrls.current = [];
    setStats({ frames: 0, total: list.length, trees: 0 });
    try {
      const { flightId } = await startFlight();
      for (const [i, file] of list.entries()) {
        if (c.signal.aborted) break;
        const result = await sendFrame(
          file,
          { flightId, gsdCm: Number(gsdCm) || undefined },
          c.signal,
        );
        onFrame(
          result,
          keepUrl(URL.createObjectURL(file)),
          `${file.name} · photo ${i + 1}/${list.length}`,
          i === 0,
        );
      }
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError(e);
    } finally {
      setRunning(false);
    }
  };

  // Video: a frame is captured while the video plays, sent, and the next one starts when the answer arrives.
  const runVideo = async () => {
    const video = videoRef.current;
    if (!video) return;
    const c = reset();
    setRunning(true);
    const canvas = document.createElement("canvas");
    try {
      await video.play();
      while (!c.signal.aborted && !video.ended) {
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        canvas.getContext("2d")!.drawImage(video, 0, 0);
        const blob = await new Promise<Blob | null>((r) =>
          canvas.toBlob(r, "image/jpeg", 0.85),
        );
        if (!blob) break;
        const image = canvas.toDataURL("image/jpeg", 0.6);
        const t = video.currentTime;
        const result = await sendFrame(
          blob,
          { gsdCm: Number(gsdCm) || undefined },
          c.signal,
        );
        onFrame(
          result,
          image,
          `Vidéo à ${formatNumber(Math.round(t * 10) / 10)} s`,
          false,
        );
      }
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError(e);
    } finally {
      video.pause();
      setRunning(false);
    }
  };

  const stop = () => {
    abort.current?.abort();
    videoRef.current?.pause();
    setRunning(false);
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="flex flex-wrap items-end gap-3 pt-6">
          <div className="inline-flex rounded-md border p-0.5">
            <Button
              size="sm"
              variant={source === "demo" ? "default" : "ghost"}
              aria-pressed={source === "demo"}
              onClick={() => setSource("demo")}
            >
              <Plane /> Vol réel de Meknès
            </Button>
            <Button
              size="sm"
              variant={source === "photos" ? "default" : "ghost"}
              aria-pressed={source === "photos"}
              onClick={() => setSource("photos")}
            >
              <ImageUp /> Mes photos de drone
            </Button>
            <Button
              size="sm"
              variant={source === "video" ? "default" : "ghost"}
              aria-pressed={source === "video"}
              onClick={() => setSource("video")}
            >
              <Film /> Vidéo
            </Button>
          </div>
          {source === "demo" && (
            <>
              <p className="max-w-xl text-sm text-muted-foreground">
                Photos d’un vol réel (DJI Phantom 4 Pro, 61 m, avril 2021,
                OliveTreeCrownsDb, 46 photos au total), rejouées dans l’ordre de
                prise de vue comme si le drone les envoyait en direct (environ 5
                s par photo).
              </p>
              <label className="text-sm">
                <span className="mb-1 block text-muted-foreground">
                  Nombre de photos
                </span>
                <NativeSelect
                  className="h-9 w-28"
                  value={String(demoFrames)}
                  disabled={running}
                  onChange={(e) => setDemoFrames(Number(e.target.value))}
                >
                  {[6, 12, 24, 46].map((n) => (
                    <NativeSelectOption key={n} value={String(n)}>
                      {n === 46 ? "46 (tout)" : n}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </label>
            </>
          )}
          {source === "photos" && (
            <label className="text-sm">
              <span className="mb-1 block text-muted-foreground">
                Photos verticales avec GPS (JPEG)
              </span>
              <Input
                type="file"
                accept="image/jpeg,image/png"
                multiple
                disabled={running}
                onChange={(e) => runPhotos(e.target.files)}
              />
            </label>
          )}
          {source === "video" && (
            <label className="text-sm">
              <span className="mb-1 block text-muted-foreground">
                Fichier vidéo du drone
              </span>
              <Input
                type="file"
                accept="video/*"
                disabled={running}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) setVideoUrl(keepUrl(URL.createObjectURL(f)));
                }}
              />
            </label>
          )}
          {source !== "demo" && (
            <label className="text-sm">
              <span className="mb-1 block text-muted-foreground">
                Résolution au sol (cm/px), si connue
              </span>
              <Input
                className="w-32"
                inputMode="decimal"
                placeholder="ex. 1,7"
                value={gsdCm}
                onChange={(e) => setGsdCm(e.target.value.replace(",", "."))}
              />
            </label>
          )}
          <div className="ml-auto flex gap-2">
            {running ? (
              <Button variant="outline" onClick={stop}>
                <Square /> Arrêter
              </Button>
            ) : source === "demo" ? (
              <Button onClick={runDemo}>
                <Play /> Lancer le vol
              </Button>
            ) : source === "video" ? (
              <Button onClick={runVideo} disabled={!videoUrl}>
                <Play /> Analyser la vidéo
              </Button>
            ) : null}
          </div>
        </CardContent>
      </Card>

      {error ? <ErrorAlert error={error} /> : null}

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Ce que voit le drone</CardTitle>
            <CardDescription>
              {shown
                ? `${shown.label} · ${shown.result.count} couronnes · ${formatNumber(shown.result.detectionMs / 1000)} s`
                : "Les couronnes détectées s’affichent sur chaque image."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {source === "video" && videoUrl && (
              <video
                ref={videoRef}
                src={videoUrl}
                muted
                playsInline
                controls={!running}
                className="mb-3 w-full rounded-md"
              />
            )}
            {shown ? (
              <FrameView shown={shown} />
            ) : (
              <div className="aspect-[3/2] rounded-md bg-muted" />
            )}
            {shown?.result.warning && (
              <p className="mt-2 text-xs text-amber-700">
                {shown.result.warning}
              </p>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-base">
              Arbres placés sur la carte
            </CardTitle>
            <CardDescription>
              {stats.total ? `Photo ${stats.frames}/${stats.total} · ` : ""}
              {stats.trees} oliviers distincts
              {shown?.result.alignmentM
                ? ` · recalage ${formatNumber(Math.hypot(shown.result.alignmentM.east, shown.result.alignmentM.north))} m`
                : ""}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <SatelliteMap
              trees={trees}
              footprint={footprint}
              flyTo={flyTo}
              className="h-[420px]"
            />
            {source === "video" && (
              <p className="mt-2 text-xs text-muted-foreground">
                Une vidéo ne porte pas la position de chaque image : les arbres
                sont détectés à l’écran, sans être placés sur la carte.
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {stats.done && <FlightSummary done={stats.done} />}
    </div>
  );
}

function FrameView({ shown }: { shown: Shown }) {
  const { width, height, boxes } = shown.result;
  return (
    <div className="relative">
      {/* eslint-disable-next-line @next/next/no-img-element -- data URL or object URL of the analysed frame */}
      <img src={shown.image} alt={shown.label} className="w-full rounded-md" />
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="pointer-events-none absolute inset-0 h-full w-full"
      >
        {boxes.map((b, i) => (
          <rect
            key={i}
            x={b.box[0]}
            y={b.box[1]}
            width={b.box[2] - b.box[0]}
            height={b.box[3] - b.box[1]}
            fill="none"
            stroke="#ffd43b"
            strokeWidth={Math.max(width / 500, 2)}
          />
        ))}
      </svg>
    </div>
  );
}

function FlightSummary({
  done,
}: {
  done: Extract<DroneDemoEvent, { type: "done" }>;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Bilan du vol</CardTitle>
        <CardDescription>
          {done.frames} photos · {done.trees} oliviers distincts ·{" "}
          {formatNumber(done.meanDetectionMs / 1000)} s de calcul par photo ·{" "}
          {done.seenSeveralTimes} arbres vus sur plusieurs photos, écart de
          position médian{" "}
          {done.positionSpreadM.median === null
            ? "—"
            : `${formatNumber(done.positionSpreadM.median)} m`}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid grid-cols-3 gap-2">
        {(["VIGOROUS", "WATCH", "WEAK"] as const).map((k) => (
          <div key={k} className="rounded-md border p-2">
            <div
              className="text-xl font-semibold tabular-nums"
              style={{ color: STATE_COLORS[k] }}
            >
              {done.counts[k] ?? 0}
            </div>
            <div className="text-xs text-muted-foreground">
              {liveTreeState[k].label}
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
