"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ClipboardPen, Plus } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import {
  ContractNotice,
  DataTable,
  Details,
  ErrorAlert,
  Field,
  linkClass,
  PageHeader,
  QueryView,
  StatusBadge,
} from "@/components/common";
import { ParcelMap } from "@/components/map";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
import { formatDateTime, formatNumber, missionStatus, riskStatus, treeCondition, treeName } from "@/lib/labels";
import { inspectionSchema, isUuid, missionSchema } from "@/lib/validation";
import { TREE_CONDITIONS, type InspectionCandidate, type RiskStatus } from "@/types/domain";

const MISSIONS = "/inspections/missions";
const NEW_INSPECTION = "/inspections/nouvelle";

const MARKERS: Record<RiskStatus, string> = {
  LOW_RISK: "#15803d",
  MODERATE_RISK: "#b45309",
  HIGH_RISK: "#c2410c",
  INSPECTION_REQUIRED: "#b91c1c",
};

export function CandidatesPage() {
  const candidates = useQuery("candidates", () => api.inspections.candidates());
  const points = useMemo(
    () =>
      candidates.data?.map((c) => ({
        id: c.treeId,
        latitude: c.representativeLatitude,
        longitude: c.representativeLongitude,
        label: `${treeName(c.treeId)} · ${riskStatus[c.status].label}`,
        color: MARKERS[c.status],
      })),
    [candidates.data],
  );
  return (
    <>
      <PageHeader
        title="Arbres à inspecter"
        description="Arbres candidats à l’inspection, avec leur position. Le niveau de risque est algorithmique et doit être confirmé sur le terrain."
      />
      <QueryView query={candidates} empty="Aucun arbre à inspecter">
        {(list) => (
          <div className="space-y-4">
            <ParcelMap points={points} />
            <DataTable head={["Arbre", "Niveau de risque", "Score de risque", "Position", "Action"]}>
              {list.map((c) => (
                <tr key={c.riskAnalysisId}>
                  <td>
                    <Link className={linkClass} href={`/arbres/${c.treeId}`}>
                      {treeName(c.treeId)}
                    </Link>
                  </td>
                  <td>
                    <StatusBadge labels={riskStatus} value={c.status} />
                  </td>
                  <td>{formatNumber(c.declineScore)}</td>
                  <td className="whitespace-nowrap">
                    {c.representativeLatitude.toFixed(5)}, {c.representativeLongitude.toFixed(5)}
                  </td>
                  <td>
                    <Button asChild size="sm" variant="outline">
                      <Link href={`${NEW_INSPECTION}?treeId=${c.treeId}`}>Inspecter</Link>
                    </Button>
                  </td>
                </tr>
              ))}
            </DataTable>
          </div>
        )}
      </QueryView>
    </>
  );
}

/** Opening a mission by identifier only needs the documented GET endpoint. */
function OpenMission() {
  const router = useRouter();
  const [missionId, setMissionId] = useState("");
  return (
    <form
      className="flex max-w-lg items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (isUuid(missionId)) router.push(`${MISSIONS}/${missionId}`);
      }}
    >
      <div className="flex-1">
        <Field label="Consulter une mission par identifiant">
          <Input placeholder="UUID" value={missionId} onChange={(e) => setMissionId(e.target.value.trim())} />
        </Field>
      </div>
      <Button type="submit" variant="outline" disabled={!isUuid(missionId)}>
        Ouvrir
      </Button>
    </form>
  );
}

export function MissionsPage() {
  const missions = useQuery(api.supports.missionList ? "missions" : null, () => api.missions.list());
  return (
    <>
      <PageHeader
        title="Missions d’inspection"
        actions={
          <Button asChild>
            <Link href={`${MISSIONS}/nouvelle`}>
              <Plus /> Créer une mission
            </Link>
          </Button>
        }
      />
      <div className="space-y-4">
        {!api.supports.missionList && (
          <ContractNotice>Aucun endpoint ne permet de lister les missions.</ContractNotice>
        )}
        <QueryView query={missions} empty="Aucune mission d’inspection">
          {(list) => (
            <DataTable head={["Mission", "Date prévue", "Statut"]}>
              {list.map((m) => (
                <tr key={m.id}>
                  <td>
                    <Link className={linkClass} href={`${MISSIONS}/${m.id}`}>
                      {m.title}
                    </Link>
                  </td>
                  <td>{formatDateTime(m.plannedAt)}</td>
                  <td>
                    <StatusBadge labels={missionStatus} value={m.status} />
                  </td>
                </tr>
              ))}
            </DataTable>
          )}
        </QueryView>
        <OpenMission />
      </div>
    </>
  );
}

