import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import { ValidationPage } from "@/features/validation/ValidationPage";

describe("ValidationPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Rule Profiles builder and saved profiles clone/delete controls", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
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
      }),
    );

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
  });
});
