/**
 * Response shapes.
 *
 * DOCUMENTED (Sprint 2, §5.3): AnalysisJobResponse, ChangeIndicatorsDTO,
 * RiskAssessmentResponse.
 *
 * PROVISIONAL: everything else. The endpoints are listed in §5.2 but no
 * response DTO is given, so these follow the class diagrams (§3.1) and the
 * sequence diagrams (§4.2). Replace them here when the backend confirms.
 */
import { z } from "zod";
import {
  ANALYSIS_STATUSES,
  MISSION_STATUSES,
  RISK_STATUSES,
  ROLE_CODES,
  TREE_CONDITIONS,
  TREE_STATUSES,
  USER_STATUSES,
} from "@/types/domain";

// ---- Documented ----

export const analysisJob = z.object({
  jobId: z.string(),
  parcelId: z.string(),
  dateFrom: z.string(),
  dateTo: z.string(),
  status: z.enum(ANALYSIS_STATUSES),
  createdAt: z.string(),
  statusMessage: z.string().nullish(),
});

export const changeIndicators = z.object({
  jobId: z.string(),
  treeId: z.string(),
  crownAreaVariation: z.number(),
  vegetationVariation: z.number(),
  changeScore: z.number(),
  computedAt: z.string(),
});

export const riskAssessment = z.object({
  treeId: z.string(),
  declineScore: z.number(),
  status: z.enum(RISK_STATUSES),
  evaluatedAt: z.string(),
});

// ---- Provisional ----

export const user = z.object({
  id: z.string(),
  email: z.string(),
  firstName: z.string(),
  lastName: z.string(),
  status: z.enum(USER_STATUSES),
  roles: z.array(z.enum(ROLE_CODES)),
  createdAt: z.string(),
  updatedAt: z.string(),
});

export const tree = z.object({
  id: z.string(),
  parcelId: z.string(),
  representativeLatitude: z.number(),
  representativeLongitude: z.number(),
  status: z.enum(TREE_STATUSES),
  createdAt: z.string(),
});

export const treeSnapshot = z.object({
  id: z.string(),
  treeId: z.string(),
  acquisitionId: z.string(),
  observationId: z.string(),
  createdAt: z.string(),
});

export const inspectionCandidate = z.object({
  treeId: z.string(),
  parcelId: z.string(),
  riskAnalysisId: z.string(),
  declineScore: z.number(),
  status: z.enum(RISK_STATUSES),
  representativeLatitude: z.number(),
  representativeLongitude: z.number(),
});

export const inspection = z.object({
  id: z.string(),
  missionId: z.string(),
  treeId: z.string(),
  riskAnalysisId: z.string().nullish(),
  inspectorId: z.string(),
  confirmedCondition: z.enum(TREE_CONDITIONS),
  notes: z.string().nullish(),
  inspectedAt: z.string(),
  photos: z
    .array(z.object({ storageReference: z.string(), capturedAt: z.string() }))
    .optional(),
});

/** Figure 14: "201 Created + inspectionId". */
export const createdInspection = z.object({ inspectionId: z.string() });

export const mission = z.object({
  id: z.string(),
  title: z.string(),
  status: z.enum(MISSION_STATUSES),
  plannedAt: z.string(),
  createdBy: z.string(),
});
