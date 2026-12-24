import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QualityPage } from "@/features/quality/QualityPage";

describe("QualityPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("displays explicit accuracy_proxy disclosure and org dimension metrics", async () => {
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
        return {
          ok: true,
          status: 200,
          json: async () => ({ items: [], total: 0, page: 1, page_size: 50, pages: 1 }),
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
  });
});
