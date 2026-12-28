import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import { LineagePage } from "@/features/lineage/LineagePage";
import { PipelinesPage } from "@/features/pipelines/PipelinesPage";

describe("PipelinesPage & LineagePage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders pipelines list, configures typed transformation steps, and opens scheduled jobs tab", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/pipelines") && init?.method === "POST") {
        return {
          ok: true,
          status: 201,
          json: async () => ({
            id: "p2",
            name: "Filter High Value",
            pipeline_type: "transform",
            source_dataset_id: "d1",
            target_dataset_id: null,
            is_active: true,
            steps: [],
            created_at: "2026-01-01T00:00:00Z",
          }),
        };
      }
      if (url.includes("/runs")) {
        return {
          ok: true,
          status: 200,
          json: async () => [],
        };
      }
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
      return {
        ok: true,
        status: 200,
        json: async () => ({
          items: [{ id: "d1", name: "Orders CSV" }],
          total: 1,
          page: 1,
          page_size: 50,
          pages: 1,
        }),
      };
    });
    vi.stubGlobal("fetch", fetchMock);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <PipelinesPage />
        </ToastProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Clean Orders")).toBeInTheDocument();
    expect((await screen.findAllByRole("option", { name: "Orders CSV" })).length).toBeGreaterThanOrEqual(1);

    fireEvent.change(screen.getByLabelText("Pipeline name"), { target: { value: "Filter High Value" } });
    fireEvent.change(screen.getByLabelText("Source dataset"), { target: { value: "d1" } });
    fireEvent.change(screen.getByLabelText("Step 1 operation"), { target: { value: "filter" } });
    fireEvent.change(screen.getByLabelText("Step 1 filter column"), { target: { value: "amount" } });
    fireEvent.change(screen.getByLabelText("Step 1 filter operator"), { target: { value: "gt" } });
    fireEvent.change(screen.getByLabelText("Step 1 filter value"), { target: { value: "100" } });
    fireEvent.click(screen.getByRole("button", { name: "Create Pipeline" }));

    await waitFor(() => {
      const posts = fetchMock.mock.calls.filter(([u, o]) => String(u).endsWith("/pipelines") && o?.method === "POST");
      expect(posts.length).toBe(1);
      const sent = JSON.parse(String(posts[0][1]?.body)) as { steps: Array<{ operation: string; config: Record<string, unknown> }> };
      expect(sent.steps[0].operation).toBe("filter");
      expect(sent.steps[0].config).toEqual({ column: "amount", operator: "gt", value: "100" });
    });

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
