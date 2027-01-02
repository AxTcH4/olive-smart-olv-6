"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { CalendarRange, ImageUp, Pencil, PenTool, Radar } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import {
  ContractNotice,
  DataTable,
  EmptyState,
  ErrorAlert,
  Field,
  linkClass,
  PageHeader,
  QueryView,
  StatusBadge,
} from "@/components/common";
import { ParcelMap } from "@/components/map";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
import type { ParcelDraft } from "@/lib/api/contract";
import { errorMessage } from "@/lib/api/errors";
import { formatDate, formatNumber, riskStatus, treeName, treeStatus } from "@/lib/labels";
import { areaHa, roundHa } from "@/lib/geo";
import { parcelSchema } from "@/lib/validation";
import type { Parcel, RiskAssessmentResponse, Tree } from "@/types/domain";
import { ParcelTabs, riskColor, useParcelSpace } from "./parcel-space";

function ParcelsNotice() {
  return (
    <ContractNotice>
      Les endpoints de gestion des parcelles du User Service restent à spécifier. Aucune requête
      n’est envoyée pour les consulter ou les enregistrer.
    </ContractNotice>
  );
}

export function ParcelsPage() {
  const parcels = useQuery(api.supports.parcels ? "parcels" : null, () => api.parcels.list());
  return (
    <>
      <PageHeader
        title="Mes parcelles"
        description="Vos parcelles agricoles et leur délimitation géographique. Chaque parcelle regroupe ses arbres, ses analyses, son niveau de risque et les arbres à inspecter."
        actions={
          <>
            <Button asChild variant="outline">
              <Link href="/parcelles/nouvelle">
                <ImageUp /> Importer une parcelle
              </Link>
            </Button>
            <Button asChild>
              <Link href="/direct">
                <PenTool /> Dessiner une parcelle
              </Link>
            </Button>
          </>
        }
      />
      {!api.supports.parcels && <ParcelsNotice />}
      <QueryView query={parcels}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState title="Aucune parcelle">
              Dessinez une parcelle dans la détection en direct, ou importez une image drone : son emprise devient la parcelle.
            </EmptyState>
          ) : (
            <div className="space-y-4">
              <ParcelMap shapes={list.map((p) => ({ id: p.id, name: p.name, geometry: p.geometry }))} />
              <DataTable head={["Parcelle", "Surface", "Créée le", "Modifiée le", ""]}>
                {list.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <Link className={linkClass} href={`/parcelles/${p.id}`}>
                        {p.name}
                      </Link>
                    </td>
                    <td className="tabular-nums">{formatNumber(roundHa(areaHa(p.geometry)))} ha</td>
                    <td>{formatDate(p.createdAt)}</td>
                    <td>{formatDate(p.updatedAt)}</td>
                    <td className="text-right">
                      <Link className={linkClass} href={`/direct?parcelle=${encodeURIComponent(p.id)}`}>
                        Détecter en direct
                      </Link>
                    </td>
                  </tr>
                ))}
              </DataTable>
            </div>
          )
        }
      </QueryView>
    </>
  );
}

function ParcelForm({ parcel }: { parcel?: Parcel }) {
  const router = useRouter();
  const {
    register,
    control,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ParcelDraft>({
    resolver: zodResolver(parcelSchema),
    defaultValues: parcel ? { name: parcel.name, geometry: parcel.geometry } : { name: "" },
  });

  const submit = handleSubmit(async (draft) => {
    try {
      const saved = parcel
        ? await api.parcels.update(parcel.id, draft)
        : await api.parcels.create(draft);
      toast.success(parcel ? "Parcelle modifiée." : "Parcelle enregistrée.");
      reset();
      router.push(`/parcelles/${saved.id}`);
    } catch (error) {
      toast.error(errorMessage(error));
    }
  });

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <div className="max-w-md">
        <Field label="Nom de la parcelle" error={errors.name?.message}>
          <Input {...register("name")} />
        </Field>
      </div>
      <Controller
        control={control}
        name="geometry"
        render={({ field }) => (
          <div className="space-y-1.5">
            <p className="text-sm font-medium">Délimitation</p>
            <p className="text-xs text-muted-foreground">
              Outil polygone : cliquez chaque sommet puis le premier pour fermer. Les outils d’édition
              et de suppression modifient le contour.
            </p>
            <ParcelMap className="h-[28rem]" editable={{ value: field.value, onChange: field.onChange }} />
            <p className="text-sm text-muted-foreground" aria-live="polite">
              {field.value
                ? `Contour défini : ${field.value.coordinates[0].length - 1} sommets.`
                : "Aucun contour dessiné."}
            </p>
            {errors.geometry && (
              <p role="alert" className="text-sm text-destructive">
                {errors.geometry.message ?? errors.geometry.coordinates?.[0]?.message ?? "Contour invalide."}
              </p>
            )}
          </div>
        )}
      />
      <Button type="submit" disabled={isSubmitting || !api.supports.parcels}>
        Enregistrer la parcelle
      </Button>
    </form>
  );
}

