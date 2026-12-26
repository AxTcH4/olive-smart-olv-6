/**
 * Real adapter: only the public endpoints of Sprint 2, §5.2.
 * No query parameters are documented, so none are sent.
 */
import { z } from "zod";
import type { OliveSmartApi } from "./contract";
import { ContractUndefinedError } from "./errors";
import { request, setAccessTokenProvider } from "./http";
import * as s from "./schemas";

const id = encodeURIComponent;

const MISSIONS_KEY = "olivesmart.missionIds";
const readMissionIds = (): string[] => {
  try {
    return JSON.parse(window.localStorage.getItem(MISSIONS_KEY) ?? "[]");
  } catch {
    return [];
  }
};

// Token issued by User Service through the Gateway (POST /api/auth/login). Kept in sessionStorage only.
const TOKEN_KEY = "olivesmart.accessToken";
const readToken = () => (typeof window === "undefined" ? null : window.sessionStorage.getItem(TOKEN_KEY));
setAccessTokenProvider(readToken);

const realParcel = z.object({
  id: z.union([z.string(), z.number()]),
  ownerId: z.union([z.string(), z.number()]),
  name: z.string(),
  geometry: z.object({ type: z.literal("Polygon"), coordinates: z.array(z.array(z.tuple([z.number(), z.number()]))) }),
  createdAt: z.string(),
  updatedAt: z.string(),
});
const toParcel = (p: z.infer<typeof realParcel>) => ({
  id: String(p.id),
  userId: String(p.ownerId),
  name: p.name,
  geometry: p.geometry,
  createdAt: p.createdAt,
  updatedAt: p.updatedAt,
});
const realTree = z.object({
  id: z.string(),
  parcelId: z.string().nullable(),
  representativeLatitude: z.number().nullable(),
  representativeLongitude: z.number().nullable(),
  status: z.string().nullable(),
});
// Tree Tracking defines no status values (spec UNSPECIFIED): a tracked tree is shown as TRACKED.
const toTree = (t: z.infer<typeof realTree>, createdAt = "") => ({
  id: t.id,
  parcelId: t.parcelId ?? "",
  representativeLatitude: t.representativeLatitude ?? 0,
  representativeLongitude: t.representativeLongitude ?? 0,
  status: "TRACKED" as const,
  createdAt,
});
const legacySnapshotSchema = z.array(
  z.object({ snapshotId: z.union([z.string(), z.number()]), treeId: z.string(), acquisitionDate: z.string() }),
);
const legacySnapshots = (treeId: string) =>
  request("GET", `/api/trees/${encodeURIComponent(treeId)}/snapshots`, legacySnapshotSchema);
const toSnapshot = (x: z.infer<typeof legacySnapshotSchema>[number]) => ({
  id: String(x.snapshotId),
  treeId: x.treeId,
  acquisitionId: "—",
  observationId: "—",
  createdAt: x.acquisitionDate,
});
const firstSeen = async (treeId: string) =>
  (await legacySnapshots(treeId)).map((x) => x.acquisitionDate).sort()[0] ?? "";

// The real GET /api/users/me returns {id, email, fullName, role}; adapted to the UI's User shape.
const realUser = z
  .object({ id: z.union([z.string(), z.number()]), email: z.string(), fullName: z.string(), role: z.string() })
  .transform((u) => {
    const [firstName, ...rest] = u.fullName.split(" ");
    const now = new Date().toISOString();
    return {
      id: String(u.id),
      email: u.email,
      firstName,
      lastName: rest.join(" "),
      status: "ACTIVE" as const,
      roles: [u.role === "ADMIN" ? ("ADMIN" as const) : ("USER" as const)],
      createdAt: now,
      updatedAt: now,
    };
  });

const undefinedContract = (operation: string) => (): Promise<never> =>
  Promise.reject(new ContractUndefinedError(operation));

