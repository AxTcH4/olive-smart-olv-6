import { describe, expect, it } from "vitest";
import * as labels from "@/lib/labels";
import { analysisSchema, inspectionSchema, parcelSchema, userSchema } from "@/lib/validation";
import { ANALYSIS_STATUSES, RISK_STATUSES, TREE_CONDITIONS } from "@/types/domain";

const id = "11111111-1111-4111-8111-111111111111";

describe("form validation", () => {
  it("accepts a one-day period and rejects a reversed or missing one", () => {
    const base = { parcelId: id, dateFrom: "2026-05-01", dateTo: "2026-05-01" };
    expect(analysisSchema.safeParse(base).success).toBe(true);
    expect(analysisSchema.safeParse({ ...base, dateTo: "2026-04-30" }).success).toBe(false);
    expect(analysisSchema.safeParse({ ...base, dateFrom: "" }).success).toBe(false);
    expect(analysisSchema.safeParse({ ...base, parcelId: "12" }).success).toBe(false);
  });

  it("requires a closed GeoJSON polygon", () => {
    const ring = [[-9.61, 31.62], [-9.6, 31.62], [-9.6, 31.61], [-9.61, 31.62]];
    const check = (coordinates: number[][]) =>
      parcelSchema.safeParse({ name: "P", geometry: { type: "Polygon", coordinates: [coordinates] } }).success;
    expect(check(ring)).toBe(true);
    expect(check(ring.slice(0, 3))).toBe(false);
    expect(check([...ring.slice(0, 3), [-9.59, 31.6]])).toBe(false);
    expect(parcelSchema.safeParse({ name: "P" }).success).toBe(false);
  });

  it("requires a documented condition and at least one role", () => {
    const inspection = { missionId: id, treeId: id, riskAnalysisId: id, notes: "" };
    expect(inspectionSchema.safeParse(inspection).success).toBe(false);
    expect(inspectionSchema.safeParse({ ...inspection, confirmedCondition: "MALADE" }).success).toBe(false);
    expect(inspectionSchema.safeParse({ ...inspection, confirmedCondition: "MORT" }).success).toBe(true);
    expect(userSchema.safeParse({ email: "a@b.co", firstName: "a", lastName: "b", roles: [] }).success).toBe(false);
  });
});

describe("French labels", () => {
  it("cover exactly the documented values", () => {
    expect(Object.keys(labels.analysisStatus)).toEqual([...ANALYSIS_STATUSES]);
    expect(Object.keys(labels.riskStatus)).toEqual([...RISK_STATUSES]);
    expect(Object.keys(labels.treeCondition)).toEqual([...TREE_CONDITIONS]);
  });
});
