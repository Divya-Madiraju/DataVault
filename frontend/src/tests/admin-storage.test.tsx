import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import { AdminPage } from "@/features/admin/AdminPage";
import * as authMod from "@/features/auth/AuthContext";
import { StoragePage } from "@/features/storage/StoragePage";

describe("AdminPage & StoragePage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders RBAC matrix, invite controls, and audit log filters", async () => {
    vi.spyOn(authMod, "useAuth").mockReturnValue({
      me: {
        user: {
          id: "u1",
          email: "admin@acme.io",
          full_name: "Admin",
          is_active: true,
          is_email_verified: true,
          mfa_enabled: true,
          is_superadmin: false,
          created_at: "2026-01-01T00:00:00Z",
        },
        organization: {
          id: "o1",
          name: "Acme Org",
          slug: "acme-org",
          storage_quota_bytes: 10000,
          retention_days: 365,
          role: "org_admin",
        },
        role: "org_admin",
        permissions: ["user:manage"],
        organizations: [],
      },
      loading: false,
      hasPermission: () => true,
      refreshMe: vi.fn(),
      completeAuth: vi.fn(),
      logout: vi.fn(),
      switchOrg: vi.fn(),
    });

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/admin/roles")) {
          return {
            ok: true,
            status: 200,
            json: async () => [
              { id: "r1", name: "data_analyst", display_name: "Data Analyst", description: null, permissions: ["dataset:view", "analytics:view"] },
            ],
          };
        }
        if (url.includes("/admin/users")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              items: [{ id: "u2", email: "bob@acme.io", full_name: "Bob", role: "data_analyst", mfa_enabled: false, is_active: true }],
              total: 1,
              page: 1,
              page_size: 100,
              pages: 1,
            }),
          };
        }
        if (url.includes("/admin/audit-logs")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              items: [
                { id: "a1", actor_email: "admin@acme.io", action: "auth.login", resource_type: "user", resource_id: "u1", outcome: "success", created_at: "2026-01-01T00:00:00Z" },
                { id: "a2", actor_email: "viewer@acme.io", action: "dataset.delete", resource_type: "dataset", resource_id: "d1", outcome: "denied", created_at: "2026-01-02T00:00:00Z" },
              ],
              total: 2,
              page: 1,
              page_size: 20,
              pages: 1,
            }),
          };
        }
        return { ok: true, status: 200, json: async () => [] };
      }),
    );

    const createObjectUrlSpy = vi.fn().mockReturnValue("blob:audit-csv");
    const revokeObjectUrlSpy = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: createObjectUrlSpy, revokeObjectURL: revokeObjectUrlSpy });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <AdminPage />
        </ToastProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("bob@acme.io")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "RBAC Matrix" }));
    expect(await screen.findByText("analytics:view")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Audit Explorer" }));
    expect(await screen.findByText("auth.login")).toBeInTheDocument();
    expect(screen.getByText("dataset.delete")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Filter audit outcome"), { target: { value: "denied" } });
    expect(screen.queryByText("auth.login")).not.toBeInTheDocument();
    expect(screen.getByText("dataset.delete")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Export CSV" }));
    expect(createObjectUrlSpy).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("Exported 1 audit event(s).")).toBeInTheDocument();
  });

  it("renders storage quota utilization and format breakdown", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          storage_used_bytes: 4096,
          storage_quota_bytes: 102400,
          storage_utilization_pct: 4.0,
          storage_by_format: [{ format: "csv", bytes: 4096 }],
        }),
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <StoragePage />
      </QueryClientProvider>,
    );

    expect(await screen.findByText(/4.0%/)).toBeInTheDocument();
    expect(screen.getByText("Storage by Format (KiB)")).toBeInTheDocument();
  });
});