export const gatewayApi: OliveSmartApi = {
  supports: {
    login: true,
    userWrite: false,
    parcels: true,
    missionList: true,
    missionCreate: true,
    photoUpload: false,
  },
  auth: {
    login: async (email, password) => {
      const res = await request("POST", "/api/auth/login", z.object({ accessToken: z.string() }), { email, password });
      window.sessionStorage.setItem(TOKEN_KEY, res.accessToken);
    },
    logout: async () => {
      window.sessionStorage.removeItem(TOKEN_KEY);
    },
  },
  users: {
    me: () => request("GET", "/api/users/me", realUser),
    list: () => request("GET", "/api/users", z.array(s.user)),
    get: (userId) => request("GET", `/api/users/${id(userId)}`, s.user),
    // Endpoints are listed, but no request body is documented.
    create: undefinedContract("corps de POST /api/users"),
    update: undefinedContract("corps de PATCH /api/users/{userId}"),
    replaceRoles: undefinedContract("corps de PUT /api/users/{userId}/roles"),
  },
  // User Service parcels (numeric ids). Tree Tracking resolves a numeric parcel id for GET /api/parcels/{id}/trees.
  parcels: {
    list: async () => (await request("GET", "/api/parcels", z.array(realParcel))).map(toParcel),
    get: async (parcelId) => toParcel(await request("GET", `/api/parcels/${id(parcelId)}`, realParcel)),
    create: async (draft) =>
      toParcel(await request("POST", "/api/parcels", realParcel, { name: draft.name, geometry: draft.geometry })),
    update: async (parcelId, draft) =>
      toParcel(await request("PUT", `/api/parcels/${id(parcelId)}`, realParcel, { name: draft.name, geometry: draft.geometry })),
  },
  imagery: {
    upload: (file, acquisitionDate, gsdCm) => {
      const form = new FormData();
      form.append("file", file);
      form.append("acquisitionDate", acquisitionDate);
      if (gsdCm !== undefined) form.append("gsdCm", String(gsdCm));
      return request(
        "POST",
        "/api/tree-changes/imagery",
        z.object({
          imageId: z.string(),
          acquisitionDate: z.string(),
          footprint: z.object({
            type: z.literal("Polygon"),
            coordinates: z.array(z.array(z.tuple([z.number(), z.number()]))),
          }),
          gsdM: z.number(),
          georeferencing: z.enum(["GEOTIFF", "EXIF_GPS"]),
        }),
        form,
      );
    },
  },
  analyses: {
    create: ({ parcelId, dateFrom, dateTo }) =>
      request("POST", "/api/tree-changes/jobs", s.analysisJob, {
        parcelId,
        dateFrom,
        dateTo,
      }),
    list: () => request("GET", "/api/tree-changes/jobs", z.array(s.analysisJob)),
    get: (jobId) => request("GET", `/api/tree-changes/jobs/${id(jobId)}`, s.analysisJob),
    results: (jobId) =>
      request(
        "GET",
        `/api/tree-changes/jobs/${id(jobId)}/results`,
        z.array(s.changeIndicators),
      ),
  },
  trees: {
    listByParcel: async (parcelId) => {
      const rows = await request("GET", `/api/parcels/${id(parcelId)}/trees`, z.array(realTree));
      return rows.map((r) => toTree(r));
    },
    get: async (treeId) => toTree(await request("GET", `/api/trees/${id(treeId)}`, realTree), await firstSeen(treeId)),
    snapshots: async (treeId) => (await legacySnapshots(treeId)).map(toSnapshot),
  },
  risks: {
    byTree: (treeId) =>
      request("GET", `/api/trees/${id(treeId)}/risk-assessments`, z.array(s.riskAssessment)),
    // Decline Risk keys parcels by UUID while User Service parcels are numeric: aggregate the parcel's trees instead.
    byParcel: async (parcelId) => {
      const trees = await request("GET", `/api/parcels/${id(parcelId)}/trees`, z.array(realTree));
      const perTree = await Promise.all(
        trees.map((t) => request("GET", `/api/trees/${id(t.id)}/risk-assessments`, z.array(s.riskAssessment))),
      );
      return perTree.flat();
    },
  },
  inspections: {
    // Field Inspection returns only {treeId, riskAnalysisId}; the details come from Tree Tracking and Decline Risk.
    candidates: async () => {
      const rows = await request(
        "GET",
        "/api/inspections/candidates",
        z.array(z.object({ treeId: z.string(), riskAnalysisId: z.string() })),
      );
      return Promise.all(
        rows.map(async (c) => {
          const [tree, risks] = await Promise.all([
            request("GET", `/api/trees/${id(c.treeId)}`, realTree),
            request("GET", `/api/trees/${id(c.treeId)}/risk-assessments`, z.array(s.riskAssessment)),
          ]);
          const risk = [...risks].sort((a, b) => b.evaluatedAt.localeCompare(a.evaluatedAt))[0];
          return {
            treeId: c.treeId,
            parcelId: tree.parcelId ?? "",
            riskAnalysisId: c.riskAnalysisId,
            declineScore: risk?.declineScore ?? 0,
            status: risk?.status ?? "INSPECTION_REQUIRED",
            representativeLatitude: tree.representativeLatitude ?? 0,
            representativeLongitude: tree.representativeLongitude ?? 0,
          };
        }),
      );
    },
    create: async (body) => {
      const r = await request("POST", "/api/inspections", z.object({ id: z.string() }), body);
      return { inspectionId: r.id };
    },
    byTree: (treeId) =>
      request("GET", `/api/trees/${id(treeId)}/inspections`, z.array(s.inspection)),
    // Reference data carries no mission or inspector (they are not part of the exported record).
    referenceData: async () => {
      const rows = await request(
        "GET",
        "/api/reference-data/inspections",
        z.array(
          z.object({
            inspectionId: z.string(),
            treeId: z.string(),
            riskAnalysisId: z.string().nullish(),
            confirmedCondition: z.enum(["SAIN", "STRESSE", "MORT"]),
            inspectedAt: z.string(),
          }),
        ),
      );
      return rows.map((r) => ({ ...r, id: r.inspectionId, missionId: "", inspectorId: "" }));
    },
  },
  missions: {
    // Field Inspection has no mission list endpoint (none in the spec): this browser remembers the ids it created.
    list: async () => {
      const ids = readMissionIds();
      const found = await Promise.all(
        ids.map((m) => request("GET", `/api/inspection-missions/${id(m)}`, s.mission).catch(() => null)),
      );
      return found.filter((m): m is NonNullable<typeof m> => m !== null);
    },
    get: (missionId) =>
      request("GET", `/api/inspection-missions/${id(missionId)}`, s.mission),
    create: async (draft) => {
      const m = await request("POST", "/api/inspection-missions", s.mission, {
        title: draft.title,
        plannedAt: draft.plannedAt ? new Date(draft.plannedAt).toISOString() : undefined,
      });
      window.localStorage.setItem(MISSIONS_KEY, JSON.stringify([m.id, ...readMissionIds()]));
      return m;
    },
  },
  photos: {
    upload: undefinedContract("téléversement des photos"),
  },
};
