"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { CalendarRange, Pencil, Plus } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMemo } from "react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import {
  ContractNotice,
  DataTable,
  EmptyState,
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
import { formatDate, treeName, treeStatus } from "@/lib/labels";
import { parcelSchema } from "@/lib/validation";
import type { Parcel, Tree } from "@/types/domain";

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
        title="Parcelles"
        description="Vos parcelles agricoles et leur délimitation géographique."
        actions={
          <Button asChild>
            <Link href="/parcelles/nouvelle">
              <Plus /> Créer une parcelle
            </Link>
          </Button>
        }
      />
      {!api.supports.parcels && <ParcelsNotice />}
      <QueryView query={parcels}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState title="Aucune parcelle">Créez une parcelle en dessinant son contour.</EmptyState>
          ) : (
            <div className="space-y-4">
              <ParcelMap shapes={list.map((p) => ({ id: p.id, name: p.name, geometry: p.geometry }))} />
              <DataTable head={["Parcelle", "Créée le", "Modifiée le"]}>
                {list.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <Link className={linkClass} href={`/parcelles/${p.id}`}>
                        {p.name}
                      </Link>
                    </td>
                    <td>{formatDate(p.createdAt)}</td>
                    <td>{formatDate(p.updatedAt)}</td>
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

export function ParcelCreatePage() {
  return (
    <>
      <PageHeader title="Créer une parcelle" back={{ href: "/parcelles", label: "Parcelles" }} />
      {!api.supports.parcels && (
        <div className="mb-4">
          <ParcelsNotice />
        </div>
      )}
      <ParcelForm />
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

export function TreeTable({ trees }: { trees: Tree[] }) {
  return (
    <DataTable head={["Arbre", "Statut de suivi", "Latitude", "Longitude"]}>
      {trees.map((t) => (
        <tr key={t.id}>
          <td>
            <Link className={linkClass} href={`/arbres/${t.id}`}>
              {treeName(t.id)}
            </Link>
          </td>
          <td>
            <StatusBadge labels={treeStatus} value={t.status} />
          </td>
          <td>{t.representativeLatitude.toFixed(5)}</td>
          <td>{t.representativeLongitude.toFixed(5)}</td>
        </tr>
      ))}
    </DataTable>
  );
}

export const treePoints = (trees: Tree[]) =>
  trees.map((t) => ({
    id: t.id,
    latitude: t.representativeLatitude,
    longitude: t.representativeLongitude,
    label: treeName(t.id),
  }));

export function ParcelDetailPage() {
  const { parcelId } = useParams<{ parcelId: string }>();
  const parcel = useQuery(api.supports.parcels ? `parcel:${parcelId}` : null, () => api.parcels.get(parcelId));
  const trees = useQuery(`parcelTrees:${parcelId}`, () => api.trees.listByParcel(parcelId));
  const shapes = useMemo(
    () => parcel.data && [{ id: parcel.data.id, name: parcel.data.name, geometry: parcel.data.geometry }],
    [parcel.data],
  );
  const points = useMemo(() => trees.data && treePoints(trees.data), [trees.data]);

  return (
    <>
      <PageHeader
        title={parcel.data?.name ?? "Parcelle"}
        back={{ href: "/parcelles", label: "Parcelles" }}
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
            <Button asChild>
              <Link href={`/analyses/nouvelle?parcelId=${parcelId}`}>
                <CalendarRange /> Lancer une analyse
              </Link>
            </Button>
          </>
        }
      />
      {!api.supports.parcels && <ParcelsNotice />}
      <div className="space-y-4">
        {(parcel.data || parcel.error || parcel.loading) && (
          <QueryView query={parcel}>{() => <ParcelMap shapes={shapes} points={points} />}</QueryView>
        )}
        <h2 className="text-lg font-semibold">Arbres suivis</h2>
        <QueryView query={trees} empty="Aucun arbre suivi sur cette parcelle">
          {(list) => <TreeTable trees={list} />}
        </QueryView>
      </div>
    </>
  );
}
