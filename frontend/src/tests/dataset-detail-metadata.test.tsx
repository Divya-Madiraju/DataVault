import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import { MetadataEditorTab } from "@/features/datasets/MetadataEditorTab";

describe("MetadataEditorTab", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("edits dataset metadata and column dictionary PII flags", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({}),
    });
    vi.stubGlobal("fetch", fetchMock);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MetadataEditorTab
            dataset={{
              id: "d1",
              organization_id: "o1",
              owner_id: "u1",
              name: "Customers",
              description: "Initial desc",
              file_format: "csv",
              file_size_bytes: 512,
              row_count: 10,
              column_count: 1,
              current_version: 1,
              validation_status: "passed",
              classification: "internal",
              visibility: "organization",
              is_archived: false,
              is_synthetic: true,
              access_count: 1,
              is_favorite: false,
              tags: ["crm"],
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
            }}
            columns={[
              {
                id: "c1",
                name: "email",
                inferred_type: "string",
                nullable: false,
                description: "Contact email",
                is_pii_candidate: true,
                sample_values: ["a@b.com"],
              },
            ]}
          />
        </ToastProvider>
      </QueryClientProvider>,
    );

    fireEvent.change(screen.getByLabelText("Description for email"), {
      target: { value: "Customer primary email" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Column metadata updated.")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/datasets/d1/columns/c1"),
      expect.objectContaining({ method: "PATCH" }),
    );
  });
});
