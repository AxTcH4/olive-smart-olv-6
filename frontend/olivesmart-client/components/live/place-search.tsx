"use client";

import { Loader2, Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";

export interface PlaceTarget {
  lat: number;
  lon: number;
  zoom?: number;
  key: number;
}

interface Place {
  label: string;
  lat: number;
  lon: number;
}

/** « 33.88, -5.42 » ou « 33,88 ; -5,42 » : des coordonnées tapées directement, sans appel réseau. */
export function parseCoordinates(text: string): { lat: number; lon: number } | null {
  const m = text
    .trim()
    .match(/^(-?\d+(?:[.,]\d+)?)\s*[,;\s]\s*(-?\d+(?:[.,]\d+)?)$/);
  if (!m) return null;
  const lat = Number(m[1].replace(",", "."));
  const lon = Number(m[2].replace(",", "."));
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return { lat, lon };
}

/**
 * Recherche d'un lieu (ville, douar, adresse) ou de coordonnées, puis déplacement de la carte.
 * Les noms de lieux sont cherchés dans OpenStreetMap (Nominatim), une requête par validation.
 */
export function PlaceSearch({ onGo }: { onGo: (target: PlaceTarget) => void }) {
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<Place[]>([]);
  const [message, setMessage] = useState<string | null>(null);

  const go = (p: { lat: number; lon: number }) => {
    onGo({ lat: p.lat, lon: p.lon, zoom: 17, key: Date.now() });
    setResults([]);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const text = query.trim();
    setMessage(null);
    if (!text) return;
    const coords = parseCoordinates(text);
    if (coords) {
      go(coords);
      return;
    }
    setBusy(true);
    try {
      const url = `https://nominatim.openstreetmap.org/search?format=jsonv2&limit=5&accept-language=fr&q=${encodeURIComponent(text)}`;
      const res = await fetch(url, { headers: { Accept: "application/json" } });
      if (!res.ok) throw new Error(String(res.status));
      const rows = (await res.json()) as { display_name: string; lat: string; lon: string }[];
      const places = rows.map((r) => ({ label: r.display_name, lat: Number(r.lat), lon: Number(r.lon) }));
      if (places.length === 0) setMessage("Aucun lieu trouvé.");
      else if (places.length === 1) go(places[0]);
      else setResults(places);
    } catch {
      setMessage("Recherche indisponible : tapez des coordonnées (ex. 31.63, -8.01) ou déplacez la carte.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative min-w-64 flex-1">
      <form onSubmit={submit} className="flex gap-2">
        <input
          className="h-8 w-full rounded-md border bg-background px-2 text-sm"
          placeholder="Chercher un lieu ou des coordonnées (lat, lon)"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Chercher un lieu"
        />
        <Button type="submit" size="sm" variant="outline" disabled={busy || !query.trim()}>
          {busy ? <Loader2 className="animate-spin" /> : <Search />} Chercher
        </Button>
      </form>
      {message && <p className="mt-1 text-xs text-muted-foreground">{message}</p>}
      {results.length > 0 && (
        <ul className="absolute z-[1000] mt-1 w-full overflow-hidden rounded-md border bg-background text-sm shadow-md">
          {results.map((p) => (
            <li key={`${p.lat},${p.lon}`}>
              <button
                type="button"
                className="w-full px-3 py-2 text-left hover:bg-muted"
                onClick={() => go(p)}
              >
                {p.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
