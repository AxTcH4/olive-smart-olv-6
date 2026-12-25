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

describe("analysis launch form (real mode)", () => {
  it("blocks invalid input without calling the Gateway", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    render(<AnalysisForm />);
    fireEvent.click(screen.getByRole("button", { name: /Lancer l’analyse/ }));
    expect(await screen.findByText("La date de début est obligatoire.")).toBeTruthy();
    expect(screen.getByText(/identifiant UUID requis/)).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("posts the documented body then opens the pending job", async () => {
    const data = { jobId: id, parcelId: id, dateFrom: "2026-01-01", dateTo: "2026-02-01", status: "PENDING", createdAt: "2026-12-05T10:00:00Z" };
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ success: true, data }), { status: 202 }));
    vi.stubGlobal("fetch", fetchMock);
    render(<AnalysisForm />);
    fill("Identifiant de la parcelle", id);
    fill("Date de début", "2026-01-01");
    fill("Date de fin", "2026-02-01");
    fireEvent.click(screen.getByRole("button", { name: /Lancer l’analyse/ }));
    await waitFor(() => expect(push).toHaveBeenCalledWith(`/analyses/${id}`));
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toStrictEqual({ parcelId: id, dateFrom: "2026-01-01", dateTo: "2026-02-01" });
  });
});
