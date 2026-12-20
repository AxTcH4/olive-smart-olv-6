import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiRequestError, ContractUndefinedError } from "@/lib/api/errors";
import { gatewayApi } from "@/lib/api/gateway";
import { request, setAccessTokenProvider } from "@/lib/api/http";
import { analysisJob } from "@/lib/api/schemas";
import type { CreateInspectionRequest } from "@/types/domain";

const GATEWAY = "http://localhost:8080";
const ID = "11111111-1111-4111-8111-111111111111";

const respond = (data: unknown, status = 200) =>
  new Response(
    JSON.stringify({ success: true, message: "ok", data, timestamp: "2026-12-05T10:00:00Z", error: null }),
    { status },
  );

const job = { jobId: ID, parcelId: ID, dateFrom: "2026-01-01", dateTo: "2026-12-01", status: "PENDING", createdAt: "2026-12-05T10:00:00Z" };

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  vi.unstubAllGlobals();
  setAccessTokenProvider(() => null);
});

const sent = () => {
  const [url, init] = fetchMock.mock.calls[0];
  return { url, method: init.method, body: init.body && JSON.parse(init.body), headers: init.headers };
};

describe("documented read operations", () => {
  const cases: [string, () => Promise<unknown>, string, unknown][] = [
    ["users.me", () => gatewayApi.users.me(), "/api/users/me", null],
    ["users.list", () => gatewayApi.users.list(), "/api/users", []],
    ["users.get", () => gatewayApi.users.get(ID), `/api/users/${ID}`, null],
    ["analyses.list", () => gatewayApi.analyses.list(), "/api/tree-changes/jobs", []],
    ["analyses.get", () => gatewayApi.analyses.get(ID), `/api/tree-changes/jobs/${ID}`, job],
    ["analyses.results", () => gatewayApi.analyses.results(ID), `/api/tree-changes/jobs/${ID}/results`, []],
    ["trees.listByParcel", () => gatewayApi.trees.listByParcel(ID), `/api/parcels/${ID}/trees`, []],
    ["trees.get", () => gatewayApi.trees.get(ID), `/api/trees/${ID}`, null],
    ["trees.snapshots", () => gatewayApi.trees.snapshots(ID), `/api/trees/${ID}/snapshots`, []],
    ["risks.byTree", () => gatewayApi.risks.byTree(ID), `/api/trees/${ID}/risk-assessments`, []],
    ["risks.byParcel", () => gatewayApi.risks.byParcel(ID), `/api/parcels/${ID}/risk-assessments`, []],
    ["inspections.candidates", () => gatewayApi.inspections.candidates(), "/api/inspections/candidates", []],
    ["inspections.byTree", () => gatewayApi.inspections.byTree(ID), `/api/trees/${ID}/inspections`, []],
    ["inspections.referenceData", () => gatewayApi.inspections.referenceData(), "/api/reference-data/inspections", []],
    ["missions.get", () => gatewayApi.missions.get(ID), `/api/inspection-missions/${ID}`, null],
  ];

  it.each(cases)("%s uses GET on the exact path without query or body", async (_, call, path, data) => {
    fetchMock.mockResolvedValue(respond(data));
    // `null` payloads are rejected by validation; only the request matters here.
    await call().catch(() => {});
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(sent()).toMatchObject({ url: `${GATEWAY}${path}`, method: "GET", body: undefined });
  });
});

describe("documented write operations", () => {
  it("creates an analysis job with exactly parcelId, dateFrom and dateTo", async () => {
    fetchMock.mockResolvedValue(respond(job, 202));
    const extra = { parcelId: ID, dateFrom: "2026-01-01", dateTo: "2026-12-01", extra: true };
    await expect(gatewayApi.analyses.create(extra)).resolves.toMatchObject({ status: "PENDING" });
    expect(sent()).toMatchObject({ url: `${GATEWAY}/api/tree-changes/jobs`, method: "POST" });
    expect(sent().body).toStrictEqual({ parcelId: ID, dateFrom: "2026-01-01", dateTo: "2026-12-01" });
  });

  it("creates an inspection with the documented body", async () => {
    fetchMock.mockResolvedValue(respond({ inspectionId: ID }, 201));
    const body: CreateInspectionRequest = {
      missionId: ID,
      treeId: ID,
      riskAnalysisId: ID,
      confirmedCondition: "STRESSE",
      notes: "Observation terrain",
      photos: [{ storageReference: "object-key", capturedAt: "2026-12-05T10:00:00Z" }],
    };
    await gatewayApi.inspections.create(body);
    expect(sent()).toMatchObject({ url: `${GATEWAY}/api/inspections`, method: "POST" });
    expect(sent().body).toStrictEqual(body);
  });
});

