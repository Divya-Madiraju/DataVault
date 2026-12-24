import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import { LineagePage } from "@/features/lineage/LineagePage";
import { PipelinesPage } from "@/features/pipelines/PipelinesPage";

describe("PipelinesPage & LineagePage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders pipelines list, creation form, and scheduled jobs tab", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/pipelines")) {
          return {
            ok: true,
            status: 200,
            json: async () => [
              {
                id: "p1",
                name: "Clean Orders",
                description: null,
                pipeline_type: "transform",
                source_dataset_id: "d1",
                target_dataset_id: null,
                is_active: true,
                steps: [{ step_order: 1, name: "dedup", operation: "deduplicate", config: {} }],
                created_at: "2026-01-01T00:00:00Z",
              },
            ],
          };
        }
        if (url.includes("/scheduled-jobs")) {
          return {
            ok: true,
            status: 200,
            json: async () => [
              {
                id: "j1",
                pipeline_id: "p1",
                name: "Nightly Clean",
                job_type: "pipeline",
                cron_expression: "0 2 * * *",
                timezone: "UTC",
                is_enabled: true,
                last_run_at: null,
                last_status: "completed",
              },
            ],
          };
        }
        return { ok: true, status: 200, json: async () => ({ items: [], total: 0, page: 1, page_size: 50, pages: 1 }) };
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <PipelinesPage />
        </ToastProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Clean Orders")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Scheduled Jobs" }));
    expect(await screen.findByText("Nightly Clean")).toBeInTheDocument();
  });

  it("renders directed lineage SVG edges and selects node details", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          nodes: [
            { id: "n1", node_type: "dataset", entity_id: "d1", label: "Raw Orders" },
            { id: "n2", node_type: "pipeline", entity_id: "p1", label: "Clean Pipe" },
          ],
          edges: [{ id: "e1", source: "n1", target: "n2", edge_type: "consumed_by" }],
        }),
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <LineagePage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("consumed_by")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Inspect node Raw Orders" }));
    expect(screen.getByRole("link", { name: "Open dataset →" })).toBeInTheDocument();
  });
});
