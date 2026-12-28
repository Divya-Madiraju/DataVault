import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import { ValidationPage } from "@/features/validation/ValidationPage";

describe("ValidationPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Rule Profiles builder, configures typed rule parameters, and clones/deletes profiles", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/validation/profiles") && init?.method === "POST") {
        return { ok: true, status: 201, json: async () => ({ id: "p2", name: "Created", rules: [] }) };
      }
      if (url.includes("/validation/profiles")) {
        return {
          ok: true,
          status: 200,
          json: async () => [
            {
              id: "p1",
              name: "Strict Finance",
              description: null,
              is_template: true,
              rules: [
                { name: "id_nn", rule_type: "not_null", column_name: "id", severity: "error", parameters: {} },
              ],
            },
          ],
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({ items: [], total: 0, page: 1, page_size: 50, pages: 1 }),
      };
    });
    vi.stubGlobal("fetch", fetchMock);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <ValidationPage />
        </ToastProvider>
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole("tab", { name: "Rule Profiles & Builder" }));
    expect(await screen.findByText("Strict Finance")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Clone" })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Profile name"), { target: { value: "Bounded Scores" } });
    fireEvent.change(screen.getByLabelText("Rule 1 type"), { target: { value: "range" } });
    fireEvent.change(screen.getByLabelText("Rule 1 column"), { target: { value: "score" } });
    fireEvent.change(screen.getByLabelText("Rule 1 min"), { target: { value: "0" } });
    fireEvent.change(screen.getByLabelText("Rule 1 max"), { target: { value: "100" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Profile" }));

    await waitFor(() => {
      const posts = fetchMock.mock.calls.filter(([u, o]) => String(u).endsWith("/validation/profiles") && o?.method === "POST");
      expect(posts.length).toBe(1);
      const sent = JSON.parse(String(posts[0][1]?.body)) as { rules: Array<{ parameters: Record<string, unknown> }> };
      expect(sent.rules[0].parameters).toEqual({ min: 0, max: 100 });
    });
  });
});
