/**
 * Real adapter: only the public endpoints of Sprint 2, §5.2.
 * No query parameters are documented, so none are sent.
 */
import { z } from "zod";
import type { OliveSmartApi } from "./contract";
import { ContractUndefinedError } from "./errors";
import { request } from "./http";
import * as s from "./schemas";

const id = encodeURIComponent;

const undefinedContract = (operation: string) => (): Promise<never> =>
  Promise.reject(new ContractUndefinedError(operation));

export const gatewayApi: OliveSmartApi = {
  supports: {
    login: false,
    userWrite: false,
    parcels: false,
    missionList: false,
    missionCreate: false,
    photoUpload: false,
  },
  auth: {
    login: undefinedContract("connexion et émission des jetons"),
    logout: async () => {},
  },
  users: {
    me: () => request("GET", "/api/users/me", s.user),
    list: () => request("GET", "/api/users", z.array(s.user)),
    get: (userId) => request("GET", `/api/users/${id(userId)}`, s.user),
    // Endpoints are listed, but no request body is documented.
    create: undefinedContract("corps de POST /api/users"),
    update: undefinedContract("corps de PATCH /api/users/{userId}"),
    replaceRoles: undefinedContract("corps de PUT /api/users/{userId}/roles"),
  },
  parcels: {
    list: undefinedContract("endpoints des parcelles"),
    get: undefinedContract("endpoints des parcelles"),
    create: undefinedContract("endpoints des parcelles"),
    update: undefinedContract("endpoints des parcelles"),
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
    listByParcel: (parcelId) =>
      request("GET", `/api/parcels/${id(parcelId)}/trees`, z.array(s.tree)),
    get: (treeId) => request("GET", `/api/trees/${id(treeId)}`, s.tree),
    snapshots: (treeId) =>
      request("GET", `/api/trees/${id(treeId)}/snapshots`, z.array(s.treeSnapshot)),
  },
  risks: {
    byTree: (treeId) =>
      request("GET", `/api/trees/${id(treeId)}/risk-assessments`, z.array(s.riskAssessment)),
    byParcel: (parcelId) =>
      request(
        "GET",
        `/api/parcels/${id(parcelId)}/risk-assessments`,
        z.array(s.riskAssessment),
      ),
  },
  inspections: {
    candidates: () =>
      request("GET", "/api/inspections/candidates", z.array(s.inspectionCandidate)),
    create: (body) => request("POST", "/api/inspections", s.createdInspection, body),
    byTree: (treeId) =>
      request("GET", `/api/trees/${id(treeId)}/inspections`, z.array(s.inspection)),
    referenceData: () =>
      request("GET", "/api/reference-data/inspections", z.array(s.inspection)),
  },
  missions: {
    list: undefinedContract("liste des missions d’inspection"),
    get: (missionId) =>
      request("GET", `/api/inspection-missions/${id(missionId)}`, s.mission),
    create: undefinedContract("corps de POST /api/inspection-missions"),
  },
  photos: {
    upload: undefinedContract("téléversement des photos"),
  },
};
