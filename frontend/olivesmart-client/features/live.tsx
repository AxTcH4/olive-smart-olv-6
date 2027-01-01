"use client";

import {
  CalendarRange,
  Download,
  LocateFixed,
  MapPinned,
  Play,
  Plane,
  Satellite,
  Save,
  Square,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  DataTable,
  ErrorAlert,
  PageHeader,
  StatusBadge,
} from "@/components/common";
import { SatelliteMap, STATE_COLORS } from "@/components/live";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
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
  detectParcel,
  type ImageryMetadata,
  type LiveGap,
  type LiveTree,
  type ParcelEvent,
  type ParcelSummary,
} from "@/lib/api/live";
import { formatDate, formatNumber, liveTreeState } from "@/lib/labels";
import { cn } from "@/lib/utils";
import type { PolygonGeometry } from "@/types/domain";
import { CompareMode } from "./live-compare";
import { DroneMode } from "./live-drone";

type Mode = "satellite" | "drone" | "compare";

export function LiveDetectionPage() {
  const [mode, setMode] = useState<Mode>("satellite");
  return (
    <>
      <PageHeader
        title="Détection en direct"
        description="Dessinez une parcelle sur la carte satellite, ou envoyez les images d’un drone : les oliviers sont détectés et listés pendant le calcul, avec leur état visible."
        actions={
          <div className="inline-flex rounded-md border p-0.5">
            <Button
              size="sm"
              variant={mode === "satellite" ? "default" : "ghost"}
              aria-pressed={mode === "satellite"}
              onClick={() => setMode("satellite")}
            >
              <Satellite /> Carte satellite
            </Button>
            <Button
              size="sm"
              variant={mode === "drone" ? "default" : "ghost"}
              aria-pressed={mode === "drone"}
              onClick={() => setMode("drone")}
            >
              <Plane /> Drone ou vidéo
            </Button>
            <Button
              size="sm"
              variant={mode === "compare" ? "default" : "ghost"}
              aria-pressed={mode === "compare"}
              onClick={() => setMode("compare")}
            >
              <CalendarRange /> Deux dates
            </Button>
          </div>
        }
      />
      {mode === "satellite" ? (
        <SatelliteMode />
      ) : mode === "drone" ? (
        <DroneMode />
      ) : (
        <CompareMode />
      )}
    </>
  );
}

// --------------------------------------------------------------------------------------------- carte satellite
const DEMO_ORCHARD = { lat: 33.8884, lon: -5.4228, zoom: 17 };

type RunStatus = "running" | "done" | "stopped" | "error";

interface RunInfo {
  status?: RunStatus;
  imagery?: ImageryMetadata | null;
  areaHa?: number;
  gsdM?: number;
  tiles?: number;
  source?: string;
  progress?: { done: number; total: number };
  totalMs?: number;
  detector?: string;
}

