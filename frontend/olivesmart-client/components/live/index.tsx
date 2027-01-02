"use client";

import dynamic from "next/dynamic";
import { Skeleton } from "@/components/ui/skeleton";

/** Leaflet needs `window`, so the map is only rendered in the browser. */
export const SatelliteMap = dynamic(() => import("./satellite-map"), {
  ssr: false,
  loading: () => <Skeleton className="h-[560px] w-full" />,
});

export { STATE_COLORS } from "./colors";
export { PlaceSearch, type PlaceTarget } from "./place-search";
