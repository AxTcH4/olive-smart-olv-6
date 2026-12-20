"use client";

import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
import { errorMessage } from "@/lib/api/errors";
import { Field } from ".";

/**
 * Parcel selection. Without a documented parcel list endpoint, the identifier
 * is typed by hand so the documented operations stay usable.
 */
export function ParcelPicker({
  value,
  onChange,
  error,
}: {
  value: string;
  onChange: (parcelId: string) => void;
  error?: string;
}) {
  const parcels = useQuery(api.supports.parcels ? "parcels" : null, () => api.parcels.list());

  if (!api.supports.parcels) {
    return (
      <Field
        label="Identifiant de la parcelle"
        error={error}
        hint="Saisie manuelle : les endpoints des parcelles ne sont pas encore définis."
      >
        <Input value={value} placeholder="UUID" onChange={(e) => onChange(e.target.value.trim())} />
      </Field>
    );
  }

  return (
    <Field
      label="Parcelle"
      error={error ?? (parcels.error ? errorMessage(parcels.error) : undefined)}
    >
      <NativeSelect className="w-full" value={value} onChange={(e) => onChange(e.target.value)}>
        <NativeSelectOption value="">
          {parcels.loading ? "Chargement…" : "Sélectionnez une parcelle"}
        </NativeSelectOption>
        {parcels.data?.map((p) => (
          <NativeSelectOption key={p.id} value={p.id}>
            {p.name}
          </NativeSelectOption>
        ))}
      </NativeSelect>
    </Field>
  );
}
