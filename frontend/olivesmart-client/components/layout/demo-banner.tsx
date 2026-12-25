import { FlaskConical } from "lucide-react";
import { isMockMode } from "@/lib/api";

export function DemoBanner() {
  if (!isMockMode) return null;
  return (
    <p className="flex items-center justify-center gap-2 bg-amber-300 px-4 py-1.5 text-center text-xs font-medium text-amber-950">
      <FlaskConical className="size-4 shrink-0" />
      Mode démonstration : les données affichées ou modifiées sont fictives et ne sont envoyées à aucun serveur.
    </p>
  );
}
