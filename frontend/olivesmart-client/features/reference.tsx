"use client";

import { Download } from "lucide-react";
import { useState } from "react";
import { EmptyState, Field, PageHeader, QueryView } from "@/components/common";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
import { treeCondition } from "@/lib/labels";
import { TREE_CONDITIONS, type TreeInspection } from "@/types/domain";
import { InspectionTable } from "./trees";

/** JSON is the documented exchange format; records are exported as received. */
function download(records: TreeInspection[]) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(records, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "donnees-de-reference.json";
  link.click();
  URL.revokeObjectURL(url);
}

export function ReferenceDataPage() {
  const [condition, setCondition] = useState("");
  const data = useQuery("reference", () => api.inspections.referenceData());
  const filtered = data.data?.filter((i) => !condition || i.confirmedCondition === condition) ?? [];
  return (
    <>
      <PageHeader
        title="Données de référence"
        description="Résultats des inspections validées, pour l’évaluation et l’amélioration des modèles."
        actions={
          <Button onClick={() => download(filtered)} disabled={filtered.length === 0}>
            <Download /> Exporter (JSON)
          </Button>
        }
      />
      <QueryView query={data} empty="Aucune inspection validée">
        {() => (
          <div className="space-y-4">
            <div className="max-w-xs">
              <Field label="État sanitaire">
                <NativeSelect value={condition} onChange={(e) => setCondition(e.target.value)}>
                  <NativeSelectOption value="">Tous</NativeSelectOption>
                  {TREE_CONDITIONS.map((c) => (
                    <NativeSelectOption key={c} value={c}>
                      {treeCondition[c].label}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            </div>
            {filtered.length === 0 ? (
              <EmptyState title="Aucune inspection ne correspond au filtre" />
            ) : (
              <InspectionTable showTree inspections={filtered} />
            )}
          </div>
        )}
      </QueryView>
    </>
  );
}