function SatelliteMode() {
  const [parcel, setParcel] = useState<PolygonGeometry | null>(null);
  const [autoRun, setAutoRun] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [trees, setTrees] = useState<LiveTree[]>([]);
  const [gaps, setGaps] = useState<LiveGap[]>([]);
  const [summary, setSummary] = useState<ParcelSummary | null>(null);
  const [info, setInfo] = useState<RunInfo>({});
  const [selected, setSelected] = useState<string | null>(null);
  const [flyTo, setFlyTo] = useState<{
    lat: number;
    lon: number;
    zoom?: number;
    key: number;
  } | null>(null);
  const abort = useRef<AbortController | null>(null);
  const [mapKey, setMapKey] = useState(0);
  const [parcelName, setParcelName] = useState("");
  const [saving, setSaving] = useState(false);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);
  // Parcelles de l'utilisateur connecté (un administrateur les voit toutes).
  const parcels = useQuery(api.supports.parcels ? "parcels" : null, () =>
    api.parcels.list(),
  );

  const run = async (geometry: PolygonGeometry) => {
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setRunning(true);
    setError(null);
    setTrees([]);
    setGaps([]);
    setSummary(null);
    setSelected(null);
    setInfo({ status: "running" });
    const found: LiveTree[] = [];
    let ended = false;
    try {
      await detectParcel(
        geometry,
        (event: ParcelEvent) => {
          switch (event.type) {
            case "start":
              setInfo({
                status: "running",
                areaHa: event.areaHa,
                gsdM: event.gsdM,
                tiles: event.tiles,
                source: event.source,
              });
              break;
            case "imagery":
            case "metadata":
              if (event.metadata)
                setInfo((i) => ({ ...i, imagery: event.metadata }));
              break;
            case "trees":
              found.push(...event.trees);
              setTrees([...found]);
              setInfo((i) => ({ ...i, progress: event.progress }));
              break;
            case "done": {
              const byId = new Map(event.trees.map((t) => [t.id, t]));
              setTrees(found.map((t) => ({ ...t, ...byId.get(t.id) })));
              setGaps(event.gaps);
              setSummary(event.summary);
              setInfo((i) => ({
                ...i,
                status: "done",
                totalMs: event.timings.totalMs,
                detector: event.detector,
              }));
              ended = true;
              setRunning(false); // la date de l'image peut encore arriver après (événement metadata)
              break;
            }
            case "error":
              setError(new Error(event.message));
              setInfo((i) => ({ ...i, status: "error" }));
              ended = true;
              break;
          }
        },
        controller.signal,
      );
      if (!ended) {
        // arrêt demandé par l'utilisateur, ou flux coupé sans événement final
        setInfo((i) => ({
          ...i,
          status: controller.signal.aborted ? "stopped" : "error",
        }));
        if (!controller.signal.aborted)
          setError(
            new Error(
              "La détection a été interrompue avant la fin. Relancez-la.",
            ),
          );
      }
    } catch (e) {
      setError(e);
      setInfo((i) => ({ ...i, status: "error" }));
    } finally {
      if (abort.current === controller) setRunning(false);
    }
  };

  const onParcelChange = (geometry: PolygonGeometry | null) => {
    setParcel(geometry);
    if (geometry && autoRun) void run(geometry);
  };

  const loadSavedParcel = (id: string) => {
    const p = parcels.data?.find((x) => x.id === id);
    if (!p) return;
    setParcel(p.geometry);
    setParcelName(p.name);
    setFlyTo(null); // sinon la carte recréée repartirait vers le dernier point visé
    setMapKey((k) => k + 1); // la carte est recréée avec le contour enregistré, toujours modifiable
    void run(p.geometry);
  };

  // Ouverture depuis la vue d'ensemble : /direct?parcelle=<id>
  const wanted = useRef<string | null>(
    typeof window === "undefined"
      ? null
      : new URLSearchParams(window.location.search).get("parcelle"),
  );
  useEffect(() => {
    if (!wanted.current || !parcels.data) return;
    const id = wanted.current;
    wanted.current = null;
    loadSavedParcel(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [parcels.data]);

  const saveParcel = async () => {
    if (!parcel || !parcelName.trim()) return;
    setSaving(true);
    setSavedMessage(null);
    try {
      const saved = await api.parcels.create({ name: parcelName.trim(), geometry: parcel });
      setSavedMessage(`Parcelle « ${saved.name} » enregistrée.`);
      parcels.reload();
    } catch (e) {
      setError(e);
    } finally {
      setSaving(false);
    }
  };

  const select = (id: string) => {
    setSelected(id);
    const item =
      trees.find((t) => t.id === id) ?? gaps.find((g) => g.id === id);
    if (item)
      setFlyTo({ lat: item.lat, lon: item.lon, zoom: 20, key: Date.now() });
  };

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => setFlyTo({ ...DEMO_ORCHARD, key: Date.now() })}
            title="Verger survolé par le drone d’OliveTreeCrownsDb, près de Meknès"
          >
            <MapPinned /> Verger de Meknès
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              if (!navigator.geolocation) {
                setError(
                  new Error("Ce navigateur ne donne pas accès à la position."),
                );
                return;
              }
              navigator.geolocation.getCurrentPosition(
                (p) =>
                  setFlyTo({
                    lat: p.coords.latitude,
                    lon: p.coords.longitude,
                    zoom: 17,
                    key: Date.now(),
                  }),
                () =>
                  setError(
                    new Error(
                      "Position refusée ou indisponible : autorisez la localisation, ou déplacez la carte à la main.",
                    ),
                  ),
                { timeout: 10_000 },
              );
            }}
          >
            <LocateFixed /> Ma position
          </Button>
          {api.supports.parcels && (parcels.data?.length ?? 0) > 0 && (
            <NativeSelect
              className="h-8 w-56"
              value=""
              onChange={(e) => loadSavedParcel(e.target.value)}
            >
              <NativeSelectOption value="">
                Mes parcelles ({parcels.data?.length})…
              </NativeSelectOption>
              {parcels.data?.map((p) => (
                <NativeSelectOption key={p.id} value={p.id}>
                  {p.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          )}
          <label className="ml-auto flex items-center gap-2 text-sm text-muted-foreground">
            <input
              type="checkbox"
              checked={autoRun}
              onChange={(e) => setAutoRun(e.target.checked)}
            />
            Détecter dès que la parcelle est dessinée
          </label>
        </div>
        <SatelliteMap
          key={mapKey}
          drawing
          parcel={parcel}
          onParcelChange={onParcelChange}
          trees={trees}
          gaps={gaps}
          selectedId={selected}
          onSelect={select}
          flyTo={flyTo}
        />
        <div className="flex flex-wrap items-center gap-2">
          {running ? (
            <Button variant="outline" onClick={() => abort.current?.abort()}>
              <Square /> Arrêter
            </Button>
          ) : (
            <Button disabled={!parcel} onClick={() => parcel && run(parcel)}>
              <Play /> Détecter les oliviers
            </Button>
          )}
          {api.supports.parcels && parcel && !running && (
            <>
              <input
                className="h-9 w-48 rounded-md border bg-background px-2 text-sm"
                placeholder="Nom de la parcelle"
                value={parcelName}
                onChange={(e) => setParcelName(e.target.value)}
                maxLength={120}
              />
              <Button
                variant="outline"
                disabled={saving || !parcelName.trim()}
                onClick={() => void saveParcel()}
              >
                <Save /> Enregistrer
              </Button>
            </>
          )}
          {savedMessage && (
            <p className="text-sm text-emerald-700">{savedMessage}</p>
          )}
          <p className="text-sm text-muted-foreground">
            {parcel
              ? "Modifiez le contour pour relancer la détection."
              : "Dessinez la parcelle en haut à gauche de la carte : rectangle (carré), ou polygone libre (icône à plusieurs côtés) en cliquant autant de points que vous voulez, puis double-clic pour fermer. Les points se déplacent ensuite avec l’outil d’édition."}
          </p>
        </div>
        <Legend />
      </div>
      <div className="space-y-4">
        {error ? <ErrorAlert error={error} /> : null}
        <ProgressCard running={running} info={info} trees={trees.length} />
        {summary && <SummaryCard summary={summary} />}
        {(trees.length > 0 || gaps.length > 0) && (
          <TreeList
            trees={trees}
            gaps={gaps}
            selected={selected}
            onSelect={select}
          />
        )}
      </div>
    </div>
  );
}

export function Legend({ withGaps = true }: { withGaps?: boolean }) {
  const keys: ("VIGOROUS" | "WATCH" | "WEAK" | "MISSING")[] = [
    "VIGOROUS",
    "WATCH",
    "WEAK",
    ...(withGaps ? (["MISSING"] as const) : []),
  ];
  const items = keys.map((k) => ({
    key: k,
    label: liveTreeState[k].label,
  }));
  return (
    <div className="flex flex-wrap gap-4 text-xs text-muted-foreground">
      {items.map((i) => (
        <span key={i.key} className="inline-flex items-center gap-1.5">
          <span
            className={cn(
              "inline-block size-3 border-2",
              i.key === "MISSING" && "border-dashed",
            )}
            style={{
              borderColor: STATE_COLORS[i.key],
              background:
                i.key === "MISSING"
                  ? "transparent"
                  : `${STATE_COLORS[i.key]}66`,
            }}
          />
          {i.label}
        </span>
      ))}
      <span>
        États calculés par comparaison avec les autres arbres de la parcelle :
        indices visuels, pas un diagnostic.
      </span>
    </div>
  );
}

const STATUS_TITLE: Record<RunStatus, string> = {
  running: "Détection en cours…",
  done: "Détection terminée",
  stopped: "Détection arrêtée",
  error: "Détection interrompue",
};

function ProgressCard({
  running,
  info,
  trees,
}: {
  running: boolean;
  info: RunInfo;
  trees: number;
}) {
  if (!running && !info.areaHa) return null;
  const status: RunStatus = running ? "running" : (info.status ?? "done");
  const pct =
    status === "done"
      ? 100
      : info.progress
        ? Math.round((info.progress.done / info.progress.total) * 100)
        : 0;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{STATUS_TITLE[status]}</CardTitle>
        <CardDescription>
          {info.areaHa !== undefined && <>{formatNumber(info.areaHa)} ha · </>}
          {info.tiles !== undefined && <>{info.tiles} tuiles · </>}
          {info.gsdM !== undefined && (
            <>{formatNumber(info.gsdM)} m par pixel</>
          )}
          {info.totalMs !== undefined && (
            <> · {formatNumber(info.totalMs / 1000)} s</>
          )}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-2">
        <div className="h-2 overflow-hidden rounded bg-muted">
          <div
            className={cn(
              "h-full transition-all",
              status === "error" || status === "stopped"
                ? "bg-muted-foreground"
                : "bg-primary",
            )}
            style={{ width: `${pct}%` }}
          />
        </div>
        <p className="text-sm">
          <span className="text-2xl font-semibold tabular-nums">{trees}</span>{" "}
          {trees > 1 ? "oliviers détectés" : "olivier détecté"}
        </p>
        {info.source && (
          <p className="text-xs text-muted-foreground">
            Image{" "}
            {info.imagery?.date
              ? `du ${formatDate(info.imagery.date)}`
              : "de date inconnue"}
            {info.imagery?.sensor ? ` (${info.imagery.sensor}` : ""}
            {info.imagery?.accuracyM
              ? `, position à ${formatNumber(info.imagery.accuracyM)} m près)`
              : info.imagery?.sensor
                ? ")"
                : ""}
            {" · "}
            {info.source}
            {info.detector ? ` · détecteur : ${info.detector}` : ""}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function SummaryCard({ summary }: { summary: ParcelSummary }) {
  const c = summary.counts;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">État de la parcelle</CardTitle>
        <CardDescription>
          {summary.densityPerHa !== null && (
            <>{formatNumber(summary.densityPerHa)} arbres/ha</>
          )}
          {summary.grid.regular &&
            summary.grid.rowSpacingM &&
            summary.grid.treeSpacingM && (
              <>
                {" "}
                · plantation régulière, environ{" "}
                {formatNumber(summary.grid.rowSpacingM)} ×{" "}
                {formatNumber(summary.grid.treeSpacingM)} m
              </>
            )}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {(["VIGOROUS", "WATCH", "WEAK", "MISSING"] as const).map((k) => (
          <div key={k} className="rounded-md border p-2">
            <div
              className="text-xl font-semibold tabular-nums"
              style={{ color: STATE_COLORS[k] }}
            >
              {c[k] ?? 0}
            </div>
            <div className="text-xs text-muted-foreground">
              {liveTreeState[k].label}
            </div>
          </div>
        ))}
        {!summary.grid.regular && (
          <p className="col-span-full text-xs text-muted-foreground">
            Plantation trop irrégulière pour repérer les emplacements vides.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

const PRIORITY: Record<string, number> = {
  WEAK: 0,
  MISSING: 1,
  WATCH: 2,
  VIGOROUS: 3,
  UNKNOWN: 4,
  PENDING: 5,
};

function TreeList({
  trees,
  gaps,
  selected,
  onSelect,
}: {
  trees: LiveTree[];
  gaps: LiveGap[];
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  const [filter, setFilter] = useState<string>("ALL");
  const [limit, setLimit] = useState(100);
  const rows = useMemo(() => {
    const all = [
      ...trees.map((t) => ({ ...t, state: t.state ?? "PENDING" })),
      ...gaps.map((g) => ({
        ...g,
        areaM2: null,
        greenness: null,
        reasons: ["Arbre attendu dans la rangée, non vu sur l’image."],
      })),
    ];
    return all
      .filter((r) => filter === "ALL" || r.state === filter)
      .sort(
        (a, b) =>
          PRIORITY[a.state] - PRIORITY[b.state] || a.id.localeCompare(b.id),
      );
  }, [trees, gaps, filter]);

  const exportGeoJson = () => {
    const features = [
      ...trees.map((t) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [t.lon, t.lat] },
        properties: {
          id: t.id,
          state: t.state,
          areaM2: t.areaM2,
          greenness: t.greenness,
          reasons: t.reasons,
        },
      })),
      ...gaps.map((g) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [g.lon, g.lat] },
        properties: { id: g.id, state: g.state },
      })),
    ];
    const blob = new Blob(
      [JSON.stringify({ type: "FeatureCollection", features }, null, 1)],
      { type: "application/geo+json" },
    );
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "oliviers-detectes.geojson";
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between gap-2">
        <CardTitle className="text-base">Liste des arbres</CardTitle>
        <div className="flex gap-2">
          <NativeSelect
            className="h-8"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <NativeSelectOption value="ALL">Tous</NativeSelectOption>
            {(["WEAK", "MISSING", "WATCH", "VIGOROUS"] as const).map((k) => (
              <NativeSelectOption key={k} value={k}>
                {liveTreeState[k].label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <Button
            size="sm"
            variant="outline"
            onClick={exportGeoJson}
            title="Télécharger au format GeoJSON"
          >
            <Download />
          </Button>
        </div>
      </CardHeader>
      <CardContent className="max-h-[420px] overflow-y-auto">
        <DataTable head={["Arbre", "État", "Couronne"]}>
          {rows.slice(0, limit).map((r) => (
            <tr
              key={r.id}
              onClick={() => onSelect(r.id)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelect(r.id);
                }
              }}
              tabIndex={0}
              aria-selected={r.id === selected}
              className={cn(
                "cursor-pointer hover:bg-accent focus-visible:bg-accent focus-visible:outline-none",
                r.id === selected && "bg-accent",
              )}
            >
              <td className="font-mono text-xs">{r.id}</td>
              <td>
                <StatusBadge
                  labels={liveTreeState}
                  value={r.state as keyof typeof liveTreeState}
                />
                {r.reasons && r.reasons.length > 0 && (
                  <p className="mt-1 max-w-xs text-xs text-muted-foreground">
                    {r.reasons.join(" ")}
                  </p>
                )}
              </td>
              <td className="whitespace-nowrap tabular-nums">
                {r.areaM2 === null ? "—" : `${formatNumber(r.areaM2)} m²`}
              </td>
            </tr>
          ))}
        </DataTable>
        {rows.length > limit && (
          <Button
            variant="ghost"
            size="sm"
            className="mt-2"
            onClick={() => setLimit((l) => l + 200)}
          >
            Afficher plus ({rows.length - limit} restants)
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
