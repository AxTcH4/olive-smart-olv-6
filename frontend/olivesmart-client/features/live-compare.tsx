"use client";

import { CalendarRange, Play, Square } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { DataTable, ErrorAlert } from "@/components/common";
import { PlaceSearch, SatelliteMap } from "@/components/live";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
import {
  compareParcel,
  imageryVersions,
  type ComparisonEvent,
  type DisappearedTree,
  type ImageryVersion,
  type LiveGap,
  type LiveTree,
} from "@/lib/api/live";
import { formatDate, formatNumber } from "@/lib/labels";
import type { PolygonGeometry } from "@/types/domain";

type Done = Extract<ComparisonEvent, { type: "done" }>;

const shotDate = (v: { captureDate: string | null; releaseDate: string }) =>
  v.captureDate ?? v.releaseDate;
const versionLabel = (v: ImageryVersion) =>
  `${v.captureDate ? formatDate(v.captureDate) : `publiée le ${formatDate(v.releaseDate)}`}${v.sensor ? ` · ${v.sensor}` : ""}`;

function centroid(g: PolygonGeometry) {
  const ring = g.coordinates[0].slice(0, -1);
  return {
    lon: ring.reduce((s, p) => s + p[0], 0) / ring.length,
    lat: ring.reduce((s, p) => s + p[1], 0) / ring.length,
  };
}

/** Default pair: the newest image, and the latest one taken at least 18 months earlier (else the oldest). */
function defaultPair(versions: ImageryVersion[]): [number, number] | null {
  if (versions.length < 2) return null;
  const after = versions[0];
  const limit = new Date(shotDate(after));
  limit.setMonth(limit.getMonth() - 18);
  const before =
    versions.find((v) => new Date(shotDate(v)) <= limit) ??
    versions[versions.length - 1];
  return [before.releaseNum, after.releaseNum];
}

export function CompareMode() {
  const [parcel, setParcel] = useState<PolygonGeometry | null>(null);
  const [versions, setVersions] = useState<ImageryVersion[] | null>(null);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [pair, setPair] = useState<[number, number] | null>(null);
  const [running, setRunning] = useState(false);
  const [steps, setSteps] = useState<string[]>([]);
  const [result, setResult] = useState<Done | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [flyTo, setFlyTo] = useState<{
    lat: number;
    lon: number;
    zoom?: number;
    key: number;
  } | null>(null);
  const abort = useRef<AbortController | null>(null);

  const loadVersions = async (geometry: PolygonGeometry) => {
    setLoadingVersions(true);
    setVersions(null);
    setPair(null);
    setError(null);
    try {
      const { lat, lon } = centroid(geometry);
      const data = await imageryVersions(lat, lon);
      const distinct = data.versions
        .filter((v) => v.sameImageAs === null)
        .sort((a, b) => shotDate(b).localeCompare(shotDate(a)));
      setVersions(distinct);
      setPair(defaultPair(distinct));
    } catch (e) {
      setError(e);
    } finally {
      setLoadingVersions(false);
    }
  };

  const onParcelChange = (geometry: PolygonGeometry | null) => {
    setParcel(geometry);
    setResult(null);
    if (geometry) void loadVersions(geometry);
  };

  const run = async () => {
    if (!parcel || !pair) return;
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setRunning(true);
    setError(null);
    setResult(null);
    setSteps([]);
    const log = (line: string) => setSteps((s) => [...s, line]);
    let ended = false;
    try {
      await compareParcel(
        parcel,
        pair,
        (e) => {
          switch (e.type) {
            case "start":
              log(`${formatNumber(e.areaHa)} ha, ${e.tiles} tuiles par date.`);
              break;
            case "imagery":
              log(
                `Image ${e.role === "before" ? "ancienne" : "récente"} chargée (${Math.round(e.coverage * 100)} % couverte).`,
              );
              break;
            case "trees":
              log(
                `${e.count} oliviers détectés sur l’image ${e.role === "before" ? "ancienne" : "récente"}.`,
              );
              break;
            case "alignment":
              log(
                `Images recalées : décalage de ${formatNumber(Math.hypot(e.shiftM.east, e.shiftM.north))} m` +
                  `${e.ambiguous ? " (recalage ambigu : tout passe en « à vérifier »)" : ""}.`,
              );
              break;
            case "done":
              ended = true;
              setResult(e);
              break;
            case "error":
              ended = true;
              setError(new Error(e.message));
              break;
          }
        },
        controller.signal,
      );
      if (!ended && !controller.signal.aborted)
        setError(
          new Error(
            "La comparaison a été interrompue avant la fin. Relancez-la.",
          ),
        );
    } catch (e) {
      setError(e);
    } finally {
      if (abort.current === controller) setRunning(false);
    }
  };

  const rows = useMemo(
    () => (result ? [...result.disappeared, ...result.toVerify] : []),
    [result],
  );
  const gaps: LiveGap[] = useMemo(
    () =>
      (result?.disappeared ?? []).map((t) => ({
        id: t.id,
        lat: t.lat,
        lon: t.lon,
        state: "MISSING",
        tooltip: `${t.id} : arbre disparu`,
      })),
    [result],
  );
  const toVerify: LiveTree[] = useMemo(
    () =>
      (result?.toVerify ?? []).map((t) => ({
        id: t.id,
        lat: t.lat,
        lon: t.lon,
        areaM2: 0,
        radiusM: 2,
        greenness: 0,
        score: t.scoreBefore,
        state: "WATCH",
      })),
    [result],
  );

  const select = (id: string) => {
    setSelected(id);
    const t = rows.find((r) => r.id === id);
    if (t) setFlyTo({ lat: t.lat, lon: t.lon, zoom: 20, key: Date.now() });
  };

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <div className="space-y-3">
        <p className="text-sm text-muted-foreground">
          Dessinez la parcelle : les dates d’image disponibles en ce point sont
          recherchées dans les archives de la carte satellite (Esri Wayback),
          puis les oliviers des deux dates sont comparés.
        </p>
        <PlaceSearch onGo={setFlyTo} />
        <SatelliteMap
          drawing
          parcel={parcel}
          onParcelChange={onParcelChange}
          trees={toVerify}
          gaps={gaps}
          selectedId={selected}
          onSelect={select}
          flyTo={flyTo}
        />
        <div className="flex flex-wrap items-end gap-3">
          {loadingVersions && (
            <p className="text-sm text-muted-foreground">
              Recherche des dates d’image… (jusqu’à une minute la première fois)
            </p>
          )}
          {versions && versions.length < 2 && (
            <p className="text-sm text-muted-foreground">
              Une seule image disponible en ce point : pas de comparaison
              possible.
            </p>
          )}
          {versions && pair && versions.length >= 2 && (
            <>
              {(["Avant", "Après"] as const).map((label, k) => (
                <label key={label} className="text-sm">
                  <span className="mb-1 block text-muted-foreground">
                    {label}
                  </span>
                  <NativeSelect
                    className="h-9 w-64"
                    value={String(pair[k])}
                    disabled={running}
                    onChange={(e) => {
                      const next: [number, number] = [...pair];
                      next[k] = Number(e.target.value);
                      setPair(next);
                    }}
                  >
                    {versions.map((v) => (
                      <NativeSelectOption
                        key={v.releaseNum}
                        value={String(v.releaseNum)}
                      >
                        {versionLabel(v)}
                      </NativeSelectOption>
                    ))}
                  </NativeSelect>
                </label>
              ))}
              {running ? (
                <Button
                  variant="outline"
                  onClick={() => abort.current?.abort()}
                >
                  <Square /> Arrêter
                </Button>
              ) : (
                <Button disabled={pair[0] === pair[1]} onClick={run}>
                  <Play /> Comparer
                </Button>
              )}
            </>
          )}
        </div>
      </div>
      <div className="space-y-4">
        {error ? <ErrorAlert error={error} /> : null}
        {(running || steps.length > 0) && !result && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">
                {running ? "Comparaison en cours…" : "Comparaison"}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="space-y-1 text-sm">
                {steps.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}
        {result && <ResultCard result={result} />}
        {rows.length > 0 && (
          <ChangeList rows={rows} selected={selected} onSelect={select} />
        )}
      </div>
    </div>
  );
}

