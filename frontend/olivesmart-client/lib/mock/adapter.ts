/** In-browser mock backend. Never performs a network request. */
import type { OliveSmartApi } from "@/lib/api/contract";
import { ApiRequestError } from "@/lib/api/errors";
import {
  TREE_CONDITIONS,
  type AnalysisJobResponse,
  type AnalysisStatus,
  type ChangeIndicatorsDTO,
  type User,
} from "@/types/domain";
import { seed, type MockDb, type MockJob } from "./data";

const STORAGE_KEY = "olivesmart.mock.v1";
let db: MockDb | null = null;

function load(): MockDb {
  if (db) return db;
  try {
    const saved = globalThis.sessionStorage?.getItem(STORAGE_KEY);
    if (saved) db = JSON.parse(saved) as MockDb;
  } catch {
    // Unreadable storage: fall back to the seed.
  }
  return (db ??= seed());
}

function save() {
  try {
    globalThis.sessionStorage?.setItem(STORAGE_KEY, JSON.stringify(db));
  } catch {
    // Storage full or unavailable: keep the data in memory only.
  }
}

export function resetMock() {
  db = seed();
  save();
}

const fail = (status: number, message = "") => new ApiRequestError(status, "MOCK", message);

/** Runs a handler asynchronously and returns a detached copy, like a real call. */
async function reply<T>(handler: (data: MockDb) => T): Promise<T> {
  await Promise.resolve();
  const result = handler(load());
  save();
  return structuredClone(result);
}

function me(data: MockDb): User {
  const user = data.users.find((u) => u.id === data.currentUserId);
  if (!user || user.status !== "ACTIVE") throw fail(401);
  return user;
}

function admin(data: MockDb) {
  if (!me(data).roles.includes("ADMIN")) throw fail(403);
}

function find<T extends { id: string }>(items: T[], itemId: string): T {
  const item = items.find((i) => i.id === itemId);
  if (!item) throw fail(404);
  return item;
}

function ownParcel(data: MockDb, parcelId: string) {
  const parcel = find(data.parcels, parcelId);
  if (parcel.userId !== me(data).id) throw fail(403);
  return parcel;
}

function ownTree(data: MockDb, treeId: string) {
  const tree = find(data.trees, treeId);
  ownParcel(data, tree.parcelId);
  return tree;
}

const ownTreeIds = (data: MockDb) => {
  const userId = me(data).id;
  const parcels = new Set(data.parcels.filter((p) => p.userId === userId).map((p) => p.id));
  return new Set(data.trees.filter((t) => parcels.has(t.parcelId)).map((t) => t.id));
};

/** Simulated asynchronous progress: PENDING, then RUNNING, then COMPLETED. */
export function mockJobStatus(job: MockJob, now = Date.now()): AnalysisStatus {
  if (job.failed) return "FAILED";
  const age = now - Date.parse(job.createdAt);
  if (age < 4_000) return "PENDING";
  if (age < 10_000) return "RUNNING";
  return "COMPLETED";
}

const jobResponse = (job: MockJob): AnalysisJobResponse => ({
  jobId: job.jobId,
  parcelId: job.parcelId,
  dateFrom: job.dateFrom,
  dateTo: job.dateTo,
  status: mockJobStatus(job),
  createdAt: job.createdAt,
});

function ownJob(data: MockDb, jobId: string) {
  const job = data.jobs.find((j) => j.jobId === jobId);
  if (!job) throw fail(404);
  ownParcel(data, job.parcelId);
  return job;
}

const now = () => new Date().toISOString();

