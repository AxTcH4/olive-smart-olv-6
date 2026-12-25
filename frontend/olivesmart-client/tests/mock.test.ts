import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mockApi, resetMock } from "@/lib/mock/adapter";
import { uid } from "@/lib/mock/data";

const parcelId = uid(2, 1);
const period = { parcelId, dateFrom: "2026-01-01", dateTo: "2026-06-01" };
let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(async () => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  vi.useFakeTimers();
  resetMock();
  await mockApi.auth.login("agriculteur@olivesmart.demo", "demo");
});
afterEach(() => {
  expect(fetchMock).not.toHaveBeenCalled();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("mock mode", () => {
  it("runs analyses asynchronously and withholds results until completed", async () => {
    const job = await mockApi.analyses.create(period);
    expect(job.status).toBe("PENDING");
    await expect(mockApi.analyses.results(job.jobId)).rejects.toMatchObject({ status: 409 });
    vi.advanceTimersByTime(5_000);
    expect((await mockApi.analyses.get(job.jobId)).status).toBe("RUNNING");
    vi.advanceTimersByTime(6_000);
    expect((await mockApi.analyses.get(job.jobId)).status).toBe("COMPLETED");
    expect((await mockApi.analyses.results(job.jobId)).length).toBeGreaterThan(0);
  });

  it("records the human condition without deriving it from the risk", async () => {
    const [candidate] = await mockApi.inspections.candidates();
    const [mission] = await mockApi.missions.list();
    await mockApi.inspections.create({
      missionId: mission.id,
      treeId: candidate.treeId,
      riskAnalysisId: candidate.riskAnalysisId,
      confirmedCondition: "SAIN",
      notes: "",
      photos: [],
    });
    const [saved] = await mockApi.inspections.byTree(candidate.treeId);
    expect(saved.confirmedCondition).toBe("SAIN");
    const [risk] = await mockApi.risks.byTree(candidate.treeId);
    expect(risk.status).toBe(candidate.status);
  });

  it("restricts administration to ADMIN", async () => {
    await expect(mockApi.users.list()).rejects.toMatchObject({ status: 403 });
    await mockApi.auth.login("admin@olivesmart.demo", "demo");
    await expect(mockApi.users.list()).resolves.toHaveLength(2);
    await expect(
      mockApi.users.create({ email: "admin@olivesmart.demo", firstName: "a", lastName: "b", roles: ["USER"] }),
    ).rejects.toMatchObject({ status: 409 });
  });

  it("keeps parcels private to their owner", async () => {
    await mockApi.auth.login("admin@olivesmart.demo", "demo");
    await expect(mockApi.parcels.get(parcelId)).rejects.toMatchObject({ status: 403 });
  });

  it("requires a session", async () => {
    await mockApi.auth.logout();
    await expect(mockApi.users.me()).rejects.toMatchObject({ status: 401 });
  });
});
