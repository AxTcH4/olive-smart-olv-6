import { describe, expect, it } from "vitest";
import { parseCoordinates } from "@/components/live/place-search";

describe("parseCoordinates", () => {
  it("lit des coordonnées décimales", () => {
    expect(parseCoordinates("31.63, -8.01")).toEqual({ lat: 31.63, lon: -8.01 });
    expect(parseCoordinates("31,63 ; -8,01")).toEqual({ lat: 31.63, lon: -8.01 });
  });
  it("refuse un nom de lieu ou des valeurs hors limites", () => {
    expect(parseCoordinates("Marrakech")).toBeNull();
    expect(parseCoordinates("120, 10")).toBeNull();
  });
});
