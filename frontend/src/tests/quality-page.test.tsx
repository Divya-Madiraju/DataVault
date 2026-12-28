import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QualityPage } from "@/features/quality/QualityPage";

describe("QualityPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("displays accuracy_proxy disclosure, dimension overview, and per-column dataset drilldown", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/quality/overview")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              measured_datasets: 2,
              averages: {
                overall_score: 94.5,
                completeness: 98.0,
                uniqueness: 95.0,
                validity: 92.0,
                consistency: 96.0,
                accuracy_proxy: 91.0,
                timeliness: 90.0,
                schema_conformity: 99.0,
              },
              accuracy_disclosure:
                "Semantic accuracy cannot be measured without a verified ground-truth reference.",
            }),
          };
        }
        if (url.includes("/quality/history")) {
          return {
            ok: true,
            status: 200,
            json: async () => [
              {
                id: "qh2",
                overall_score: 94.5,
                completeness: 98.0,
                uniqueness: 95.0,
                validity: 92.0,
                consistency: 96.0,
                accuracy_proxy: 91.0,
                timeliness: 90.0,
                schema_conformity: 99.0,
                null_pct: 1.25,
                duplicate_pct: 0.5,
                column_scores: {},
                assumptions_note: "Evaluated",
                created_at: "2026-01-02T00:00:00Z",
              },
              {
                id: "qh1",
                overall_score: 88.0,
                completeness: 92.0,
                uniqueness: 90.0,
                validity: 86.0,
                consistency: 89.0,
                accuracy_proxy: 85.0,
                timeliness: 88.0,
                schema_conformity: 94.0,
                null_pct: 4.0,
                duplicate_pct: 1.0,
                column_scores: {},
                assumptions_note: "Evaluated",
                created_at: "2026-01-01T00:00:00Z",
              },
            ],
          };
        }
        if (url.includes("/datasets/d1/quality")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              id: "qd1",
              overall_score: 94.5,
              completeness: 98.0,
              uniqueness: 95.0,
              validity: 92.0,
              consistency: 96.0,
              accuracy_proxy: 91.0,
              timeliness: 90.0,
              schema_conformity: 99.0,
              null_pct: 1.25,
              duplicate_pct: 0.5,
              column_scores: {
                order_id: { score: 100.0, null_pct: 0.0 },
                amount: { score: 89.0, null_pct: 2.5 },
              },
              assumptions_note: "Evaluated",
              created_at: "2026-01-02T00:00:00Z",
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
                name: "Orders Clean",
                validation_status: "passed",
                quality_score: 94.5,
                row_count: 500,
              },
            ],
            total: 1,
            page: 1,
            page_size: 50,
            pages: 1,
          }),
        };
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <QualityPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText(/2 measured dataset/)).toBeInTheDocument();
    expect(
      screen.getByText(/Semantic accuracy cannot be measured without a verified ground-truth reference/),
    ).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Orders Clean" })).toBeInTheDocument();
    expect(screen.getByText("passed")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Select dataset for quality drilldown"), {
      target: { value: "d1" },
    });
    expect(await screen.findByText("order_id")).toBeInTheDocument();
    expect(screen.getByText("amount")).toBeInTheDocument();
    expect(screen.getByText("1.25%")).toBeInTheDocument();
    expect(screen.getByText("89.0%")).toBeInTheDocument();
  });
});
