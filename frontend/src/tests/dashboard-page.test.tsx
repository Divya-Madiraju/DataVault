import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DashboardPage } from "@/features/dashboard/DashboardPage";

describe("DashboardPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders live KPIs, validation health metrics, format charts, and recent datasets", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/dashboard/summary")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              dataset_count: 4,
              total_rows: 12500,
              avg_quality_score: 94.2,
              storage_used_bytes: 512000,
              storage_quota_bytes: 10485760,
              storage_utilization_pct: 4.9,
              pipeline_count: 2,
              pipeline_runs_total: 7,
              validation_runs_total: 9,
              failed_datasets_count: 1,
              formats: [{ format: "csv", count: 4 }],
              storage_by_format: [{ format: "csv", bytes: 512000 }],
            }),
          };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            items: [
              {
                id: "d1",
                organization_id: "o1",
                owner_id: "u1",
                name: "Retail Demo Dataset",
                file_format: "csv",
                file_size_bytes: 2048,
                row_count: 250,
                current_version: 1,
                validation_status: "passed",
                quality_score: 97.5,
                classification: "internal",
                visibility: "organization",
                is_archived: false,
                is_synthetic: true,
                access_count: 1,
                tags: [],
                created_at: "2026-01-01T00:00:00Z",
                updated_at: "2026-01-02T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 6,
            pages: 1,
          }),
        };
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("12,500")).toBeInTheDocument();
    expect(screen.getByText("9 runs (1 failed)")).toBeInTheDocument();
    expect(screen.getByText("Retail Demo Dataset")).toBeInTheDocument();
    expect(screen.getByText("Synthetic")).toBeInTheDocument();
  });
});
