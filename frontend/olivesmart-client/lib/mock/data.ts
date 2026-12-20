/** Demonstration data only. Every value here is fictitious. */
import type {
  ChangeIndicatorsDTO,
  CreateAnalysisJobRequest,
  InspectionMission,
  Parcel,
  PolygonGeometry,
  RiskStatus,
  Tree,
  TreeInspection,
  TreeSnapshot,
  User,
} from "@/types/domain";

export const uid = (group: number, n: number) =>
  `${String(group).padStart(8, "0")}-0000-4000-8000-${String(n).padStart(12, "0")}`;

export interface MockJob extends CreateAnalysisJobRequest {
  jobId: string;
  createdAt: string;
  createdBy: string;
  failed?: boolean;
}

export interface MockRisk {
  id: string;
  treeId: string;
  declineScore: number;
  status: RiskStatus;
  evaluatedAt: string;
}

export interface MockDb {
  currentUserId: string | null;
  users: User[];
  parcels: Parcel[];
  trees: Tree[];
  snapshots: TreeSnapshot[];
  jobs: MockJob[];
  indicators: ChangeIndicatorsDTO[];
  risks: MockRisk[];
  missions: InspectionMission[];
  inspections: TreeInspection[];
}

const square = (lon: number, lat: number, size = 0.002): PolygonGeometry => ({
  type: "Polygon",
  coordinates: [
    [
      [lon, lat],
      [lon + size, lat],
      [lon + size, lat - size],
      [lon, lat - size],
      [lon, lat],
    ],
  ],
});

export function seed(): MockDb {
  const at = "2026-11-02T09:00:00Z";
  const admin = uid(1, 1);
  const grower = uid(1, 2);
  const users: User[] = [
    { id: admin, email: "admin@olivesmart.demo", firstName: "Amina", lastName: "Admin", status: "ACTIVE", roles: ["USER", "ADMIN"], createdAt: at, updatedAt: at },
    { id: grower, email: "agriculteur@olivesmart.demo", firstName: "Karim", lastName: "Démo", status: "ACTIVE", roles: ["USER"], createdAt: at, updatedAt: at },
  ];
  const parcels: Parcel[] = [
    { id: uid(2, 1), userId: grower, name: "Parcelle Nord", geometry: square(-9.612, 31.629), createdAt: at, updatedAt: at },
    { id: uid(2, 2), userId: grower, name: "Parcelle Sud", geometry: square(-9.608, 31.625), createdAt: at, updatedAt: at },
    { id: uid(2, 3), userId: admin, name: "Parcelle pilote", geometry: square(-9.616, 31.633), createdAt: at, updatedAt: at },
  ];

  const trees: Tree[] = [];
  const snapshots: TreeSnapshot[] = [];
  const risks: MockRisk[] = [];
  const indicators: ChangeIndicatorsDTO[] = [];
  const profile: [RiskStatus, number][] = [
    ["LOW_RISK", 0.12],
    ["MODERATE_RISK", 0.44],
    ["HIGH_RISK", 0.78],
    ["INSPECTION_REQUIRED", 0.91],
    ["LOW_RISK", 0.08],
    ["HIGH_RISK", 0.73],
  ];
  profile.forEach(([status, score], i) => {
    const n = i + 1;
    const parcelId = i < 4 ? uid(2, 1) : uid(2, 2);
    const [lon, lat] = parcels[i < 4 ? 0 : 1].geometry.coordinates[0][0];
    const treeId = uid(3, n);
    trees.push({
      id: treeId,
      parcelId,
      representativeLatitude: lat - 0.0004 - (i % 2) * 0.0009,
      representativeLongitude: lon + 0.0004 + (Math.floor(i / 2) % 2) * 0.0011,
      status: "TRACKED",
      createdAt: at,
    });
    ["2026-05-10T10:00:00Z", "2026-10-10T10:00:00Z"].forEach((date, k) => {
      snapshots.push({ id: uid(4, n * 10 + k), treeId, acquisitionId: uid(5, k + 1), observationId: uid(6, n * 10 + k), createdAt: date });
    });
    risks.push({ id: uid(7, n), treeId, declineScore: score, status, evaluatedAt: "2026-11-03T08:00:00Z" });
    indicators.push({
      jobId: i < 4 ? uid(8, 1) : uid(8, 2),
      treeId,
      crownAreaVariation: Number((-score / 4).toFixed(2)),
      vegetationVariation: Number((-score / 6).toFixed(2)),
      changeScore: Number((score * 0.93).toFixed(2)),
      computedAt: "2026-11-03T07:50:00Z",
    });
  });

  const period = { dateFrom: "2026-05-01", dateTo: "2026-10-31", createdBy: grower };
  const jobs: MockJob[] = [
    { jobId: uid(8, 1), parcelId: uid(2, 1), ...period, createdAt: "2026-11-03T07:00:00Z" },
    { jobId: uid(8, 2), parcelId: uid(2, 2), ...period, createdAt: "2026-11-03T07:05:00Z" },
    { jobId: uid(8, 3), parcelId: uid(2, 2), ...period, createdAt: "2026-10-01T07:00:00Z", failed: true },
  ];

  const missions: InspectionMission[] = [
    { id: uid(9, 1), title: "Tournée Parcelle Nord", status: "PLANNED", plannedAt: "2026-12-28T08:00:00Z", createdBy: grower },
  ];

  // Deliberately differs from the algorithmic risk: the human label is independent.
  const inspections: TreeInspection[] = [
    { id: uid(10, 1), missionId: uid(9, 1), treeId: uid(3, 3), riskAnalysisId: uid(7, 3), inspectorId: grower, confirmedCondition: "SAIN", notes: "Feuillage normal lors de la visite.", inspectedAt: "2026-11-10T11:00:00Z", photos: [] },
  ];

  return { currentUserId: null, users, parcels, trees, snapshots, jobs, indicators, risks, missions, inspections };
}
