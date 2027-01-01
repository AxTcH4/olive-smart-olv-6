"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Play, Plus, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import {
  DataTable,
  Details,
  EmptyState,
  ErrorAlert,
  Field,
  linkClass,
  PageHeader,
  QueryView,
  StatusBadge,
} from "@/components/common";
import { ParcelPicker } from "@/components/common/parcel-picker";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
import { analysisStatus, formatDate, formatDateTime, formatNumber, shortId, treeName } from "@/lib/labels";
import { analysisSchema } from "@/lib/validation";
import type { AnalysisJobResponse } from "@/types/domain";

const inProgress = (job: AnalysisJobResponse) => job.status === "PENDING" || job.status === "RUNNING";

function useParcelName() {
  const parcels = useQuery(api.supports.parcels ? "parcels" : null, () => api.parcels.list());
  return (parcelId: string) => parcels.data?.find((p) => p.id === parcelId)?.name ?? shortId(parcelId);
}

export function AnalysesPage() {
  const jobs = useQuery("jobs", () => api.analyses.list(), (list) => list.some(inProgress));
  const parcelName = useParcelName();
  return (
    <>
      <PageHeader
        title="Analyse temporelle"
        description="Historique des analyses et suivi de leur état."
        actions={
          <>
            <Button variant="outline" onClick={jobs.reload}>
              <RefreshCw /> Actualiser
            </Button>
            <Button asChild>
              <Link href="/analyses/nouvelle">
                <Plus /> Lancer une analyse
              </Link>
            </Button>
          </>
        }
      />
      <QueryView query={jobs} empty="Aucune analyse">
        {(list) => (
          <DataTable head={["Analyse", "Parcelle", "Période", "Demandée le", "Statut"]}>
            {list.map((job) => (
              <tr key={job.jobId}>
                <td>
                  <Link className={linkClass} href={`/analyses/${job.jobId}`}>
                    {shortId(job.jobId)}
                  </Link>
                </td>
                <td>{parcelName(job.parcelId)}</td>
                <td className="whitespace-nowrap">
                  {formatDate(job.dateFrom)} – {formatDate(job.dateTo)}
                </td>
                <td>{formatDateTime(job.createdAt)}</td>
                <td>
                  <StatusBadge labels={analysisStatus} value={job.status} />
                </td>
              </tr>
            ))}
          </DataTable>
        )}
      </QueryView>
    </>
  );
}

export function AnalysisForm({ parcelId = "" }: { parcelId?: string }) {
  const router = useRouter();
  const [failure, setFailure] = useState<unknown>();
  // période par défaut : les 5 dernières années jusqu'à aujourd'hui, pour couvrir la date de prise de vue des images importées
  const [defaults] = useState(() => ({
    parcelId,
    dateFrom: new Date(Date.now() - 5 * 365 * 86_400_000).toISOString().slice(0, 10),
    dateTo: new Date().toISOString().slice(0, 10),
  }));
  const {
    register,
    control,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(analysisSchema),
    defaultValues: defaults,
  });

  const submit = handleSubmit(async (values) => {
    setFailure(undefined);
    try {
      // 202 Accepted: the job is only queued, never complete at this point.
      const job = await api.analyses.create(values);
      toast.success("Demande d’analyse acceptée. Le traitement se poursuit en arrière-plan.");
      reset();
      router.push(`/analyses/${job.jobId}`);
    } catch (error) {
      setFailure(error);
    }
  });

  return (
    <form onSubmit={submit} noValidate className="max-w-md space-y-4">
      <Controller
        control={control}
        name="parcelId"
        render={({ field }) => (
          <ParcelPicker value={field.value} onChange={field.onChange} error={errors.parcelId?.message} />
        )}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Date de début" error={errors.dateFrom?.message}>
          <Input type="date" {...register("dateFrom")} />
        </Field>
        <Field label="Date de fin" error={errors.dateTo?.message}>
          <Input type="date" {...register("dateTo")} />
        </Field>
      </div>
      {failure ? <ErrorAlert error={failure} /> : null}
      <Button type="submit" disabled={isSubmitting}>
        <Play /> Lancer l’analyse
      </Button>
    </form>
  );
}

export function AnalysisCreatePage() {
  const parcelId = useSearchParams().get("parcelId") ?? "";
  return (
    <>
      <PageHeader
        title="Lancer une analyse temporelle"
        description="Choisissez une parcelle et une période."
        back={{ href: "/analyses", label: "Analyses" }}
      />
      <AnalysisForm key={parcelId} parcelId={parcelId} />
    </>
  );
}

function Indicators({ jobId }: { jobId: string }) {
  const results = useQuery(`results:${jobId}`, () => api.analyses.results(jobId));
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Indicateurs de changement</h2>
      <p className="text-sm text-muted-foreground">
        Les échelles des indicateurs restent à confirmer par l’équipe scientifique : les valeurs sont
        affichées telles quelles.
      </p>
      <QueryView query={results}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState title="Aucun indicateur disponible pour cette analyse" />
          ) : (
            <DataTable
              head={[
                "Arbre",
                "Variation de la surface des houppiers",
                "Variation des indicateurs de vigueur",
                "Score de changement",
                "Calculé le",
              ]}
            >
              {list.map((i) => (
                <tr key={i.treeId}>
                  <td>
                    <Link className={linkClass} href={`/arbres/${i.treeId}`}>
                      {treeName(i.treeId)}
                    </Link>
                  </td>
                  <td>{formatNumber(i.crownAreaVariation)}</td>
                  <td>{formatNumber(i.vegetationVariation)}</td>
                  <td>{formatNumber(i.changeScore)}</td>
                  <td>{formatDateTime(i.computedAt)}</td>
                </tr>
              ))}
            </DataTable>
          )
        }
      </QueryView>
    </section>
  );
}

export function AnalysisDetailPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const job = useQuery(`job:${jobId}`, () => api.analyses.get(jobId), inProgress);
  const parcelName = useParcelName();
  return (
    <>
      <PageHeader title="Suivi de l’analyse" back={{ href: "/analyses", label: "Analyses" }} />
      <QueryView query={job}>
        {(j) => (
          <div className="space-y-6">
            <Card>
              <CardContent>
                <Details
                  items={[
                    ["Statut", <StatusBadge key="s" labels={analysisStatus} value={j.status} />],
                    ["Parcelle", parcelName(j.parcelId)],
                    ["Période", `${formatDate(j.dateFrom)} – ${formatDate(j.dateTo)}`],
                    ["Demandée le", formatDateTime(j.createdAt)],
                    ["Identifiant", j.jobId],
                    ...(j.statusMessage ? ([["Résultat", j.statusMessage]] as [string, string][]) : []),
                  ]}
                />
              </CardContent>
            </Card>
            {inProgress(j) && (
              <p role="status" className="flex items-center gap-2 rounded-lg border bg-card p-4 text-sm">
                <RefreshCw className="size-4 animate-spin" />
                Traitement en cours. Les résultats seront disponibles lorsque l’analyse sera terminée.
              </p>
            )}
            {j.status === "FAILED" && (
              <EmptyState title="L’analyse a échoué">Aucun résultat n’est disponible.</EmptyState>
            )}
            {j.status === "COMPLETED" && <Indicators jobId={j.jobId} />}
          </div>
        )}
      </QueryView>
    </>
  );
}
