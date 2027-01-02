"use client";

/**
 * Espace d'une parcelle : onglets ajoutés à la page parcelle existante. Ils regroupent, filtrés sur la parcelle,
 * le niveau de risque (UC-04), les analyses (UC-01, UC-02) et les arbres à inspecter (UC-05) ; les pages globales
 * correspondantes restent disponibles dans le menu.
 */

import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";
import {
  DataTable,
  Loading,
  QueryView,
  StatusBadge,
  linkClass,
} from "@/components/common";
import { Button } from "@/components/ui/button";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
import { analysisStatus, formatDate, formatDateTime, formatNumber, riskStatus, treeName } from "@/lib/labels";
import { cn } from "@/lib/utils";
import type { RiskAssessmentResponse, RiskStatus } from "@/types/domain";

const RISK_ORDER: RiskStatus[] = ["INSPECTION_REQUIRED", "HIGH_RISK", "MODERATE_RISK", "LOW_RISK"];
const RISK_COLOR: Record<RiskStatus, string> = {
  LOW_RISK: "#15803d",
  MODERATE_RISK: "#d97706",
  HIGH_RISK: "#ea580c",
  INSPECTION_REQUIRED: "#dc2626",
};
const UNRATED_COLOR = "#64748b";

/** Bloc chiffré carré, dans le style des cartes de l'application. */
function Figure({ label, value, hint, accent }: { label: string; value: ReactNode; hint?: string; accent?: string }) {
  return (
    <div className="border bg-card p-4">
      <p className="flex items-center gap-2 text-xs text-muted-foreground">
        {accent && <span className="inline-block size-2.5" style={{ background: accent }} />}
        {label}
      </p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

// ---------------------------------------------------------------- espace d'une parcelle

type Tab = "synthese" | "arbres" | "analyses" | "inspection";
const TABS: { id: Tab; label: string }[] = [
  { id: "synthese", label: "Synthèse" },
  { id: "arbres", label: "Arbres suivis" },
  { id: "analyses", label: "Analyses" },
  { id: "inspection", label: "À inspecter" },
];

/** Dernière évaluation de risque de chaque arbre. */
function latestByTree(risks: RiskAssessmentResponse[]): Map<string, RiskAssessmentResponse> {
  const latest = new Map<string, RiskAssessmentResponse>();
  for (const r of risks) {
    const prev = latest.get(r.treeId);
    if (!prev || r.evaluatedAt > prev.evaluatedAt) latest.set(r.treeId, r);
  }
  return latest;
}

/** Données d'une parcelle venant des autres services (risque, analyses, inspection). */
export function useParcelSpace(parcelId: string) {
  const risks = useQuery(`parcelRisks:${parcelId}`, () => api.risks.byParcel(parcelId));
  const jobs = useQuery(`parcelJobs:${parcelId}`, async () =>
    (await api.analyses.list())
      .filter((j) => j.parcelId === parcelId)
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt)),
  );
  const candidates = useQuery(`parcelCandidates:${parcelId}`, async () =>
    (await api.inspections.candidates())
      .filter((c) => c.parcelId === parcelId)
      .sort((a, b) => b.declineScore - a.declineScore),
  );
  const latest = useMemo(() => latestByTree(risks.data ?? []), [risks.data]);
  const counts = useMemo(() => {
    const c: Record<RiskStatus, number> = { LOW_RISK: 0, MODERATE_RISK: 0, HIGH_RISK: 0, INSPECTION_REQUIRED: 0 };
    latest.forEach((r) => (c[r.status] += 1));
    return c;
  }, [latest]);
  return { risks, jobs, candidates, latest, counts };
}

export type ParcelSpace = ReturnType<typeof useParcelSpace>;

/** Couleur d'un arbre sur la carte selon son dernier niveau de risque. */
export function riskColor(status?: RiskStatus): string {
  return status ? RISK_COLOR[status] : UNRATED_COLOR;
}

/**
 * Onglets de l'espace parcelle. La carte et le tableau des arbres de la page parcelle sont fournis par la page
 * (slots `map` et `trees`) : ce composant n'ajoute que les vues filtrées sur la parcelle.
 */
