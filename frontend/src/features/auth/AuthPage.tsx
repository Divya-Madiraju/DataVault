import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { Button, Card, ErrorState, Input } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiError, apiFetch } from "@/services/api";
import type { TokenPairResponse } from "@/types/api";

type AuthMode = "login" | "register" | "forgot" | "reset" | "verify";

export function AuthPage({ defaultMode = "login" }: { defaultMode?: AuthMode }) {
  const { completeAuth } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [mode, setMode] = useState<AuthMode>(defaultMode);
  const [mfaChallenge, setMfaChallenge] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [tokenInput, setTokenInput] = useState(() => searchParams.get("token") ?? "");
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const switchMode = (next: AuthMode) => {
    setMode(next);
    setError(null);
    setInfoMessage(null);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMessage(null);
    setSubmitting(true);
    try {
      if (mfaChallenge) {
        const res = await apiFetch<TokenPairResponse>("/auth/mfa/verify", {
          method: "POST",
          body: JSON.stringify({ challenge_token: mfaChallenge, code: mfaCode }),
        });
        await completeAuth(res);
        navigate("/");
        return;
      }

      if (mode === "forgot") {
        const res = await apiFetch<{ message: string }>("/auth/password-reset/request", {
          method: "POST",
          body: JSON.stringify({ email }),
        });
        setInfoMessage(res.message);
        return;
      }

      if (mode === "reset") {
        const res = await apiFetch<{ message: string }>("/auth/password-reset/confirm", {
          method: "POST",
          body: JSON.stringify({ token: tokenInput.trim(), new_password: password }),
        });
        setInfoMessage(res.message);
        setPassword("");
        setMode("login");
        return;
      }

      if (mode === "verify") {
        const res = await apiFetch<{ message: string }>("/auth/verify-email", {
          method: "POST",
          body: JSON.stringify({ token: tokenInput.trim() }),
        });
        setInfoMessage(res.message);
        setMode("login");
        return;
      }

      if (mode === "register") {
        const res = await apiFetch<TokenPairResponse>("/auth/register", {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            full_name: fullName,
            organization_name: orgName,
          }),
        });
        await completeAuth(res);
        navigate("/");
        return;
      }

      const res = await apiFetch<TokenPairResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      if (res.mfa_required && res.challenge_token) {
        setMfaChallenge(res.challenge_token);
        return;
      }
      await completeAuth(res);
      navigate("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const title = mfaChallenge
    ? "Two-Factor Verification"
    : mode === "login"
      ? "Sign in to DataVault"
      : mode === "register"
        ? "Create your workspace"
        : mode === "forgot"
          ? "Reset your password"
          : mode === "reset"
            ? "Set a new password"
            : "Verify your email";

  const submitLabel = mfaChallenge
    ? "Verify code"
    : mode === "login"
      ? "Sign in"
      : mode === "register"
        ? "Create account"
        : mode === "forgot"
          ? "Send reset link"
          : mode === "reset"
            ? "Confirm password reset"
            : "Verify email token";

  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-4">
      <Card className="w-full max-w-md p-8 space-y-6">
        <div className="text-center space-y-2">
          <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-lg bg-primary text-primary-foreground font-bold">
            {mfaChallenge ? <ShieldCheck className="h-5 w-5" /> : "DV"}
          </div>
          <h1 className="text-xl font-bold tracking-tight">{title}</h1>
          <p className="text-xs text-muted-foreground">
            Enterprise Data Management, Governance &amp; Analytics
          </p>
        </div>

        {error ? <ErrorState message={error} /> : null}
        {infoMessage ? (
          <div
            role="status"
            className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-700 dark:text-emerald-300"
          >
            {infoMessage}
          </div>
        ) : null}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mfaChallenge ? (
            <div className="space-y-1.5">
              <label className="text-xs font-medium" htmlFor="mfa-code">
                6-digit TOTP or recovery code
              </label>
              <Input
                id="mfa-code"
                value={mfaCode}
                onChange={(e) => setMfaCode(e.target.value)}
                placeholder="123456"
                required
                autoFocus
              />
            </div>
          ) : (
            <>
              {mode === "register" ? (
                <>
                  <div className="space-y-1.5">
                    <label className="text-xs font-medium" htmlFor="full-name">
                      Full name
                    </label>
                    <Input
                      id="full-name"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      required
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-xs font-medium" htmlFor="org-name">
                      Organization name
                    </label>
                    <Input
                      id="org-name"
                      value={orgName}
                      onChange={(e) => setOrgName(e.target.value)}
                      required
                    />
                  </div>
                </>
              ) : null}

              {mode === "login" || mode === "register" || mode === "forgot" ? (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium" htmlFor="email">
                    Work email
                  </label>
                  <Input
                    id="email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                </div>
              ) : null}

              {mode === "reset" || mode === "verify" ? (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium" htmlFor="auth-token">
                    One-time token
                  </label>
                  <Input
                    id="auth-token"
                    value={tokenInput}
                    onChange={(e) => setTokenInput(e.target.value)}
                    placeholder="Paste verification or reset token"
                    required
                  />
                </div>
              ) : null}

              {mode === "login" || mode === "register" || mode === "reset" ? (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium" htmlFor="password">
                    {mode === "reset" ? "New password" : "Password"}
                  </label>
                  <Input
                    id="password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    minLength={mode === "register" || mode === "reset" ? 12 : 1}
                  />
                  {mode === "register" || mode === "reset" ? (
                    <p className="text-[11px] text-muted-foreground">
                      Minimum 12 characters with upper, lower, digit, and special character.
                    </p>
                  ) : null}
                </div>
              ) : null}
            </>
          )}

          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? "Please wait..." : submitLabel}
          </Button>
        </form>

        {!mfaChallenge ? (
          <div className="space-y-2 text-center text-xs text-muted-foreground">
            {mode === "login" ? (
              <>
                <div className="flex justify-center gap-3">
                  <button
                    type="button"
                    onClick={() => switchMode("forgot")}
                    className="text-primary hover:underline"
                  >
                    Forgot password?
                  </button>
                  <span>·</span>
                  <button
                    type="button"
                    onClick={() => switchMode("reset")}
                    className="text-primary hover:underline"
                  >
                    Have a reset token?
                  </button>
                  <span>·</span>
                  <button
                    type="button"
                    onClick={() => switchMode("verify")}
                    className="text-primary hover:underline"
                  >
                    Verify email
                  </button>
                </div>
                <div>
                  New to DataVault?{" "}
                  <button
                    type="button"
                    onClick={() => switchMode("register")}
                    className="text-primary font-medium hover:underline"
                  >
                    Create an account
                  </button>
                </div>
              </>
            ) : (
              <div>
                Already have an account?{" "}
                <Link
                  to="/login"
                  onClick={() => switchMode("login")}
                  className="text-primary font-medium hover:underline"
                >
                  Sign in
                </Link>
              </div>
            )}
          </div>
        ) : null}
      </Card>
    </div>
  );
}
