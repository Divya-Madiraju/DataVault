import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { Button, Card, ErrorState, Input } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiError, apiFetch } from "@/services/api";
import type { TokenPairResponse } from "@/types/api";

export function AuthPage({ defaultMode = "login" }: { defaultMode?: "login" | "register" }) {
  const { completeAuth } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">(defaultMode);
  const [mfaChallenge, setMfaChallenge] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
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

  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-4">
      <Card className="w-full max-w-md p-8 space-y-6">
        <div className="text-center space-y-2">
          <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-lg bg-primary text-primary-foreground font-bold">
            {mfaChallenge ? <ShieldCheck className="h-5 w-5" /> : "DV"}
          </div>
          <h1 className="text-xl font-bold tracking-tight">
            {mfaChallenge
              ? "Two-Factor Verification"
              : mode === "login"
                ? "Sign in to DataVault"
                : "Create your workspace"}
          </h1>
          <p className="text-xs text-muted-foreground">
            Enterprise Data Management, Governance &amp; Analytics
          </p>
        </div>

        {error ? <ErrorState message={error} /> : null}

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
              <div className="space-y-1.5">
                <label className="text-xs font-medium" htmlFor="password">
                  Password
                </label>
                <Input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  minLength={mode === "register" ? 12 : 1}
                />
                {mode === "register" ? (
                  <p className="text-[11px] text-muted-foreground">
                    Minimum 12 characters with upper, lower, digit, and special character.
                  </p>
                ) : null}
              </div>
            </>
          )}

          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting
              ? "Please wait..."
              : mfaChallenge
                ? "Verify code"
                : mode === "login"
                  ? "Sign in"
                  : "Create account"}
          </Button>
        </form>

        {!mfaChallenge ? (
          <div className="text-center text-xs text-muted-foreground">
            {mode === "login" ? (
              <>
                New to DataVault?{" "}
                <button
                  type="button"
                  onClick={() => {
                    setMode("register");
                    setError(null);
                  }}
                  className="text-primary font-medium hover:underline"
                >
                  Create an account
                </button>
              </>
            ) : (
              <>
                Already have an account?{" "}
                <Link
                  to="/login"
                  onClick={() => {
                    setMode("login");
                    setError(null);
                  }}
                  className="text-primary font-medium hover:underline"
                >
                  Sign in
                </Link>
              </>
            )}
          </div>
        ) : null}
      </Card>
    </div>
  );
}