function ResultCard({ result }: { result: Done }) {
  const s = result.summary;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <CalendarRange className="size-4" /> {formatDate(shotDate(s.before))}{" "}
          → {formatDate(shotDate(s.after))}
        </CardTitle>
        <CardDescription>
          {formatNumber(s.yearsBetween)} ans d’écart · {s.treesBefore} oliviers
          vus avant, {s.treesAfter} après · recalage{" "}
          {formatNumber(Math.hypot(s.shiftM.east, s.shiftM.north))} m ·{" "}
          {formatNumber(result.timings.totalMs / 1000)} s
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        <p>
          <span className="text-2xl font-semibold tabular-nums">
            {s.disappeared}
          </span>{" "}
          {s.disappeared > 1 ? "arbres disparus" : "arbre disparu"} ·{" "}
          {s.toVerify} à vérifier · {s.matched} retrouvés aux deux dates
        </p>
        {result.warnings.map((w) => (
          <p key={w} className="text-xs text-amber-700 dark:text-amber-400">
            {w}
          </p>
        ))}
        <p className="text-xs text-muted-foreground">
          Seuls les arbres vus sur l’image ancienne peuvent être déclarés
          disparus ; le détecteur en voit moins sur les images anciennes ou
          d’hiver. Une disparition est une priorité d’inspection, à confirmer
          sur le terrain. Détecteur : {result.detector}.{" "}
          {s.decision === "siamese"
            ? `Décision : Siamese CNN entraîné pour l’imagerie de la carte (disparu si probabilité ≥ ${formatNumber(s.changeThreshold ?? 0)}), validé sur des images d’archive des Pouilles.`
            : "Décision : règles de contraste."}
        </p>
      </CardContent>
    </Card>
  );
}

function ChangeList({
  rows,
  selected,
  onSelect,
}: {
  rows: DisappearedTree[];
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  const withProbability = rows.some((r) => r.changeProbability != null);
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Arbres à inspecter</CardTitle>
      </CardHeader>
      <CardContent className="max-h-[420px] overflow-y-auto">
        <DataTable
          head={[
            "Arbre",
            "Statut",
            "Détection la plus proche après",
            ...(withProbability ? ["Probabilité"] : []),
          ]}
        >
          {rows.map((r) => (
            <tr
              key={r.id}
              tabIndex={0}
              aria-selected={r.id === selected}
              onClick={() => onSelect(r.id)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelect(r.id);
                }
              }}
              className={`cursor-pointer hover:bg-accent focus-visible:bg-accent focus-visible:outline-none ${r.id === selected ? "bg-accent" : ""}`}
            >
              <td className="font-mono text-xs">{r.id}</td>
              <td>{r.status === "DISAPPEARED" ? "Disparu" : "À vérifier"}</td>
              <td className="tabular-nums">
                {r.nearestDetectionAfterM === null
                  ? "aucune"
                  : `${formatNumber(r.nearestDetectionAfterM)} m`}
              </td>
              {withProbability && (
                <td className="tabular-nums">
                  {r.changeProbability == null
                    ? "—"
                    : formatNumber(r.changeProbability)}
                </td>
              )}
            </tr>
          ))}
        </DataTable>
      </CardContent>
    </Card>
  );
}