export const mockApi: OliveSmartApi = {
  supports: {
    login: true,
    userWrite: true,
    parcels: true,
    missionList: true,
    missionCreate: true,
    photoUpload: true,
  },
  auth: {
    // Demo only: any non-empty password is accepted, none is stored.
    login: (email) =>
      reply((data) => {
        const user = data.users.find((u) => u.email.toLowerCase() === email.toLowerCase());
        if (!user || user.status !== "ACTIVE") throw fail(401, "Compte de démonstration inconnu ou désactivé.");
        data.currentUserId = user.id;
      }),
    logout: () =>
      reply((data) => {
        data.currentUserId = null;
      }),
  },
  users: {
    me: () => reply(me),
    list: () =>
      reply((data) => {
        admin(data);
        return data.users;
      }),
    get: (userId) =>
      reply((data) => {
        if (me(data).id !== userId) admin(data);
        return find(data.users, userId);
      }),
    create: (draft) =>
      reply((data) => {
        admin(data);
        if (data.users.some((u) => u.email.toLowerCase() === draft.email.toLowerCase())) {
          throw fail(409, "Adresse électronique déjà utilisée.");
        }
        const user: User = { ...draft, id: crypto.randomUUID(), status: "ACTIVE", createdAt: now(), updatedAt: now() };
        data.users.push(user);
        return user;
      }),
    update: (userId, draft) =>
      reply((data) => {
        if (me(data).id !== userId) admin(data);
        return Object.assign(find(data.users, userId), draft, { updatedAt: now() });
      }),
    replaceRoles: (userId, roles) =>
      reply((data) => {
        admin(data);
        if (roles.length === 0) throw fail(400, "Au moins un rôle est requis.");
        return Object.assign(find(data.users, userId), { roles, updatedAt: now() });
      }),
  },
  parcels: {
    list: () =>
      reply((data) => {
        const userId = me(data).id;
        return data.parcels.filter((p) => p.userId === userId);
      }),
    get: (parcelId) => reply((data) => ownParcel(data, parcelId)),
    create: (draft) =>
      reply((data) => {
        const parcel = { ...draft, id: crypto.randomUUID(), userId: me(data).id, createdAt: now(), updatedAt: now() };
        data.parcels.push(parcel);
        return parcel;
      }),
    update: (parcelId, draft) =>
      reply((data) => Object.assign(ownParcel(data, parcelId), draft, { updatedAt: now() })),
  },
  imagery: {
    // Deterministic footprint (about 90 m x 60 m near Meknès) so the mock flow works without a backend.
    upload: (_file, acquisitionDate, gsdCm) =>
      reply(() => ({
        imageId: crypto.randomUUID(),
        acquisitionDate,
        footprint: {
          type: "Polygon" as const,
          coordinates: [
            [
              [-5.4226, 33.8872],
              [-5.4216, 33.8872],
              [-5.4216, 33.8878],
              [-5.4226, 33.8878],
              [-5.4226, 33.8872],
            ],
          ],
        },
        gsdM: (gsdCm ?? 1.7) / 100,
        georeferencing: "EXIF_GPS" as const,
      })),
  },
  analyses: {
    create: ({ parcelId, dateFrom, dateTo }) =>
      reply((data) => {
        ownParcel(data, parcelId);
        if (dateFrom > dateTo) throw fail(400, "Période invalide.");
        const job: MockJob = { jobId: crypto.randomUUID(), parcelId, dateFrom, dateTo, createdAt: now(), createdBy: me(data).id };
        data.jobs.push(job);
        return jobResponse(job);
      }),
    list: () =>
      reply((data) => {
        const userId = me(data).id;
        return data.jobs
          .filter((j) => data.parcels.some((p) => p.id === j.parcelId && p.userId === userId))
          .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
          .map(jobResponse);
      }),
    get: (jobId) => reply((data) => jobResponse(ownJob(data, jobId))),
    results: (jobId) =>
      reply((data): ChangeIndicatorsDTO[] => {
        const job = ownJob(data, jobId);
        if (mockJobStatus(job) !== "COMPLETED") throw fail(409, "Résultats non disponibles.");
        const stored = data.indicators.filter((i) => i.jobId === jobId);
        if (stored.length > 0) return stored;
        const generated = data.trees
          .filter((t) => t.parcelId === job.parcelId)
          .map((tree, i) => ({
            jobId,
            treeId: tree.id,
            crownAreaVariation: -0.04 * (i + 1),
            vegetationVariation: -0.02 * (i + 1),
            changeScore: 0.15 * (i + 1),
            computedAt: now(),
          }));
        data.indicators.push(...generated);
        return generated;
      }),
  },
  trees: {
    listByParcel: (parcelId) =>
      reply((data) => {
        ownParcel(data, parcelId);
        return data.trees.filter((t) => t.parcelId === parcelId);
      }),
    get: (treeId) => reply((data) => ownTree(data, treeId)),
    snapshots: (treeId) =>
      reply((data) => {
        ownTree(data, treeId);
        return data.snapshots.filter((s) => s.treeId === treeId);
      }),
  },
  risks: {
    byTree: (treeId) =>
      reply((data) => {
        ownTree(data, treeId);
        return data.risks
          .filter((r) => r.treeId === treeId)
          .map(({ declineScore, status, evaluatedAt }) => ({ treeId, declineScore, status, evaluatedAt }));
      }),
    byParcel: (parcelId) =>
      reply((data) => {
        ownParcel(data, parcelId);
        const ids = new Set(data.trees.filter((t) => t.parcelId === parcelId).map((t) => t.id));
        return data.risks
          .filter((r) => ids.has(r.treeId))
          .map(({ treeId, declineScore, status, evaluatedAt }) => ({ treeId, declineScore, status, evaluatedAt }));
      }),
  },
  inspections: {
    candidates: () =>
      reply((data) => {
        const mine = ownTreeIds(data);
        return data.risks
          .filter((r) => mine.has(r.treeId) && (r.status === "HIGH_RISK" || r.status === "INSPECTION_REQUIRED"))
          .sort((a, b) => b.declineScore - a.declineScore)
          .map((r) => {
            const tree = find(data.trees, r.treeId);
            return {
              treeId: r.treeId,
              parcelId: tree.parcelId,
              riskAnalysisId: r.id,
              declineScore: r.declineScore,
              status: r.status,
              representativeLatitude: tree.representativeLatitude,
              representativeLongitude: tree.representativeLongitude,
            };
          });
      }),
    create: (body) =>
      reply((data) => {
        ownTree(data, body.treeId);
        find(data.missions, body.missionId);
        if (!TREE_CONDITIONS.includes(body.confirmedCondition)) throw fail(400, "État sanitaire invalide.");
        if (find(data.risks, body.riskAnalysisId).treeId !== body.treeId) {
          throw fail(409, "La référence de risque ne correspond pas à l’arbre.");
        }
        const inspectionId = crypto.randomUUID();
        data.inspections.push({ ...body, id: inspectionId, inspectorId: me(data).id, inspectedAt: now() });
        return { inspectionId };
      }),
    byTree: (treeId) =>
      reply((data) => {
        ownTree(data, treeId);
        return data.inspections.filter((i) => i.treeId === treeId);
      }),
    referenceData: () =>
      reply((data) => {
        const mine = ownTreeIds(data);
        return data.inspections.filter((i) => mine.has(i.treeId));
      }),
  },
  missions: {
    list: () => reply((data) => data.missions.filter((m) => m.createdBy === me(data).id)),
    get: (missionId) =>
      reply((data) => {
        const mission = find(data.missions, missionId);
        if (mission.createdBy !== me(data).id) throw fail(403);
        return mission;
      }),
    create: (draft) =>
      reply((data) => {
        const mission = { ...draft, id: crypto.randomUUID(), status: "PLANNED" as const, createdBy: me(data).id };
        data.missions.push(mission);
        return mission;
      }),
  },
  photos: {
    upload: (file) =>
      reply(() => {
        if (!file.type.startsWith("image/")) throw fail(415);
        return {
          storageReference: `demo/${crypto.randomUUID()}/${file.name}`,
          capturedAt: new Date(file.lastModified).toISOString(),
        };
      }),
  },
};
