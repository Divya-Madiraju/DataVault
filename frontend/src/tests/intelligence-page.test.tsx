import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import { IntelligencePage } from "@/features/intelligence/IntelligencePage";

describe("IntelligencePage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("runs anomaly detection and renders explainable driver rows", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/datasets?page_size=50")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({ items: [{ id: "d1", name: "IoT Telemetry" }], total: 1, page: 1, page_size: 50, pages: 1 }),
          };
        }
        if (url.includes("/anomalies/history")) {
          return { ok: true, status: 200, json: async () => [] };
        }
        if (url.includes("/anomalies")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              method: "isolation_forest",
              total_rows: 100,
              anomaly_count: 1,
              anomaly_rate_pct: 1.0,
              elapsed_ms: 42,
              baseline_note: "Isolation Forest captures multivariate outliers.",
              anomalies: [
                {
                  row_index: 12,
                  score: 0.28,
                  top_driver_column: "temperature",
                  observed_value: 199.5,
                  explanation: "'temperature' deviates 4.20 std from column mean.",
                },
              ],
            }),
          };
        }
        return { ok: true, status: 200, json: async () => ({}) };
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter>
            <IntelligencePage />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByRole("option", { name: "IoT Telemetry" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Select dataset"), { target: { value: "d1" } });
    fireEvent.click(screen.getByRole("button", { name: "Run Detection" }));
    expect(await screen.findByText(/deviates 4.20 std/)).toBeInTheDocument();
    expect(screen.getByText("temperature")).toBeInTheDocument();
  });
});
