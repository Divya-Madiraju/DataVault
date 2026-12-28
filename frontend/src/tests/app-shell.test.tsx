import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/AppShell";
import * as authMod from "@/features/auth/AuthContext";
import { ToastProvider } from "@/components/ToastProvider";

describe("AppShell RBAC, theme, notifications, and org switcher", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("hides admin navigation for data_viewer and toggles dark theme", async () => {
    vi.spyOn(authMod, "useAuth").mockReturnValue({
      me: {
        user: {
          id: "u1",
          email: "viewer@acme.io",
          full_name: "View Only",
          is_active: true,
          is_email_verified: true,
          mfa_enabled: false,
          is_superadmin: false,
          created_at: "2026-01-01T00:00:00Z",
        },
        organization: {
          id: "o1",
          name: "Org One",
          slug: "org-one",
          storage_quota_bytes: 1000,
          retention_days: 90,
          role: "data_viewer",
        },
        role: "data_viewer",
        permissions: ["dataset:view"],
        organizations: [
          {
            id: "o1",
            name: "Org One",
            slug: "org-one",
            storage_quota_bytes: 1000,
            retention_days: 90,
            role: "data_viewer",
          },
          {
            id: "o2",
            name: "Org Two",
            slug: "org-two",
            storage_quota_bytes: 1000,
            retention_days: 90,
            role: "data_analyst",
          },
        ],
      },
      loading: false,
      hasPermission: (code: string) => code === "dataset:view",
      refreshMe: vi.fn(),
      completeAuth: vi.fn(),
      logout: vi.fn(),
      switchOrg: vi.fn(),
    });

    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.includes("/notifications/read-all")) {
        return { ok: true, status: 200, json: async () => ({ message: "All unread notifications marked as read." }) };
      }
      return {
        ok: true,
        status: 200,
        json: async () => [
          {
            id: "n1",
            title: "Quality Alert",
            message: "Score dipped below 90%.",
            category: "quality",
            is_read: false,
            created_at: "2026-01-01T00:00:00Z",
          },
        ],
      };
    });
    vi.stubGlobal("fetch", fetchMock);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter>
            <AppShell>
              <div>Content</div>
            </AppShell>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );

    const skipLink = screen.getByRole("link", { name: "Skip to main content" });
    expect(skipLink).toHaveAttribute("href", "#main-content");
    const main = screen.getByRole("main");
    expect(main).toHaveAttribute("id", "main-content");
    expect(main).toHaveAttribute("tabindex", "-1");
    expect(screen.getByLabelText("Toggle menu")).toHaveAttribute("aria-expanded", "false");

    expect(screen.getByRole("link", { name: "Datasets" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Administration" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Upload" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Switch organization")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Toggle color theme"));
    expect(document.documentElement.classList.contains("dark")).toBe(true);

    fireEvent.click(screen.getByLabelText("Notifications"));
    expect(await screen.findByText("Quality Alert")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Mark all read" }));
    await waitFor(() => {
      const readAllCalls = fetchMock.mock.calls.filter(([u, o]) => String(u).includes("/notifications/read-all") && o?.method === "POST");
      expect(readAllCalls.length).toBe(1);
    });
  });
});
