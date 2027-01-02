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
  it("lit les degrés-minutes-secondes et les liens Google Maps", () => {
    const dms = parseCoordinates(`30°45'00"N 7°39'36"W`);
    expect(dms?.lat).toBeCloseTo(30.75, 4);
    expect(dms?.lon).toBeCloseTo(-7.66, 4);
    expect(parseCoordinates("https://www.google.com/maps/@30.7512,-7.6601,17z")).toEqual({ lat: 30.7512, lon: -7.6601 });
    expect(parseCoordinates("https://www.google.com/maps/place/X/data=!3d30.75!4d-7.66")).toEqual({ lat: 30.75, lon: -7.66 });
  });
});
