/**
 * Domain vocabulary of the sprint documentation (Sprint 2, §3 and §5).
 * Enum values are technical identifiers and must never be translated.
 */

export const ROLE_CODES = ["USER", "ADMIN"] as const;
export const USER_STATUSES = ["ACTIVE", "DISABLED"] as const;
export const TREE_STATUSES = ["TRACKED", "UNRESOLVED", "INACTIVE"] as const;
export const ANALYSIS_STATUSES = ["PENDING", "RUNNING", "COMPLETED", "FAILED"] as const;
export const RISK_STATUSES = [
  "LOW_RISK",
  "MODERATE_RISK",
  "HIGH_RISK",
  "INSPECTION_REQUIRED",
] as const;
export const TREE_CONDITIONS = ["SAIN", "STRESSE", "MORT"] as const;
export const MISSION_STATUSES = [
  "DRAFT",
  "PLANNED",
  "IN_PROGRESS",
  "COMPLETED",
  "CANCELLED",
] as const;

export type RoleCode = (typeof ROLE_CODES)[number];
export type UserStatus = (typeof USER_STATUSES)[number];
export type TreeStatus = (typeof TREE_STATUSES)[number];
export type AnalysisStatus = (typeof ANALYSIS_STATUSES)[number];
export type RiskStatus = (typeof RISK_STATUSES)[number];
export type TreeCondition = (typeof TREE_CONDITIONS)[number];
export type MissionStatus = (typeof MISSION_STATUSES)[number];

/** GeoJSON Polygon, positions as [longitude, latitude]. CRS not yet finalised (§2.1.2 I). */
export interface PolygonGeometry {
  type: "Polygon";
  coordinates: [number, number][][];
}

export interface User {
  id: string;
  email: string;
  firstName: string;
  lastName: string;
  status: UserStatus;
  roles: RoleCode[];
  createdAt: string;
  updatedAt: string;
}

export interface Parcel {
  id: string;
  userId: string;
  name: string;
  geometry: PolygonGeometry;
  createdAt: string;
  updatedAt: string;
}

/** Documented request DTO (§5.3). */
export interface CreateAnalysisJobRequest {
  parcelId: string;
  dateFrom: string;
  dateTo: string;
}

/** Documented response DTO (§5.3). */
export interface AnalysisJobResponse {
  jobId: string;
  parcelId: string;
  dateFrom: string;
  dateTo: string;
  status: AnalysisStatus;
  createdAt: string;
  /** Business outcome of the job (e.g. "no image available"); present on the real Change Analysis API. */
  statusMessage?: string | null;
}

/** Documented, with illustrative indicators (§5.3). */
export interface ChangeIndicatorsDTO {
  jobId: string;
  treeId: string;
  crownAreaVariation: number;
  vegetationVariation: number;
  changeScore: number;
  computedAt: string;
}

/** Documented response DTO (§5.3). */
export interface RiskAssessmentResponse {
  treeId: string;
  declineScore: number;
  status: RiskStatus;
  evaluatedAt: string;
}

export interface Tree {
  id: string;
  parcelId: string;
  representativeLatitude: number;
  representativeLongitude: number;
  status: TreeStatus;
  createdAt: string;
}

export interface TreeSnapshot {
  id: string;
  treeId: string;
  acquisitionId: string;
  observationId: string;
  createdAt: string;
}

export interface InspectionCandidate {
  treeId: string;
  parcelId: string;
  riskAnalysisId: string;
  declineScore: number;
  status: RiskStatus;
  representativeLatitude: number;
  representativeLongitude: number;
}

export interface InspectionPhotoInput {
  storageReference: string;
  capturedAt: string;
}

/** Documented request DTO (§5.3). */
export interface CreateInspectionRequest {
  missionId: string;
  treeId: string;
  riskAnalysisId: string;
  confirmedCondition: TreeCondition;
  notes: string;
  photos: InspectionPhotoInput[];
}

export interface TreeInspection {
  id: string;
  missionId: string;
  treeId: string;
  riskAnalysisId?: string | null;
  inspectorId: string;
  confirmedCondition: TreeCondition;
  notes?: string | null;
  inspectedAt: string;
  photos?: InspectionPhotoInput[];
}

export interface InspectionMission {
  id: string;
  title: string;
  status: MissionStatus;
  plannedAt: string;
  createdBy: string;
}