describe("undefined contracts", () => {
  const draft = { name: "p", geometry: { type: "Polygon" as const, coordinates: [] } };
  it.each([
    () => gatewayApi.auth.login("a@b.c", "x"),
    () => gatewayApi.users.create({ email: "a@b.c", firstName: "a", lastName: "b", roles: ["USER"] }),
    () => gatewayApi.users.update(ID, { firstName: "a", lastName: "b", status: "ACTIVE" }),
    () => gatewayApi.users.replaceRoles(ID, ["USER"]),
    () => gatewayApi.parcels.list(),
    () => gatewayApi.parcels.get(ID),
    () => gatewayApi.parcels.create(draft),
    () => gatewayApi.parcels.update(ID, draft),
    () => gatewayApi.missions.list(),
    () => gatewayApi.missions.create({ title: "t", plannedAt: "2026-12-28T08:00:00Z" }),
    () => gatewayApi.photos.upload(new File([], "a.png")),
  ])("sends nothing (%#)", async (call) => {
    await expect(call()).rejects.toBeInstanceOf(ContractUndefinedError);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("HTTP handling", () => {
  it("refuses internal and non-Gateway paths", async () => {
    for (const path of ["/internal/inspection-candidates", "http://localhost:8081/api/users"]) {
      await expect(request("GET", path, analysisJob)).rejects.toThrow("Chemin non public");
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("maps the shared error envelope", async () => {
    fetchMock.mockResolvedValue(
      new Response(
        JSON.stringify({ success: false, message: "Conflit", data: null, error: { code: "JOB_NOT_DONE", message: "Pas prêt" } }),
        { status: 409 },
      ),
    );
    await expect(gatewayApi.analyses.results(ID)).rejects.toMatchObject({ status: 409, code: "JOB_NOT_DONE" });
  });

  it("rejects a response that does not match the expected shape", async () => {
    fetchMock.mockResolvedValue(respond({ jobId: ID, status: "DONE" }));
    await expect(gatewayApi.analyses.get(ID)).rejects.toMatchObject({ code: "UNEXPECTED_RESPONSE" });
  });

  it("reports an unreachable Gateway", async () => {
    fetchMock.mockRejectedValue(new TypeError("offline"));
    await expect(gatewayApi.users.me()).rejects.toBeInstanceOf(ApiRequestError);
  });

  it("sends a bearer token only when one is provided", async () => {
    fetchMock.mockImplementation(async () => respond([]));
    await gatewayApi.analyses.list();
    expect(sent().headers.Authorization).toBeUndefined();
    fetchMock.mockClear();
    setAccessTokenProvider(() => "token");
    await gatewayApi.analyses.list();
    expect(sent().headers.Authorization).toBe("Bearer token");
  });
});

describe("source code", () => {
  it("never names an internal endpoint in a string", () => {
    const files = ["app", "components", "features", "hooks", "lib", "types"].flatMap((dir) =>
      (readdirSync(dir, { recursive: true }) as string[])
        .filter((f) => /\.tsx?$/.test(f))
        .map((f) => join(dir, f)),
    );
    expect(files.length).toBeGreaterThan(30);
    for (const file of files) {
      const code = readFileSync(file, "utf8").replace(/\/\*[\s\S]*?\*\/|^\s*\/\/.*$/gm, "");
      expect(code, file).not.toMatch(/["'`]\/internal/);
    }
  });
});
