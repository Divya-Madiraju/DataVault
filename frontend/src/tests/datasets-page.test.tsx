import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import { DatasetsPage } from "@/features/datasets/DatasetsPage";

describe("DatasetsPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders synthetic badge, folders filter, and delete confirmation dialog", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/datasets/folders")) {
          return {
            ok: true,
            status: 200,
            json: async () => [{ id: "f1", name: "Finance", description: null, parent_id: null }],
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
                name: "Demo Retail Sales",
                description: "Synthetic demo table",
                file_format: "csv",
                file_size_bytes: 2048,
                row_count: 100,
                column_count: 5,
                current_version: 1,
                validation_status: "passed",
                quality_score: 96.4,
                classification: "internal",
                visibility: "organization",
                is_archived: false,
                is_synthetic: true,
                access_count: 3,
                is_favorite: false,
                tags: ["demo"],
                created_at: "2026-01-01T00:00:00Z",
                updated_at: "2026-01-02T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 15,
            pages: 1,
          }),
        };
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter>
            <DatasetsPage />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Demo Retail Sales")).toBeInTheDocument();
    expect(screen.getByText("Synthetic")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Finance" })).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Delete Demo Retail Sales"));
    expect(screen.getByRole("dialog")).toHaveTextContent("Move dataset to trash?");
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    fireEvent.click(screen.getByRole("button", { name: "Manage Folders" }));
    expect(screen.getByLabelText("Delete folder Finance")).toBeInTheDocument();
  });
});
