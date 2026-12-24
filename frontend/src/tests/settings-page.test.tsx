import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ToastProvider";
import * as authMod from "@/features/auth/AuthContext";
import { SettingsPage } from "@/features/settings/SettingsPage";

describe("SettingsPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("enrolls TOTP MFA and displays secret, recovery codes, and active sessions", async () => {
    vi.spyOn(authMod, "useAuth").mockReturnValue({
      me: {
        user: {
          id: "u1",
          email: "alice@acme.io",
          full_name: "Alice Admin",
          is_active: true,
          is_email_verified: true,
          mfa_enabled: false,
          is_superadmin: false,
          created_at: "2026-01-01T00:00:00Z",
        },
        organization: null,
        role: "org_admin",
        permissions: ["dataset:view"],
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
        if (url.includes("/auth/sessions")) {
          return {
            ok: true,
            status: 200,
            json: async () => [
              {
                id: "s1",
                ip_address: "127.0.0.1",
                user_agent: "Chrome Test",
                created_at: "2026-01-01T00:00:00Z",
                last_active_at: "2026-01-01T01:00:00Z",
                expires_at: "2026-02-01T00:00:00Z",
              },
            ],
          };
        }
        if (url.includes("/auth/mfa/enroll")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              secret: "JBSWY3DPEHPK3PXP",
              provisioning_uri: "otpauth://totp/DataVault:alice@acme.io?secret=JBSWY3DPEHPK3PXP",
              recovery_codes: ["ABCD-1234", "EFGH-5678"],
            }),
          };
        }
        return { ok: true, status: 200, json: async () => ({}) };
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <SettingsPage />
        </ToastProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Chrome Test")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Enable MFA" }));
    expect(await screen.findByText("JBSWY3DPEHPK3PXP")).toBeInTheDocument();
    expect(screen.getByText("ABCD-1234")).toBeInTheDocument();
  });
});
