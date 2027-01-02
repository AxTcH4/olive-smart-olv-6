"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import {
  DataTable,
  Details,
  EmptyState,
  linkClass,
  PageHeader,
  QueryView,
  StatusBadge,
} from "@/components/common";
import { ParcelPicker } from "@/components/common/parcel-picker";
import { ParcelMap } from "@/components/map";
import { Card, CardContent } from "@/components/ui/card";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
import {
  formatDate,
  formatDateTime,
  formatNumber,
  riskStatus,
  shortId,
  treeCondition,
  treeName,
  treeStatus,
} from "@/lib/labels";
import { isUuid } from "@/lib/validation";
import type { RiskAssessmentResponse, TreeInspection } from "@/types/domain";
import { treePoints, TreeTable } from "./parcels";

/** Parcel selection kept in local state, preset by `?parcelId=`. */
function useParcelSelection() {
  const preset = useSearchParams().get("parcelId") ?? "";
  const [choice, setChoice] = useState<{ preset: string; value: string }>();
  const parcelId = choice?.preset === preset ? choice.value : preset;
  return {
    parcelId,
    ready: isUuid(parcelId),
    setParcelId: (value: string) => setChoice({ preset, value }),
  };
}

export function TreesPage() {
  const { parcelId, ready, setParcelId } = useParcelSelection();
  const trees = useQuery(ready ? `parcelTrees:${parcelId}` : null, () => api.trees.listByParcel(parcelId));
  const points = useMemo(() => trees.data && treePoints(trees.data), [trees.data]);
  return (
    <>
      <PageHeader title="Suivi des arbres" description="Arbres suivis par parcelle et leur historique." />
      <div className="mb-4 max-w-md">
        <ParcelPicker value={parcelId} onChange={setParcelId} />
      </div>
      {!ready ? (
        <EmptyState title="Choisissez une parcelle" />
      ) : (
        <QueryView query={trees} empty="Aucun arbre suivi sur cette parcelle : lancez d’abord une analyse temporelle, elle enregistre les arbres détectés.">
          {(list) => (
            <div className="space-y-4">
              <ParcelMap points={points} />
              <TreeTable trees={list} />
            </div>
          )}
        </QueryView>
      )}
    </>
  );
}

export function RiskTable({ risks, showTree }: { risks: RiskAssessmentResponse[]; showTree?: boolean }) {
  return (
    <DataTable head={[...(showTree ? ["Arbre"] : []), "Niveau de risque", "Score de risque", "Évalué le"]}>
      {risks.map((r) => (
        <tr key={`${r.treeId}-${r.evaluatedAt}`}>
          {showTree && (
            <td>
              <Link className={linkClass} href={`/arbres/${r.treeId}`}>
                {treeName(r.treeId)}
              </Link>
            </td>
          )}
          <td>
            <StatusBadge labels={riskStatus} value={r.status} />
          </td>
          <td>{formatNumber(r.declineScore)}</td>
          <td>{formatDateTime(r.evaluatedAt)}</td>
        </tr>
      ))}
    </DataTable>
  );
}

const RISK_DISCLAIMER =
  "Le score de risque est un indicateur algorithmique, et non une probabilité. Il ne confirme pas l’état sanitaire d’un arbre.";

export function RisksPage() {
  const { parcelId, ready, setParcelId } = useParcelSelection();
  const risks = useQuery(ready ? `parcelRisks:${parcelId}` : null, () => api.risks.byParcel(parcelId));
  return (
    <>
      <PageHeader title="Niveau de risque" description={RISK_DISCLAIMER} />
      <div className="mb-4 max-w-md">
        <ParcelPicker value={parcelId} onChange={setParcelId} />
      </div>
      {!ready ? (
        <EmptyState title="Choisissez une parcelle" />
      ) : (
        <QueryView query={risks} empty="Aucune évaluation de risque pour cette parcelle : lancez d’abord une analyse temporelle sur deux dates.">
          {(list) => <RiskTable showTree risks={[...list].sort((a, b) => b.declineScore - a.declineScore)} />}
        </QueryView>
      )}
    </>
  );
}