export function MissionCreatePage() {
  const router = useRouter();
  const [failure, setFailure] = useState<unknown>();
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(missionSchema), defaultValues: { title: "", plannedAt: "" } });

  const submit = handleSubmit(async ({ title, plannedAt }) => {
    setFailure(undefined);
    try {
      const mission = await api.missions.create({ title, plannedAt: new Date(plannedAt).toISOString() });
      toast.success("Mission d’inspection créée.");
      reset();
      router.push(`${MISSIONS}/${mission.id}`);
    } catch (error) {
      setFailure(error);
    }
  });

  return (
    <>
      <PageHeader title="Créer une mission d’inspection" back={{ href: MISSIONS, label: "Missions" }} />
      {!api.supports.missionCreate && (
        <ContractNotice>Le corps de la requête POST /api/inspection-missions n’est pas documenté.</ContractNotice>
      )}
      <form onSubmit={submit} noValidate className="mt-4 max-w-md space-y-4">
        <Field label="Titre" error={errors.title?.message}>
          <Input {...register("title")} />
        </Field>
        <Field label="Date prévue" error={errors.plannedAt?.message}>
          <Input type="datetime-local" {...register("plannedAt")} />
        </Field>
        {failure ? <ErrorAlert error={failure} /> : null}
        <Button type="submit" disabled={isSubmitting || !api.supports.missionCreate}>
          Créer la mission
        </Button>
      </form>
    </>
  );
}

export function MissionDetailPage() {
  const { missionId } = useParams<{ missionId: string }>();
  const mission = useQuery(`mission:${missionId}`, () => api.missions.get(missionId));
  return (
    <>
      <PageHeader title="Mission d’inspection" back={{ href: MISSIONS, label: "Missions" }} />
      <QueryView query={mission}>
        {(m) => (
          <div className="space-y-4">
            <Card>
              <CardContent>
                <Details
                  items={[
                    ["Titre", m.title],
                    ["Statut", <StatusBadge key="s" labels={missionStatus} value={m.status} />],
                    ["Date prévue", formatDateTime(m.plannedAt)],
                    ["Identifiant", m.id],
                  ]}
                />
              </CardContent>
            </Card>
            <Button asChild>
              <Link href={`${NEW_INSPECTION}?missionId=${m.id}`}>
                <ClipboardPen /> Saisir une inspection
              </Link>
            </Button>
          </div>
        )}
      </QueryView>
    </>
  );
}

const formSchema = inspectionSchema.extend({ photos: z.array(z.instanceof(File)) });
type FormValues = z.infer<typeof formSchema>;

