import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AnalyticsPage } from "@/features/analytics/AnalyticsPage";

describe("AnalyticsPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders IQR outliers, correlation matrix, and runs safe aggregation query", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/datasets?page_size=50")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              items: [{ id: "d1", name: "Sales Data" }],
              total: 1,
              page: 1,
              page_size: 50,
              pages: 1,
            }),
          };
        }
        if (url.includes("/profile")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              row_count: 100,
              column_count: 3,
              numeric_columns: ["amount", "qty"],
              categorical_columns: ["region"],
              missing_summary: { amount: { null_count: 2, null_pct: 2 }, qty: { null_count: 0, null_pct: 0 }, region: { null_count: 0, null_pct: 0 } },
              correlation_matrix: { columns: ["amount", "qty"], matrix: [[1, 0.85], [0.85, 1]] },
              columns: {
                amount: { type: "numeric", count: 98, min: 5, max: 500, mean: 120, std: 40, q1: 80, median: 110, q3: 150, iqr: 70, outlier_count: 3, histogram: [{ bin: "5-100", count: 40 }] },
                qty: { type: "numeric", count: 100, min: 1, max: 10, mean: 4, std: 2, q1: 2, median: 4, q3: 6, iqr: 4, outlier_count: 0, histogram: [{ bin: "1-5", count: 60 }] },
                region: { type: "categorical", count: 100, distinct: 2, top_values: [{ value: "North", count: 60 }] },
              },
            }),
          };
        }
        if (url.includes("/analytics")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({ kind: "grouped", aggregation: "sum", points: [{ label: "North", value: 4200 }] }),
          };
        }
        return { ok: true, status: 200, json: async () => ({}) };
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AnalyticsPage />
      </QueryClientProvider>,
    );

    expect(await screen.findByRole("option", { name: "Sales Data" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Select dataset to profile"), { target: { value: "d1" } });
    expect(await screen.findByText("3 IQR outliers")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Correlations & Missing" }));
    expect((await screen.findAllByText("0.85")).length).toBe(2);

    fireEvent.click(screen.getByRole("tab", { name: "Aggregation Builder" }));
    fireEvent.click(screen.getByRole("button", { name: "Run Query" }));
    expect(await screen.findByRole("button", { name: "Run Query" })).toBeInTheDocument();
  });
});
