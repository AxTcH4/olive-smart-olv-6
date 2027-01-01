"use client";

import {
  CalendarRange,
  ClipboardList,
  ListChecks,
  Map as MapIcon,
  Radar,
  Ruler,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import {
  DataTable,
  EmptyState,
  ErrorAlert,
  Loading,
  PageHeader,
  linkClass,
} from "@/components/common";
import { SatelliteMap } from "@/components/live";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
import { formatDate, formatNumber } from "@/lib/labels";
import type { PolygonGeometry } from "@/types/domain";

/** Surface d'un polygone en hectares (approximation sphérique, suffisante à l'échelle d'une parcelle). */
function areaHa(geometry: PolygonGeometry): number {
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

/** Compte renvoyé par un service ; null si le service ne répond pas (la page reste utilisable). */
async function count<T>(load: () => Promise<T[]>): Promise<number | null> {
  try {
    return (await load()).length;
  } catch {
    return null;
  }
}

// Chiffres mesurés sur des tests tenus à l'écart (fiche de validation du projet), pas sur cette base de démonstration.
const MODELS: { name: string; metric: string; scope: string }[] = [
  { name: "Détecteur satellite (YOLO11n)", metric: "F1 0,91 · précision 0,95 · rappel 0,87", scope: "Meknès et Pouilles, vérité à deux lecteurs" },
  { name: "Détecteur drone v4", metric: "F1 0,97 à Meknès · rappel 0,94 en Grèce", scope: "champs jamais vus à l'entraînement" },
  { name: "Disparitions, mode par défaut (v4)", metric: "précision 0,90 au Maroc", scope: "rappel plus faible, peu de fausses alertes" },
  { name: "Disparitions, mode « large » (v7)", metric: "F1 0,72 Pouilles · précision 0,96 Meknès", scope: "test neuf lu une fois" },
];

export function OverviewPage() {
  const parcels = useQuery(api.supports.parcels ? "overview-parcels" : null, () => api.parcels.list());
  const counts = useQuery("overview-counts", async () => {
    const [analyses, candidates, missions] = await Promise.all([
      count(() => api.analyses.list()),
      count(() => api.inspections.candidates()),
      api.supports.missionList ? count(() => api.missions.list()) : Promise.resolve(null),
    ]);
    return { analyses, candidates, missions };
  });
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const rows = useMemo(
    () => (parcels.data ?? []).map((p) => ({ ...p, areaHa: areaHa(p.geometry) })),
    [parcels.data],
  );
  const selected = rows.find((p) => p.id === selectedId) ?? rows[0] ?? null;
  const totalHa = rows.reduce((s, p) => s + p.areaHa, 0);

  const kpis: { label: string; value: string; hint: string; icon: LucideIcon }[] = [
    { label: "Parcelles", value: parcels.data ? String(rows.length) : "…", hint: "enregistrées par vous", icon: MapIcon },
    { label: "Surface suivie", value: parcels.data ? `${formatNumber(Math.round(totalHa * 10) / 10)} ha` : "…", hint: "somme des contours", icon: Ruler },
    { label: "Analyses temporelles", value: show(counts.data?.analyses), hint: "comparaisons lancées", icon: CalendarRange },
    { label: "Arbres à inspecter", value: show(counts.data?.candidates), hint: "priorité d’inspection", icon: ListChecks },
    { label: "Missions", value: show(counts.data?.missions), hint: "missions d’inspection", icon: ClipboardList },
  ];

  return (
    <>
      <PageHeader
        title="Vue d’ensemble"
        description="Vos parcelles, l’activité des services et les performances mesurées des modèles de détection."
        actions={
          <Button asChild>
            <Link href="/direct">
              <Radar /> Détection en direct
            </Link>
          </Button>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {kpis.map(({ label, value, hint, icon: Icon }) => (
          <Card key={label} className="gap-2 py-4">
            <CardContent className="flex items-start gap-3 px-4">
              <span className="flex size-9 items-center justify-center border bg-muted">
                <Icon className="size-4" />
              </span>
              <div>
                <p className="text-xs text-muted-foreground">{label}</p>
                <p className="text-2xl font-semibold tabular-nums">{value}</p>
                <p className="text-xs text-muted-foreground">{hint}</p>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Mes parcelles</CardTitle>
            <CardDescription>
              Dessinez et enregistrez une parcelle dans la détection en direct ; elle apparaît ici.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {parcels.error ? (
              <ErrorAlert error={parcels.error} onRetry={parcels.reload} />
            ) : !parcels.data ? (
              <Loading />
            ) : rows.length === 0 ? (
              <EmptyState title="Aucune parcelle enregistrée">
                <Link href="/direct" className={linkClass}>
                  Dessiner une parcelle
                </Link>
              </EmptyState>
            ) : (
              <>
                {selected && <SatelliteMap key={selected.id} parcel={selected.geometry} />}
                <DataTable head={["Parcelle", "Surface", "Créée le", ""]}>
                  {rows.map((p) => (
                    <tr
                      key={p.id}
                      className={p.id === selected?.id ? "bg-muted/60" : "cursor-pointer hover:bg-muted/30"}
                      onClick={() => setSelectedId(p.id)}
                    >
                      <td className="px-3 py-2 font-medium">{p.name}</td>
                      <td className="px-3 py-2 tabular-nums">{formatNumber(Math.round(p.areaHa * 100) / 100)} ha</td>
                      <td className="px-3 py-2">{formatDate(p.createdAt)}</td>
                      <td className="px-3 py-2 text-right">
                        <Link href={`/direct?parcelle=${encodeURIComponent(p.id)}`} className={linkClass}>
                          Détecter les oliviers
                        </Link>
                      </td>
                    </tr>
                  ))}
                </DataTable>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Modèles en service</CardTitle>
            <CardDescription>
              Mesurés sur des tests tenus à l’écart et lus une seule fois ; les étiquettes viennent de lectures d’images,
              pas du terrain.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {MODELS.map((m) => (
              <div key={m.name} className="border-l-2 border-primary pl-3">
                <p className="text-sm font-medium">{m.name}</p>
                <p className="text-sm tabular-nums">{m.metric}</p>
                <p className="text-xs text-muted-foreground">{m.scope}</p>
              </div>
            ))}
            <p className="text-xs text-muted-foreground">
              Un état « à surveiller » est une priorité d’inspection, pas un diagnostic.
            </p>
          </CardContent>
        </Card>
      </div>
    </>
  );
}

function show(n: number | null | undefined): string {
  if (n === undefined) return "…";
  return n === null ? "—" : String(n);
}