export function ParcelTabs({
  space,
  treeCount,
  map,
  trees,
}: {
  space: ParcelSpace;
  treeCount?: number;
  map: ReactNode;
  trees: ReactNode;
}) {
  const [tab, setTab] = useState<Tab>("synthese");
  const { risks, jobs, candidates, latest, counts } = space;
  const last = jobs.data?.[0];

  return (
    <>
      <div role="tablist" className="mb-4 flex flex-wrap border-b">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={cn(
              "-mb-px border-b-2 px-4 py-2 text-sm",
              tab === t.id ? "border-primary font-medium text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {t.label}
            {t.id === "inspection" && candidates.data && candidates.data.length > 0 && (
              <span className="ml-2 bg-red-600 px-1.5 py-0.5 text-xs text-white tabular-nums">{candidates.data.length}</span>
            )}
          </button>
        ))}
      </div>

      {tab === "synthese" && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Figure label="Arbres suivis" value={treeCount ?? "…"} hint="enregistrés par les analyses" />
            <Figure
              label="Analyses"
              value={jobs.data ? jobs.data.length : "…"}
              hint={last ? `dernière : ${analysisStatus[last.status].label.toLowerCase()}` : "aucune pour l’instant"}
            />
            <Figure
              label="À inspecter"
              value={candidates.data ? candidates.data.length : "…"}
              hint="priorité d’inspection, pas un diagnostic"
              accent={RISK_COLOR.INSPECTION_REQUIRED}
            />
            <Figure
              label="Arbres évalués"
              value={risks.data ? latest.size : "…"}
              hint="dernier niveau de risque connu"
            />
          </div>

          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
            <div className="space-y-2">
              {map}
              <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
                {RISK_ORDER.map((s) => (
                  <span key={s} className="flex items-center gap-1.5">
                    <span className="inline-block size-2.5" style={{ background: RISK_COLOR[s] }} />
                    {riskStatus[s].label}
                  </span>
                ))}
                <span className="flex items-center gap-1.5">
                  <span className="inline-block size-2.5" style={{ background: UNRATED_COLOR }} />
                  Non évalué
                </span>
              </p>
            </div>
            <div className="space-y-3">
              <div className="border bg-card p-4">
                <h2 className="text-sm font-semibold">Niveau de risque</h2>
                {risks.loading ? (
                  <Loading />
                ) : latest.size === 0 ? (
                  <p className="mt-2 text-sm text-muted-foreground">
                    Aucune évaluation : lancez une analyse temporelle sur deux dates.
                  </p>
                ) : (
                  <div className="mt-3 space-y-2">
                    {RISK_ORDER.map((s) => (
                      <div key={s} className="flex items-center gap-3 text-sm">
                        <span className="w-36 shrink-0">{riskStatus[s].label}</span>
                        <span className="h-3 flex-1 bg-muted">
                          <span
                            className="block h-3"
                            style={{ width: `${(100 * counts[s]) / latest.size}%`, background: RISK_COLOR[s] }}
                          />
                        </span>
                        <span className="w-10 text-right tabular-nums">{counts[s]}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div className="border bg-card p-4">
                <h2 className="text-sm font-semibold">Dernière analyse</h2>
                {jobs.loading ? (
                  <Loading />
                ) : !last ? (
                  <p className="mt-2 text-sm text-muted-foreground">Aucune analyse lancée sur cette parcelle.</p>
                ) : (
                  <div className="mt-2 space-y-1 text-sm">
                    <p className="flex items-center gap-2">
                      <StatusBadge labels={analysisStatus} value={last.status} />
                      <Link className={linkClass} href={`/analyses/${last.jobId}`}>
                        {formatDate(last.dateFrom)} – {formatDate(last.dateTo)}
                      </Link>
                    </p>
                    {last.statusMessage && <p className="text-muted-foreground">{last.statusMessage}</p>}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === "arbres" && trees}

      {tab === "analyses" && (
        <QueryView query={jobs} empty="Aucune analyse lancée sur cette parcelle.">
          {(list) => (
            <DataTable head={["Période", "Demandée le", "Statut", "Résultat"]}>
              {list.map((j) => (
                <tr key={j.jobId}>
                  <td>
                    <Link className={linkClass} href={`/analyses/${j.jobId}`}>
                      {formatDate(j.dateFrom)} – {formatDate(j.dateTo)}
                    </Link>
                  </td>
                  <td>{formatDateTime(j.createdAt)}</td>
                  <td>
                    <StatusBadge labels={analysisStatus} value={j.status} />
                  </td>
                  <td className="max-w-md text-muted-foreground">{j.statusMessage ?? "—"}</td>
                </tr>
              ))}
            </DataTable>
          )}
        </QueryView>
      )}

      {tab === "inspection" && (
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">
            Arbres dont le niveau de risque demande une visite. C’est une priorité d’inspection calculée par l’algorithme,
            à confirmer sur le terrain.
          </p>
          <QueryView query={candidates} empty="Aucun arbre à inspecter sur cette parcelle.">
            {(list) => (
              <DataTable head={["Arbre", "Niveau de risque", "Score", "Position", ""]}>
                {list.map((c) => (
                  <tr key={c.treeId}>
                    <td>
                      <Link className={linkClass} href={`/arbres/${c.treeId}`}>
                        {treeName(c.treeId)}
                      </Link>
                    </td>
                    <td>
                      <StatusBadge labels={riskStatus} value={c.status} />
                    </td>
                    <td className="tabular-nums">{formatNumber(Math.round(c.declineScore * 100) / 100)}</td>
                    <td className="tabular-nums">
                      {c.representativeLatitude.toFixed(5)}, {c.representativeLongitude.toFixed(5)}
                    </td>
                    <td className="text-right">
                      <Button asChild size="sm" variant="outline">
                        <Link href={`/inspections/nouvelle?treeId=${c.treeId}`}>Inspecter</Link>
                      </Button>
                    </td>
                  </tr>
                ))}
              </DataTable>
            )}
          </QueryView>
          <Button asChild variant="outline">
            <Link href="/inspections/missions/nouvelle">Planifier une mission d’inspection</Link>
          </Button>
        </div>
      )}
    </>
  );
}
