// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AnalysisForm } from "@/features/analyses";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
  useParams: () => ({}),
  useSearchParams: () => new URLSearchParams(),
}));

const id = "11111111-1111-4111-8111-111111111111";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const fill = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

const parcel = {
  id,
  ownerId: id,
  name: "Oliveraie test",
  geometry: { type: "Polygon", coordinates: [[[0, 0], [1, 0], [1, 1], [0, 0]]] },
  createdAt: "2026-12-05T10:00:00Z",
  updatedAt: "2026-12-05T10:00:00Z",
};
const job = { jobId: id, parcelId: id, dateFrom: "2026-01-01", dateTo: "2026-02-01", status: "PENDING", createdAt: "2026-12-05T10:00:00Z" };
const reply = (data: unknown, status = 200) => new Response(JSON.stringify({ success: true, data }), { status });
// The parcel list feeds the select; every other call is the job creation.
const gateway = () =>
  vi.fn(async (url: string, init?: RequestInit) =>
    url.endsWith("/api/parcels") && (!init?.method || init.method === "GET") ? reply([parcel]) : reply(job, 202),
  );
const posts = (fetchMock: ReturnType<typeof gateway>) => fetchMock.mock.calls.filter(([, init]) => init?.method === "POST");

describe("analysis launch form (real mode)", () => {
  it("blocks a missing parcel without calling the Gateway", async () => {
    const fetchMock = gateway();
    vi.stubGlobal("fetch", fetchMock);
    render(<AnalysisForm />);
    fireEvent.click(screen.getByRole("button", { name: /Lancer l’analyse/ }));
    expect(await screen.findByText(/identifiant UUID requis/)).toBeTruthy();
    expect(posts(fetchMock)).toHaveLength(0);
  });

  it("defaults the period to the last five years up to today", () => {
    vi.stubGlobal("fetch", gateway());
    render(<AnalysisForm />);
    const today = new Date().toISOString().slice(0, 10);
    expect((screen.getByLabelText("Date de fin") as HTMLInputElement).value).toBe(today);
    expect((screen.getByLabelText("Date de début") as HTMLInputElement).value < today).toBe(true);
  });

  it("posts the documented body then opens the pending job", async () => {
    const fetchMock = gateway();
    vi.stubGlobal("fetch", fetchMock);
    render(<AnalysisForm />);
    await screen.findByText("Oliveraie test");
    fill("Parcelle", id);
    fill("Date de début", "2026-01-01");
    fill("Date de fin", "2026-02-01");
    fireEvent.click(screen.getByRole("button", { name: /Lancer l’analyse/ }));
    await waitFor(() => expect(push).toHaveBeenCalledWith(`/analyses/${id}`));
    expect(JSON.parse(String(posts(fetchMock)[0][1]?.body))).toStrictEqual({ parcelId: id, dateFrom: "2026-01-01", dateTo: "2026-02-01" });
  });
});
