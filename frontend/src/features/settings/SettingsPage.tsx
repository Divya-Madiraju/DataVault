import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Laptop, ShieldCheck, ShieldOff } from "lucide-react";
import { ConfirmDialog } from "@/components/Modal";
import { useToast } from "@/components/toastContext";
import { Badge, Button, Card, ErrorState, Input, LoadingState } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiError, apiFetch } from "@/services/api";
import { formatDate } from "@/utils/format";

interface MfaEnrollResponse {
  secret: string;
  provisioning_uri: string;
  recovery_codes: string[];
}

interface SessionItem {
  id: string;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
  last_active_at: string;
  expires_at: string;
}

export function SettingsPage() {
  const { me, refreshMe } = useAuth();
  const { notify } = useToast();
  const qc = useQueryClient();

  const [enrollData, setEnrollData] = useState<MfaEnrollResponse | null>(null);
  const [totpCode, setTotpCode] = useState("");
  const [disablePw, setDisablePw] = useState("");
  const [disableCode, setDisableCode] = useState("");
  const [showDisable, setShowDisable] = useState(false);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<SessionItem | null>(null);

  const sessionsQuery = useQuery({
    queryKey: ["auth-sessions"],
    queryFn: () => apiFetch<SessionItem[]>("/auth/sessions"),
  });

  const enrollMut = useMutation({
    mutationFn: () => apiFetch<MfaEnrollResponse>("/auth/mfa/enroll", { method: "POST" }),
    onSuccess: (data) => {
      setErrorMsg(null);
      setEnrollData(data);
      notify("Scan or enter the TOTP secret, then confirm with a 6-digit code.", "info");
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Enrollment failed."),
  });

  const confirmMut = useMutation({
    mutationFn: (code: string) =>
      apiFetch("/auth/mfa/confirm", { method: "POST", body: JSON.stringify({ code }) }),
    onSuccess: async () => {
      setErrorMsg(null);
      setTotpCode("");
      setEnrollData(null);
      await refreshMe();
      notify("Two-factor authentication enabled.", "success");
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Invalid TOTP code."),
  });

  const disableMut = useMutation({
    mutationFn: () =>
      apiFetch("/auth/mfa/disable", {
        method: "POST",
        body: JSON.stringify({ password: disablePw, code: disableCode }),
      }),
    onSuccess: async () => {
      setErrorMsg(null);
      setDisablePw("");
      setDisableCode("");
      setShowDisable(false);
      await refreshMe();
      notify("Two-factor authentication disabled.", "info");
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Could not disable MFA."),
  });

  const pwMut = useMutation({
    mutationFn: () =>
      apiFetch("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setCurrentPassword("");
      setNewPassword("");
      notify("Password updated. Please sign in again on other devices.", "success");
    },
    onError: (err) =>
      setErrorMsg(err instanceof ApiError ? err.message : "Password change failed."),
  });

  const revokeMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/auth/sessions/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setRevokeTarget(null);
      void qc.invalidateQueries({ queryKey: ["auth-sessions"] });
      notify("Session revoked.", "info");
    },
  });

  const handlePasswordSubmit = (e: FormEvent) => {
    e.preventDefault();
    pwMut.mutate();
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Profile &amp; Security Settings</h1>
        <p className="text-sm text-muted-foreground">
          Manage account identity, TOTP multi-factor authentication, passwords, and active sessions.
        </p>
      </div>

      {errorMsg ? <ErrorState message={errorMsg} /> : null}

      <Card className="p-5 space-y-2 text-sm">
        <h2 className="text-sm font-semibold mb-2">Account Profile</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          <div>
            <span className="text-muted-foreground">Name:</span>{" "}
            <strong>{me?.user.full_name}</strong>
          </div>
          <div>
            <span className="text-muted-foreground">Email:</span>{" "}
            <strong>{me?.user.email}</strong>
          </div>
          <div>
            <span className="text-muted-foreground">Active Role:</span>{" "}
            <Badge tone="info">{me?.role?.replace("_", " ") ?? "member"}</Badge>
          </div>
          <div>
            <span className="text-muted-foreground">Permissions:</span>{" "}
            <strong>{me?.permissions.length ?? 0} granted</strong>
          </div>
        </div>
      </Card>

      <Card className="p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            {me?.user.mfa_enabled ? (
              <ShieldCheck className="h-5 w-5 text-emerald-600" />
            ) : (
              <ShieldOff className="h-5 w-5 text-muted-foreground" />
            )}
            <div>
              <h2 className="text-sm font-semibold">Two-Factor Authentication (TOTP)</h2>
              <p className="text-xs text-muted-foreground">
                Protect your account with an authenticator app and single-use recovery codes.
              </p>
            </div>
          </div>
          <Badge tone={me?.user.mfa_enabled ? "success" : "warning"}>
            {me?.user.mfa_enabled ? "Enabled" : "Not enabled"}
          </Badge>
        </div>

        {!me?.user.mfa_enabled && !enrollData ? (
          <Button size="sm" onClick={() => enrollMut.mutate()} disabled={enrollMut.isPending}>
            {enrollMut.isPending ? "Generating secret..." : "Enable MFA"}
          </Button>
        ) : null}

        {enrollData ? (
          <div className="space-y-3 rounded-md border bg-muted/40 p-4 text-xs">
            <div>
              <div className="font-semibold mb-1">1. Add this secret to your authenticator app:</div>
              <code className="block rounded bg-background p-2 font-mono text-xs break-all select-all">
                {enrollData.secret}
              </code>
            </div>
            <div>
              <div className="font-semibold mb-1">2. Save these one-time recovery codes securely:</div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5 font-mono">
                {enrollData.recovery_codes.map((code) => (
                  <span key={code} className="rounded bg-background px-2 py-1 text-center border">
                    {code}
                  </span>
                ))}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2 pt-2">
              <Input
                className="w-44"
                placeholder="6-digit TOTP code"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                aria-label="Verification code"
              />
              <Button
                size="sm"
                disabled={!totpCode.trim() || confirmMut.isPending}
                onClick={() => confirmMut.mutate(totpCode.trim())}
              >
                Confirm &amp; Activate
              </Button>
            </div>
          </div>
        ) : null}

        {me?.user.mfa_enabled ? (
          <div className="space-y-3">
            {!showDisable ? (
              <Button variant="outline" size="sm" onClick={() => setShowDisable(true)}>
                Disable MFA
              </Button>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <Input
                  type="password"
                  className="w-48"
                  placeholder="Current password"
                  value={disablePw}
                  onChange={(e) => setDisablePw(e.target.value)}
                />
                <Input
                  className="w-40"
                  placeholder="TOTP or recovery code"
                  value={disableCode}
                  onChange={(e) => setDisableCode(e.target.value)}
                />
                <Button
                  variant="destructive"
                  size="sm"
                  disabled={!disablePw || !disableCode || disableMut.isPending}
                  onClick={() => disableMut.mutate()}
                >
                  Confirm Disable
                </Button>
              </div>
            )}
          </div>
        ) : null}
      </Card>

      <Card className="p-5 space-y-4">
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold">Change Password</h2>
        </div>
        <form onSubmit={handlePasswordSubmit} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <Input
            type="password"
            placeholder="Current password"
            aria-label="Current password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            required
          />
          <Input
            type="password"
            placeholder="New password (12+ chars)"
            aria-label="New password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            required
          />
          <div>
            <Button type="submit" size="sm" disabled={pwMut.isPending}>
              {pwMut.isPending ? "Updating..." : "Update Password"}
            </Button>
          </div>
        </form>
      </Card>

      <Card className="p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Laptop className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold">Active Sessions</h2>
        </div>
        {sessionsQuery.isLoading ? (
          <LoadingState label="Loading sessions..." />
        ) : !sessionsQuery.data?.length ? (
          <p className="text-xs text-muted-foreground">No active sessions reported.</p>
        ) : (
          <div className="space-y-2">
            {sessionsQuery.data.map((s) => (
              <div
                key={s.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-xs"
              >
                <div className="space-y-0.5">
                  <div className="font-medium truncate max-w-md">
                    {s.user_agent || "Unknown client"}
                  </div>
                  <div className="text-muted-foreground">
                    IP {s.ip_address || "n/a"} • Last active {formatDate(s.last_active_at)}
                  </div>
                </div>
                <Button variant="outline" size="sm" onClick={() => setRevokeTarget(s)}>
                  Revoke
                </Button>
              </div>
            ))}
          </div>
        )}
      </Card>

      <ConfirmDialog
        open={Boolean(revokeTarget)}
        title="Revoke device session?"
        description="The selected session will immediately lose access and require signing in again."
        confirmLabel="Revoke Session"
        destructive
        loading={revokeMut.isPending}
        onCancel={() => setRevokeTarget(null)}
        onConfirm={() => revokeTarget && revokeMut.mutate(revokeTarget.id)}
      />
    </div>
  );
}