export function InspectionTable({ inspections, showTree }: { inspections: TreeInspection[]; showTree?: boolean }) {
  return (
    <DataTable
      head={[...(showTree ? ["Arbre"] : []), "État sanitaire", "Inspecté le", "Mission", "Notes", "Photos"]}
    >
      {inspections.map((i) => (
        <tr key={i.id}>
          {showTree && (
            <td>
              <Link className={linkClass} href={`/arbres/${i.treeId}`}>
                {treeName(i.treeId)}
              </Link>
            </td>
          )}
          <td>
            <StatusBadge labels={treeCondition} value={i.confirmedCondition} />
          </td>
          <td className="whitespace-nowrap">{formatDate(i.inspectedAt)}</td>
          <td>
            <Link className={linkClass} href={`/inspections/missions/${i.missionId}`}>
              {shortId(i.missionId)}
            </Link>
          </td>
          <td className="max-w-xs">{i.notes || "—"}</td>
          <td>{i.photos?.length ?? "—"}</td>
        </tr>
      ))}
    </DataTable>
  );
}

export function TreeDetailPage() {
  const { treeId } = useParams<{ treeId: string }>();
  const tree = useQuery(`tree:${treeId}`, () => api.trees.get(treeId));
  const snapshots = useQuery(`snapshots:${treeId}`, () => api.trees.snapshots(treeId));
  const risks = useQuery(`treeRisks:${treeId}`, () => api.risks.byTree(treeId));
  const inspections = useQuery(`treeInspections:${treeId}`, () => api.inspections.byTree(treeId));
  const points = useMemo(() => tree.data && treePoints([tree.data]), [tree.data]);

  return (
    <>
      <PageHeader title={treeName(treeId)} back={{ href: "/arbres", label: "Suivi des arbres" }} />
      <div className="space-y-6">
        <QueryView query={tree}>
          {(t) => (
            <div className="grid gap-4 md:grid-cols-2">
              <Card>
                <CardContent>
                  <Details
                    items={[
                      ["Statut de suivi", <StatusBadge key="s" labels={treeStatus} value={t.status} />],
                      ["Suivi depuis le", formatDate(t.createdAt)],
                      ["Latitude", t.representativeLatitude.toFixed(5)],
                      ["Longitude", t.representativeLongitude.toFixed(5)],
                      ["Identifiant", t.id],
                      [
                        "Parcelle",
                        <Link key="p" className={linkClass} href={`/parcelles/${t.parcelId}`}>
                          Voir la parcelle
                        </Link>,
                      ],
                    ]}
                  />
                </CardContent>
              </Card>
              <ParcelMap className="h-64" points={points} />
            </div>
          )}
        </QueryView>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Historique des observations</h2>
          <QueryView query={snapshots} empty="Aucune observation enregistrée">
            {(list) => (
              <DataTable head={["Acquisition", "Observation", "Enregistrée le"]}>
                {list.map((s) => (
                  <tr key={s.id}>
                    <td>{shortId(s.acquisitionId)}</td>
                    <td>{shortId(s.observationId)}</td>
                    <td>{formatDateTime(s.createdAt)}</td>
                  </tr>
                ))}
              </DataTable>
            )}
          </QueryView>
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Évaluations du risque</h2>
          <p className="text-sm text-muted-foreground">{RISK_DISCLAIMER}</p>
          <QueryView query={risks} empty="Aucune évaluation de risque">
            {(list) => <RiskTable risks={list} />}
          </QueryView>
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Historique des inspections</h2>
          <QueryView query={inspections} empty="Aucune inspection enregistrée">
            {(list) => <InspectionTable inspections={list} />}
          </QueryView>
        </section>
      </div>
    </>
  );
}
