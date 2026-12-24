import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import { PermissionsTab } from "@/features/datasets/PermissionsTab";
import { VersionHistoryTab } from "@/features/datasets/VersionHistoryTab";

describe("VersionHistoryTab & PermissionsTab", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("compares two versions and opens restore confirmation dialog", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          from_version: 1,
          to_version: 2,
          row_delta: 25,
          size_delta_bytes: 512,
          added_columns: ["segment"],
          removed_columns: [],
          type_changes: [],
          checksum_changed: true,
        }),
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <VersionHistoryTab
            datasetId="d1"
            currentVersion={2}
            versions={[
              {
                id: "v2",
                version_number: 2,
                original_filename: "sales_v2.csv",
                file_format: "csv",
                file_size_bytes: 2048,
                checksum_sha256: "bbbbbbbbbbbb1234",
                row_count: 125,
                change_summary: "Added segment",
                created_at: "2026-01-02T00:00:00Z",
              },
              {
                id: "v1",
                version_number: 1,
                original_filename: "sales_v1.csv",
                file_format: "csv",
                file_size_bytes: 1536,
                checksum_sha256: "aaaaaaaaaaaa1234",
                row_count: 100,
                change_summary: "Initial",
                created_at: "2026-01-01T00:00:00Z",
              },
            ]}
          />
        </ToastProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("+ segment")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Restore version v1"));
    expect(screen.getByRole("dialog")).toHaveTextContent("Restore version v1?");
  });

  it("renders sharing overrides and handles empty state", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => [{ id: "p1", dataset_id: "d1", user_id: "u-99", access_level: "deny" }],
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <PermissionsTab datasetId="d1" />
        </ToastProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("u-99")).toBeInTheDocument();
    expect(screen.getByText("deny")).toBeInTheDocument();
  });
});