/** The parcel is created by uploading an image: its footprint becomes the parcel geometry. */
function ParcelUploadForm() {
  const router = useRouter();
  const today = new Date().toISOString().slice(0, 10);
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [date, setDate] = useState(today);
  const [gsdCm, setGsdCm] = useState("1.7");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>();

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!file || busy) return;
    const gsd = Number(gsdCm.replace(",", "."));
    if (!(gsd > 0)) {
      setFailure(new Error("La taille du pixel doit être un nombre positif."));
      return;
    }
    setBusy(true);
    setFailure(undefined);
    try {
      const image = await api.imagery.upload(file, date, gsd);
      const parcel = await api.parcels.create({
        name: name.trim() || file.name.replace(/\.[^.]+$/, ""),
        geometry: image.footprint,
      });
      toast.success("Parcelle importée");
      router.push(`/parcelles/${parcel.id}`);
    } catch (error) {
      setFailure(error);
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate className="max-w-md space-y-4">
      <Field label="Image (GeoTIFF ou JPEG géolocalisé)">
        <Input type="file" accept=".tif,.tiff,.jpg,.jpeg" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      </Field>
      <Field label="Nom de la parcelle" hint="Facultatif : par défaut, le nom du fichier.">
        <Input value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <Field label="Date de prise de vue">
        <Input type="date" value={date} max={today} onChange={(e) => setDate(e.target.value)} />
      </Field>
      <Field
        label="Taille du pixel (cm)"
        hint="Utilisée uniquement pour un JPEG sans géoréférencement (vue verticale supposée). Un GeoTIFF porte sa propre résolution."
      >
        <Input inputMode="decimal" value={gsdCm} onChange={(e) => setGsdCm(e.target.value)} />
      </Field>
      {failure ? <ErrorAlert error={failure} /> : null}
      <Button type="submit" disabled={!file || busy}>
        <ImageUp /> {busy ? "Import en cours…" : "Importer la parcelle"}
      </Button>
    </form>
  );
}

export function ParcelCreatePage() {
  return (
    <>
      <PageHeader
        title="Importer une parcelle"
        description="L’emprise de l’image devient la parcelle. Lancez ensuite une analyse pour détecter les oliviers."
        back={{ href: "/parcelles", label: "Parcelles" }}
      />
      <ParcelUploadForm />
    </>
  );
}

export function ParcelEditPage() {
  const { parcelId } = useParams<{ parcelId: string }>();
  const parcel = useQuery(`parcel:${parcelId}`, () => api.parcels.get(parcelId));
  return (
    <>
      <PageHeader title="Modifier la parcelle" back={{ href: `/parcelles/${parcelId}`, label: "Parcelle" }} />
      <QueryView query={parcel}>{(p) => <ParcelForm key={p.updatedAt} parcel={p} />}</QueryView>
    </>
  );
}

