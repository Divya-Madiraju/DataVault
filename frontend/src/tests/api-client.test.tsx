import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "@/features/auth/AuthContext";
import { ApiError, apiFetch, tokenStore, UNAUTHORIZED_EVENT } from "@/services/api";

function AuthStatusProbe() {
  const { me, loading } = useAuth();
  if (loading) return <div>loading</div>;
  return <div>{me ? `user:${me.user.email}` : "signed-out"}</div>;
}

describe("api client token refresh and session expiry", () => {
  afterEach(() => {
    tokenStore.clear();
    vi.restoreAllMocks();
  });

  it("rotates access and refresh tokens on 401 and retries once", async () => {
    tokenStore.setSession("expired-access", "valid-refresh", "org-1");

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, status: 401, json: async () => ({}) })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ access_token: "fresh-access", refresh_token: "fresh-refresh", organization_id: "org-1" }),
      })
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ items: ["ok"] }) });
    vi.stubGlobal("fetch", fetchMock);

    const res = await apiFetch<{ items: string[] }>("/datasets");
    expect(res.items).toEqual(["ok"]);
    expect(tokenStore.getAccess()).toBe("fresh-access");
    expect(tokenStore.getRefresh()).toBe("fresh-refresh");
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("clears tokenStore and emits UNAUTHORIZED_EVENT when refresh fails", async () => {
    tokenStore.setSession("expired-access", "revoked-refresh", "org-1");
    const spy = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, spy);

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        json: async () => ({ error: { code: "invalid_token", message: "Refresh expired" } }),
      }),
    );

    await expect(apiFetch("/datasets")).rejects.toBeInstanceOf(ApiError);
    expect(tokenStore.getAccess()).toBeNull();
    expect(spy).toHaveBeenCalledTimes(1);
    window.removeEventListener(UNAUTHORIZED_EVENT, spy);
  });

  it("AuthProvider resets authenticated state when UNAUTHORIZED_EVENT fires", async () => {
    tokenStore.setSession("live-access", "live-refresh", "org-1");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          user: {
            id: "u1",
            email: "alice@acme.io",
            full_name: "Alice",
            is_active: true,
            is_email_verified: true,
            mfa_enabled: false,
            is_superadmin: false,
            created_at: "2026-01-01T00:00:00Z",
          },
          organization: null,
          role: "data_engineer",
          permissions: [],
          organizations: [],
        }),
      }),
    );

    render(
      <AuthProvider>
        <AuthStatusProbe />
      </AuthProvider>,
    );

    expect(await screen.findByText("user:alice@acme.io")).toBeInTheDocument();
    fireEvent(window, new CustomEvent(UNAUTHORIZED_EVENT));
    await waitFor(() => expect(screen.getByText("signed-out")).toBeInTheDocument());
  });
});