function InspectionForm({
  candidates,
  treeId,
  missionId,
}: {
  candidates: InspectionCandidate[];
  treeId: string;
  missionId: string;
}) {
  const router = useRouter();
  const [failure, setFailure] = useState<unknown>();
  const [pending, setPending] = useState<FormValues>();
  const missions = useQuery(api.supports.missionList ? "missions" : null, () => api.missions.list());
  const preset = candidates.find((c) => c.treeId === treeId);
  const {
    register,
    control,
    handleSubmit,
    reset,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: {
      missionId,
      treeId: preset?.treeId ?? "",
      riskAnalysisId: preset?.riskAnalysisId ?? "",
      notes: "",
      photos: [],
    },
  });

  async function save({ photos, ...values }: FormValues) {
    setFailure(undefined);
    try {
      // Without an upload endpoint there is no storageReference to send.
      const uploaded = api.supports.photoUpload
        ? await Promise.all(photos.map((file) => api.photos.upload(file)))
        : [];
      await api.inspections.create({ ...values, photos: uploaded });
      toast.success("Inspection enregistrée.");
      reset();
      router.push(`/arbres/${values.treeId}`);
    } catch (error) {
      setFailure(error);
    }
  }

  return (
    <>
      <form onSubmit={handleSubmit(setPending)} noValidate className="max-w-lg space-y-4">
        {api.supports.missionList ? (
          <Controller
            control={control}
            name="missionId"
            render={({ field }) => (
              <Field label="Mission d’inspection" error={errors.missionId?.message}>
                <NativeSelect className="w-full" {...field}>
                  <NativeSelectOption value="">Sélectionnez une mission</NativeSelectOption>
                  {missions.data?.map((m) => (
                    <NativeSelectOption key={m.id} value={m.id}>
                      {m.title}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            )}
          />
        ) : (
          <Field label="Identifiant de la mission" error={errors.missionId?.message}>
            <Input placeholder="UUID" {...register("missionId")} />
          </Field>
        )}
        <Field label="Arbre à inspecter" error={errors.treeId?.message ?? errors.riskAnalysisId?.message}>
          <NativeSelect
            className="w-full"
            {...register("treeId", {
              onChange: (event) =>
                setValue(
                  "riskAnalysisId",
                  candidates.find((c) => c.treeId === event.target.value)?.riskAnalysisId ?? "",
                ),
            })}
          >
            <NativeSelectOption value="">Sélectionnez un arbre candidat</NativeSelectOption>
            {candidates.map((c) => (
              <NativeSelectOption key={c.riskAnalysisId} value={c.treeId}>
                {treeName(c.treeId)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">État sanitaire constaté</legend>
          <p className="text-xs text-muted-foreground">
            Renseignez uniquement ce que vous observez sur le terrain.
          </p>
          <div className="flex gap-4">
            {TREE_CONDITIONS.map((condition) => (
              <label key={condition} className="flex items-center gap-2 text-sm">
                <input type="radio" value={condition} className="size-4 accent-primary" {...register("confirmedCondition")} />
                {treeCondition[condition].label}
              </label>
            ))}
          </div>
          {errors.confirmedCondition && (
            <p role="alert" className="text-sm text-destructive">
              {errors.confirmedCondition.message}
            </p>
          )}
        </fieldset>
        <Field label="Notes">
          <Textarea rows={4} {...register("notes")} />
        </Field>
        {api.supports.photoUpload ? (
          <Controller
            control={control}
            name="photos"
            render={({ field }) => (
              <Field label="Photos" hint="Images uniquement.">
                <Input
                  type="file"
                  accept="image/*"
                  multiple
                  onChange={(e) => field.onChange(Array.from(e.target.files ?? []))}
                />
              </Field>
            )}
          />
        ) : (
          <ContractNotice>
            Le téléversement des photos n’est pas défini : l’inspection sera envoyée sans photo.
          </ContractNotice>
        )}
        {failure ? <ErrorAlert error={failure} /> : null}
        <Button type="submit" disabled={isSubmitting}>
          Enregistrer l’inspection
        </Button>
      </form>

      <AlertDialog open={!!pending} onOpenChange={(open) => !open && setPending(undefined)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Enregistrer cette inspection ?</AlertDialogTitle>
            <AlertDialogDescription>
              {pending &&
                `${treeName(pending.treeId)} : état sanitaire « ${treeCondition[pending.confirmedCondition].label} ». L’inspection sera ajoutée à l’historique de l’arbre.`}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <AlertDialogAction onClick={() => pending && save(pending)}>Confirmer</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}

export function InspectionCreatePage() {
  const params = useSearchParams();
  const treeId = params.get("treeId") ?? "";
  const missionId = params.get("missionId") ?? "";
  const candidates = useQuery("candidates", () => api.inspections.candidates());
  return (
    <>
      <PageHeader title="Saisir une inspection" back={{ href: "/inspections/candidats", label: "Arbres à inspecter" }} />
      <QueryView query={candidates} empty="Aucun arbre à inspecter">
        {(list) => (
          <InspectionForm key={`${treeId}:${missionId}`} candidates={list} treeId={treeId} missionId={missionId} />
        )}
      </QueryView>
    </>
  );
}
