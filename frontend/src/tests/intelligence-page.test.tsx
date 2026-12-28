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
        if (url.includes("/versions")) {
          return {
            ok: true,
            status: 200,
            json: async () => [
              { id: "v1", version_number: 1, original_filename: "iot_v1.csv" },
              { id: "v2", version_number: 2, original_filename: "iot_v2.csv" },
            ],
          };
        }
        if (url.includes("/drift/history")) {
          return { ok: true, status: 200, json: async () => [] };
        }
        if (url.includes("/drift")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              drift_detected: true,
              schema_drift: { added_columns: ["firmware"], removed_columns: [] },
              numeric_drift: [
                {
                  column: "temperature",
                  ks_statistic: 0.42,
                  ks_p_value: 0.001,
                  psi: 0.38,
                  baseline_mean: 22.1,
                  current_mean: 29.5,
                  drift_detected: true,
                },
              ],
              categorical_drift: [{ column: "region", js_distance: 0.08, drift_detected: false }],
              thresholds: { ks_alpha: 0.05, psi_threshold: 0.2, js_threshold: 0.2 },
            }),
          };
        }
        if (url.includes("/recommendations")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              candidate_identifiers: ["device_id"],
              date_columns: ["recorded_at"],
              sensitive_columns: [{ column: "operator_email", reason: "value_pattern:email" }],
              recommendations: [
                {
                  category: "validation_rule",
                  severity: "info",
                  column: "device_id",
                  suggestion: "Candidate identifier 'device_id': enable 'unique' + 'not_null' rules.",
                },
              ],
              limitations: "Human review required.",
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

    fireEvent.click(screen.getByRole("tab", { name: "Data Drift" }));
    expect((await screen.findAllByRole("option", { name: "v1 (iot_v1.csv)" })).length).toBeGreaterThanOrEqual(1);
    fireEvent.change(screen.getByLabelText("Baseline version"), { target: { value: "v1" } });
    fireEvent.change(screen.getByLabelText("Current version"), { target: { value: "v2" } });
    fireEvent.click(screen.getByRole("button", { name: /Compare Drift/i }));
    expect(await screen.findByText("+ firmware")).toBeInTheDocument();
    expect(screen.getByText(/22.1 → 29.5/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Profiling & PII" }));
    expect(await screen.findByText("operator_email (value_pattern:email)")).toBeInTheDocument();
    expect(screen.getByText(/Candidate identifier 'device_id'/)).toBeInTheDocument();
  });
});
