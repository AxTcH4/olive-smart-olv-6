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

/** Mots trop courants pour désigner un lieu à eux seuls. */
const GENERIC = new Set(["ait", "aït", "el", "al", "sidi", "douar", "oulad", "ouled", "ben", "beni", "tizi", "dar", "ain", "aïn"]);
// Nominatim demande au plus une requête par seconde.
const pause = () => new Promise((r) => setTimeout(r, 1100));

const valid = (lat: number, lon: number) =>
  Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180 ? { lat, lon } : null;

/** 30°45'12"N 7°40'3"W : degrés, minutes, secondes et hémisphère. */
function parseDms(text: string): { lat: number; lon: number } | null {
  const part = String.raw`(\d+(?:[.,]\d+)?)\s*°\s*(?:(\d+(?:[.,]\d+)?)\s*['′]\s*)?(?:(\d+(?:[.,]\d+)?)\s*(?:"|″|''))?\s*([NSEWO])`;
  const m = text.toUpperCase().match(new RegExp(`${part}[\\s,;]*${part}`));
  if (!m) return null;
  const num = (v?: string) => (v ? Number(v.replace(",", ".")) : 0);
  const deg = (d: string, mi?: string, se?: string, h?: string) =>
    (num(d) + num(mi) / 60 + num(se) / 3600) * (h === "S" || h === "W" || h === "O" ? -1 : 1);
  const first = deg(m[1], m[2], m[3], m[4]);
  const second = deg(m[5], m[6], m[7], m[8]);
  return "NS".includes(m[4]) ? valid(first, second) : valid(second, first);
}

/**
 * Coordonnées tapées ou collées, sans appel réseau : « 33.88, -5.42 », « 33,88 ; -5,42 », degrés-minutes-secondes,
 * ou un lien Google Maps (…/@30.75,-7.66,17z ou …!3d30.75!4d-7.66).
 */
export function parseCoordinates(text: string): { lat: number; lon: number } | null {
  const t = text.trim();
  const link = t.match(/!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)/) ?? t.match(/[@=](-?\d+\.\d+),\s*(-?\d+\.\d+)/);
  if (link) return valid(Number(link[1]), Number(link[2]));
  const m = t.match(/^(-?\d+(?:[.,]\d+)?)\s*[,;\s]\s*(-?\d+(?:[.,]\d+)?)$/);
  if (m) return valid(Number(m[1].replace(",", ".")), Number(m[2].replace(",", ".")));
  return parseDms(t);
}

const MOROCCO_CENTER = { lat: 31.8, lon: -7.1 };

async function nominatim(q: string, morocco: boolean): Promise<Place[]> {
  const url =
    `https://nominatim.openstreetmap.org/search?format=jsonv2&limit=5&accept-language=fr` +
    (morocco ? "&countrycodes=ma" : "") +
    `&q=${encodeURIComponent(q)}`;
  const res = await fetch(url, { headers: { Accept: "application/json" } });
  if (!res.ok) throw new Error(String(res.status));
  const rows = (await res.json()) as { display_name: string; lat: string; lon: string }[];
  return rows.map((r) => ({ label: r.display_name, lat: Number(r.lat), lon: Number(r.lon) }));
}

/** Photon tolère les fautes et les variantes d'orthographe ; résultats orientés vers le Maroc. */
async function photon(q: string): Promise<Place[]> {
  const url = `https://photon.komoot.io/api/?limit=5&lang=fr&lat=${MOROCCO_CENTER.lat}&lon=${MOROCCO_CENTER.lon}&q=${encodeURIComponent(q)}`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(String(res.status));
  const data = (await res.json()) as {
    features: { geometry: { coordinates: [number, number] }; properties: Record<string, string | undefined> }[];
  };
  return data.features.map((f) => {
    const p = f.properties;
    const label = [p.name, p.city ?? p.county, p.state, p.country].filter(Boolean).join(", ");
    return { label: `${label} (orthographe approchée)`, lon: f.geometry.coordinates[0], lat: f.geometry.coordinates[1] };
  });
}

/** Cherche le lieu exact, puis une orthographe approchée, puis le lieu le plus proche en retirant les derniers mots. */
export async function searchPlaces(q: string): Promise<{ places: Place[]; note?: string; approximate?: boolean }> {
  let places = await nominatim(q, true);
  if (places.length) return { places };
  await pause();
  places = await nominatim(q, false);
  if (places.length) return { places };
  try {
    places = (await photon(q)).filter((p) => p.label.includes("Maroc"));
    if (places.length)
      return { places, approximate: true, note: "Nom exact introuvable : lieux d'orthographe proche, vérifiez avant de choisir." };
  } catch {
    // Photon indisponible : on passe à la recherche par mots
  }
  const words = q.split(/\s+/).filter(Boolean);
  for (let n = words.length - 1; n >= 1; n--) {
    const shorter = words.slice(0, n).join(" ");
    if (n === 1 && (GENERIC.has(shorter.toLowerCase()) || shorter.length < 4)) break;
    await pause();
    places = await nominatim(shorter, true);
    if (places.length)
      return {
        places,
        approximate: true,
        note: `« ${q} » n'est pas dans OpenStreetMap ; lieu le plus proche trouvé : « ${shorter} ». Affinez ensuite sur la carte.`,
      };
  }
  return { places: [] };
}

/**
 * Recherche d'un lieu (ville, douar, adresse), de coordonnées ou d'un lien Google Maps, puis déplacement de la carte.
 * Les noms sont cherchés dans OpenStreetMap (Nominatim, puis Photon pour les orthographes proches), à la validation.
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
      const { places, note, approximate } = await searchPlaces(text);
      if (places.length === 0)
        setMessage(
          "Lieu introuvable (beaucoup de douars ne sont pas cartographiés) : collez un lien Google Maps ou des coordonnées, ou cherchez la commune voisine.",
        );
      else {
        setMessage(note ?? null);
        // Un résultat approché n'est jamais choisi à la place de l'utilisateur.
        if (places.length === 1 && !approximate) go(places[0]);
        else setResults(places);
      }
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
          placeholder="Lieu, douar, coordonnées ou lien Google Maps"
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