export function TreeTable({ trees, risks }: { trees: Tree[]; risks?: Map<string, RiskAssessmentResponse> }) {
  // Avec les risques (espace parcelle), les arbres les plus à risque viennent en premier.
  const rows = risks
    ? [...trees].sort((a, b) => (risks.get(b.id)?.declineScore ?? -1) - (risks.get(a.id)?.declineScore ?? -1))
    : trees;
  return (
    <DataTable
      head={["Arbre", "Statut de suivi", ...(risks ? ["Dernier niveau de risque", "Score"] : []), "Latitude", "Longitude"]}
    >
      {rows.map((t) => (
        <tr key={t.id}>
          <td>
            <Link className={linkClass} href={`/arbres/${t.id}`}>
              {treeName(t.id)}
            </Link>
          </td>
          <td>
            <StatusBadge labels={treeStatus} value={t.status} />
          </td>
          {risks && <RiskCells risk={risks.get(t.id)} />}
          <td>{t.representativeLatitude.toFixed(5)}</td>
          <td>{t.representativeLongitude.toFixed(5)}</td>
        </tr>
      ))}
    </DataTable>
  );
}

function RiskCells({ risk }: { risk?: RiskAssessmentResponse }) {
  return risk ? (
    <>
      <td>
        <StatusBadge labels={riskStatus} value={risk.status} />
      </td>
      <td className="tabular-nums">{formatNumber(Math.round(risk.declineScore * 100) / 100)}</td>
    </>
  ) : (
    <>
      <td className="text-muted-foreground">Non évalué</td>
      <td>—</td>
    </>
  );
}

export const treePoints = (trees: Tree[], risks?: Map<string, RiskAssessmentResponse>) =>
  trees.map((t) => {
    const r = risks?.get(t.id);
    return {
      id: t.id,
      latitude: t.representativeLatitude,
      longitude: t.representativeLongitude,
      label: r ? `${treeName(t.id)} · ${riskStatus[r.status].label}` : treeName(t.id),
      ...(risks ? { color: riskColor(r?.status) } : {}),
    };
  });

export function ParcelDetailPage() {
  const { parcelId } = useParams<{ parcelId: string }>();
  const parcel = useQuery(api.supports.parcels ? `parcel:${parcelId}` : null, () => api.parcels.get(parcelId));
  const trees = useQuery(`parcelTrees:${parcelId}`, () => api.trees.listByParcel(parcelId));
  const shapes = useMemo(
    () => parcel.data && [{ id: parcel.data.id, name: parcel.data.name, geometry: parcel.data.geometry }],
    [parcel.data],
  );
  const space = useParcelSpace(parcelId);
  const points = useMemo(() => trees.data && treePoints(trees.data, space.latest), [trees.data, space.latest]);

  return (
    <>
      <PageHeader
        title={parcel.data?.name ?? "Parcelle"}
        back={{ href: "/parcelles", label: "Mes parcelles" }}
        description={
          parcel.data
            ? `${formatNumber(roundHa(areaHa(parcel.data.geometry)))} ha · créée le ${formatDate(parcel.data.createdAt)}`
            : undefined
        }
        actions={
          <>
            {api.supports.parcels && (
              <Button asChild variant="outline">
                <Link href={`/parcelles/${parcelId}/modifier`}>
                  <Pencil /> Modifier
                </Link>
              </Button>
            )}
            <Button asChild variant="outline">
              <Link href={`/risques?parcelId=${parcelId}`}>Niveaux de risque</Link>
            </Button>
            <Button asChild variant="outline">
              <Link href={`/direct?parcelle=${encodeURIComponent(parcelId)}`}>
                <Radar /> Détecter en direct
              </Link>
            </Button>
            <Button asChild>
              <Link href={`/analyses/nouvelle?parcelId=${parcelId}`}>
                <CalendarRange /> Lancer une analyse
              </Link>
            </Button>
          </>
        }
      />
      {!api.supports.parcels && <ParcelsNotice />}
      <ParcelTabs
        space={space}
        treeCount={trees.data?.length}
        map={
          (parcel.data || parcel.error || parcel.loading) && (
            <QueryView query={parcel}>{() => <ParcelMap shapes={shapes} points={points} />}</QueryView>
          )
        }
        trees={
          <QueryView
            query={trees}
            empty="Aucun arbre suivi sur cette parcelle : lancez d’abord une analyse temporelle, elle enregistre les arbres détectés."
          >
            {(list) => <TreeTable trees={list} risks={space.latest} />}
          </QueryView>
        }
      />
    </>
  );
}
