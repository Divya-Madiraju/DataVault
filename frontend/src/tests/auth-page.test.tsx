import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/features/auth/AuthContext";
import { AuthPage } from "@/features/auth/AuthPage";

describe("AuthPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("handles MFA challenge flow during sign in", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ mfa_required: true, challenge_token: "chal-tok" }),
      }),
    );

    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>
            <AuthPage defaultMode="login" />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>,
    );

    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "alice@acme.io" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "StrongPass!2026" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Two-Factor Verification" })).toBeInTheDocument();
  });

  it("submits password reset request and email verification token", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ message: "Reset link generated." }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>
            <AuthPage defaultMode="login" />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Forgot password?" }));
    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "alice@acme.io" } });
    fireEvent.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Reset link generated.");

    fireEvent.click(screen.getByRole("link", { name: "Sign in" }));
    fireEvent.click(screen.getByRole("button", { name: "Verify email" }));
    fireEvent.change(screen.getByLabelText("One-time token"), { target: { value: "tok-123" } });
    fireEvent.click(screen.getByRole("button", { name: "Verify email token" }));
    expect(await screen.findByRole("status")).toBeInTheDocument();
  });
});
