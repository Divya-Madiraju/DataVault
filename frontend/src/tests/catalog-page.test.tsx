import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CatalogPage } from "@/features/catalog/CatalogPage";

describe("CatalogPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders tag cloud filters and switches to Data Dictionary search", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/catalog/tags")) {
          return { ok: true, status: 200, json: async () => [{ id: "t1", name: "finance", color: "#3b82f6" }] };
        }
        if (url.includes("/catalog/dictionary")) {
          return {
            ok: true,
            status: 200,
            json: async () => [
              {
                column_id: "c1",
                dataset_id: "d1",
                dataset_name: "Ledger",
                name: "customer_email",
                inferred_type: "string",
                nullable: false,
                description: "Billing email",
                classification: "confidential",
                is_pii_candidate: true,
              },
            ],
          };
        }
        if (url.includes("/catalog/metadata/d1")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              dataset: {
                id: "d1",
                name: "Sales Ledger",
                file_format: "csv",
                row_count: 120,
                file_size_bytes: 2048,
                quality_score: 97.5,
                classification: "internal",
                is_synthetic: true,
                tags: ["finance"],
                updated_at: "2026-01-01T00:00:00Z",
              },
              columns: [
                {
                  id: "c1",
                  name: "order_amount",
                  inferred_type: "float",
                  nullable: false,
                  description: null,
                  is_pii_candidate: false,
                },
              ],
              related_datasets: [{ id: "d2", name: "Refund Events", file_format: "parquet" }],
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
                name: "Sales Ledger",
                description: "Synthetic monthly ledger",
                file_format: "csv",
                row_count: 120,
                file_size_bytes: 2048,
                quality_score: 97.5,
                classification: "internal",
                is_synthetic: true,
                tags: ["finance"],
                updated_at: "2026-01-01T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 30,
            pages: 1,
          }),
        };
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <CatalogPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByRole("button", { name: "finance" })).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Inspect metadata for Sales Ledger"));
    expect(await screen.findByText("order_amount")).toBeInTheDocument();
    expect(screen.getByText("Refund Events")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));

    fireEvent.click(screen.getByRole("tab", { name: "Data Dictionary" }));
    expect(await screen.findByText("customer_email")).toBeInTheDocument();
    expect(screen.getByText("Candidate")).toBeInTheDocument();
  });
});
