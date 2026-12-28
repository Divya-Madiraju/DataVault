import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Download, Shield, UserPlus } from "lucide-react";
import { Pagination } from "@/components/Pagination";
import { Tabs } from "@/components/Tabs";
import { useToast } from "@/components/toastContext";
import { Badge, Button, Card, EmptyState, ErrorState, Input, LoadingState } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { apiFetch } from "@/services/api";
import type { Paginated } from "@/types/api";
import { formatDate } from "@/utils/format";

interface MemberItem {
  id: string;
  email: string;
  full_name: string;
  role: string;
  mfa_enabled: boolean;
  is_active: boolean;
}

interface RoleItem {
  id: string;
  name: string;
  display_name: string;
  description: string | null;
  permissions: string[];
}

interface AuditLogItem {
  id: string;
  actor_email: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  created_at: string;
}

interface RetentionPolicyItem {
  id: string;
  classification: string;
  retention_days: number;
  auto_purge: boolean;
  max_exports_per_day: number;
}

export function AdminPage() {
  const { me, refreshMe } = useAuth();
  const { notify } = useToast();
  const qc = useQueryClient();
  const [tab, setTab] = useState("members");

  // Invite form
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteRole, setInviteRole] = useState("data_analyst");

  // Audit filters
  const [auditAction, setAuditAction] = useState("");
  const [auditResource, setAuditResource] = useState("");
  const [auditOutcome, setAuditOutcome] = useState("");
  const [auditPage, setAuditPage] = useState(1);

  // Retention policy form
  const [retClass, setRetClass] = useState("confidential");
  const [retDays, setRetDays] = useState("180");
  const [retAutoPurge, setRetAutoPurge] = useState(false);

  // Org settings form
  const [orgName, setOrgName] = useState(me?.organization?.name ?? "");
  const [orgDesc, setOrgDesc] = useState(me?.organization?.description ?? "");
  const [orgRetention, setOrgRetention] = useState(String(me?.organization?.retention_days ?? 365));

  const usersQuery = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => apiFetch<Paginated<MemberItem>>("/admin/users?page_size=100"),
  });

  const rolesQuery = useQuery({
    queryKey: ["admin-roles"],
    queryFn: () => apiFetch<RoleItem[]>("/admin/roles"),
  });

  const auditParams = new URLSearchParams({ page: String(auditPage), page_size: "20" });
  if (auditAction.trim()) auditParams.set("action", auditAction.trim());
  if (auditResource.trim()) auditParams.set("resource_type", auditResource.trim());

  const auditQuery = useQuery({
    queryKey: ["audit-logs", auditAction, auditResource, auditPage],
    queryFn: () => apiFetch<Paginated<AuditLogItem>>(`/admin/audit-logs?${auditParams.toString()}`),
    enabled: tab === "audit",
  });

  const retentionQuery = useQuery({
    queryKey: ["retention-policies"],
    queryFn: () => apiFetch<RetentionPolicyItem[]>("/governance/retention-policies"),
    enabled: tab === "governance",
  });

  const inviteMut = useMutation({
    mutationFn: () =>
      apiFetch("/admin/users/invite", {
        method: "POST",
        body: JSON.stringify({
          email: inviteEmail.trim(),
          full_name: inviteName.trim() || undefined,
          role: inviteRole,
        }),
      }),
    onSuccess: () => {
      setInviteEmail("");
      setInviteName("");
      notify("Member invited to organization.", "success");
      void qc.invalidateQueries({ queryKey: ["admin-users"] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const roleMut = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: string }) =>
      apiFetch(`/admin/users/${userId}/roles`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
      }),
    onSuccess: () => {
      notify("Member role updated.", "success");
      void qc.invalidateQueries({ queryKey: ["admin-users"] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const retMut = useMutation({
    mutationFn: () =>
      apiFetch("/governance/retention-policies", {
        method: "POST",
        body: JSON.stringify({
          classification: retClass,
          retention_days: Number(retDays),
          auto_purge: retAutoPurge,
        }),
      }),
    onSuccess: () => {
      notify("Retention policy saved.", "success");
      void qc.invalidateQueries({ queryKey: ["retention-policies"] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const orgMut = useMutation({
    mutationFn: () =>
      apiFetch("/organizations/current", {
        method: "PATCH",
        body: JSON.stringify({
          name: orgName.trim(),
          description: orgDesc.trim() || null,
          retention_days: Number(orgRetention),
        }),
      }),
    onSuccess: async () => {
      await refreshMe();
      notify("Organization settings saved.", "success");
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const handleInvite = (e: FormEvent) => {
    e.preventDefault();
    inviteMut.mutate();
  };

  const filteredAuditItems = (auditQuery.data?.items ?? []).filter(
    (l) => !auditOutcome || l.outcome === auditOutcome,
  );

  const exportAuditCsv = () => {
    const escapeCsv = (val: string) => `"${val.replace(/"/g, '""')}"`;
    const headers = ["id", "created_at", "actor_email", "action", "resource_type", "resource_id", "outcome"];
    const rows = filteredAuditItems.map((l) =>
      [
        l.id,
        l.created_at,
        l.actor_email ?? "system",
        l.action,
        l.resource_type,
        l.resource_id ?? "",
        l.outcome,
      ]
        .map((v) => escapeCsv(String(v)))
        .join(","),
    );
    const csv = [headers.join(","), ...rows].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "datavault_audit_logs.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    notify(`Exported ${filteredAuditItems.length} audit event(s).`, "success");
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Administration &amp; Governance</h1>
        <p className="text-sm text-muted-foreground">
          Manage members, RBAC roles and permission matrices, redacted audit logs, retention policies, and organization settings.
        </p>
      </div>

      <Tabs
        items={[
          { id: "members", label: "Members & Roles" },
          { id: "matrix", label: "RBAC Matrix" },
          { id: "audit", label: "Audit Explorer" },
          { id: "governance", label: "Retention & Org Settings" },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === "members" ? (
        <div className="space-y-4">
          <Card className="p-4 space-y-3">
            <div className="flex items-center gap-2">
              <UserPlus className="h-4 w-4 text-primary" />
              <h2 className="text-sm font-semibold">Invite Organization Member</h2>
            </div>
            <form onSubmit={handleInvite} className="grid grid-cols-1 md:grid-cols-4 gap-2">
              <Input
                type="email"
                placeholder="colleague@company.io"
                aria-label="Invite email"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                required
              />
              <Input
                placeholder="Full name (optional)"
                aria-label="Invite full name"
                value={inviteName}
                onChange={(e) => setInviteName(e.target.value)}
              />
              <select
                aria-label="Invite role"
                className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value)}
              >
                {(rolesQuery.data ?? [])
                  .filter((r) => r.name !== "super_admin")
                  .map((r) => (
                    <option key={r.id} value={r.name}>
                      {r.display_name}
                    </option>
                  ))}
              </select>
              <Button type="submit" size="sm" disabled={inviteMut.isPending}>
                Invite Member
              </Button>
            </form>
          </Card>

          <Card className="overflow-x-auto p-4">
            {usersQuery.isLoading ? (
              <LoadingState />
            ) : usersQuery.error ? (
              <ErrorState message={(usersQuery.error as Error).message} />
            ) : (
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b text-left text-xs text-muted-foreground">
                    <th className="py-2">Name</th>
                    <th className="py-2">Email</th>
                    <th className="py-2">Role</th>
                    <th className="py-2">MFA</th>
                  </tr>
                </thead>
                <tbody>
                  {(usersQuery.data?.items ?? []).map((u) => (
                    <tr key={u.id} className="border-b last:border-0">
                      <td className="py-2 font-medium">{u.full_name}</td>
                      <td className="py-2 text-xs">{u.email}</td>
                      <td className="py-2">
                        <select
                          aria-label={`Role for ${u.email}`}
                          className="h-8 rounded-md border border-input bg-background px-2 text-xs"
                          value={u.role}
                          onChange={(e) => roleMut.mutate({ userId: u.id, role: e.target.value })}
                        >
                          {(rolesQuery.data ?? []).map((r) => (
                            <option key={r.id} value={r.name}>
                              {r.display_name}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="py-2">
                        {u.mfa_enabled ? <Badge tone="success">Enabled</Badge> : <Badge>Off</Badge>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </div>
      ) : null}

      {tab === "matrix" ? (
        <Card className="p-4 overflow-x-auto space-y-3">
          <div className="flex items-center gap-2">
            <Shield className="h-4 w-4 text-primary" />
            <h2 className="text-sm font-semibold">System Role &amp; Permission Matrix</h2>
          </div>
          {rolesQuery.isLoading ? (
            <LoadingState />
          ) : (
            <div className="space-y-3">
              {(rolesQuery.data ?? []).map((r) => (
                <div key={r.id} className="rounded-md border p-3 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-sm">{r.display_name}</span>
                    <Badge tone="info">{r.permissions.length} permissions</Badge>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {r.permissions.map((perm) => (
                      <Badge key={perm} className="font-mono text-[10px]">
                        {perm}
                      </Badge>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      ) : null}

      {tab === "audit" ? (
        <div className="space-y-3">
          <Card className="p-4 flex flex-wrap items-center gap-2">
            <Input
              className="w-60 text-xs"
              placeholder="Filter action (e.g. auth.login)"
              aria-label="Filter audit action"
              value={auditAction}
              onChange={(e) => {
                setAuditAction(e.target.value);
                setAuditPage(1);
              }}
            />
            <Input
              className="w-52 text-xs"
              placeholder="Resource type (e.g. dataset)"
              aria-label="Filter resource type"
              value={auditResource}
              onChange={(e) => {
                setAuditResource(e.target.value);
                setAuditPage(1);
              }}
            />
            <select
              aria-label="Filter audit outcome"
              className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
              value={auditOutcome}
              onChange={(e) => setAuditOutcome(e.target.value)}
            >
              <option value="">All outcomes</option>
              <option value="success">Success</option>
              <option value="denied">Denied</option>
              <option value="failure">Failure</option>
            </select>
            <Button
              size="sm"
              variant="outline"
              className="ml-auto"
              disabled={filteredAuditItems.length === 0}
              onClick={exportAuditCsv}
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </Button>
          </Card>

          <Card className="overflow-x-auto p-4">
            {auditQuery.isLoading ? (
              <LoadingState />
            ) : !filteredAuditItems.length ? (
              <EmptyState
                title="No matching audit events"
                description="Adjust filters or perform governed workspace actions."
              />
            ) : (
              <>
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="py-2">Time</th>
                      <th className="py-2">Actor</th>
                      <th className="py-2">Action</th>
                      <th className="py-2">Resource</th>
                      <th className="py-2">Outcome</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredAuditItems.map((l) => (
                      <tr key={l.id} className="border-b last:border-0">
                        <td className="py-2">{formatDate(l.created_at)}</td>
                        <td className="py-2">{l.actor_email || "system"}</td>
                        <td className="py-2 font-mono">{l.action}</td>
                        <td className="py-2">{l.resource_type}</td>
                        <td className="py-2">
                          <Badge tone={l.outcome === "success" ? "success" : "danger"}>
                            {l.outcome}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <Pagination
                  page={auditPage}
                  pageSize={20}
                  total={auditQuery.data?.total ?? 0}
                  onPageChange={setAuditPage}
                />
              </>
            )}
          </Card>
        </div>
      ) : null}

      {tab === "governance" ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card className="p-5 space-y-4">
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-primary" />
              <h2 className="text-sm font-semibold">Organization Settings</h2>
            </div>
            <div className="space-y-2 text-xs">
              <label className="block space-y-1">
                <span className="font-medium">Organization Name</span>
                <Input value={orgName} onChange={(e) => setOrgName(e.target.value)} />
              </label>
              <label className="block space-y-1">
                <span className="font-medium">Description</span>
                <Input value={orgDesc} onChange={(e) => setOrgDesc(e.target.value)} />
              </label>
              <label className="block space-y-1">
                <span className="font-medium">Default Retention Days</span>
                <Input
                  type="number"
                  min={1}
                  max={3650}
                  value={orgRetention}
                  onChange={(e) => setOrgRetention(e.target.value)}
                />
              </label>
              <Button size="sm" onClick={() => orgMut.mutate()} disabled={orgMut.isPending}>
                Save Organization Settings
              </Button>
            </div>
          </Card>

          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold">Retention Policies</h2>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <select
                aria-label="Retention classification"
                className="h-9 rounded-md border border-input bg-background px-2"
                value={retClass}
                onChange={(e) => setRetClass(e.target.value)}
              >
                {["public", "internal", "confidential", "restricted"].map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <Input
                type="number"
                className="w-24"
                value={retDays}
                onChange={(e) => setRetDays(e.target.value)}
              />
              <label className="inline-flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={retAutoPurge}
                  onChange={(e) => setRetAutoPurge(e.target.checked)}
                />
                <span>Auto-purge</span>
              </label>
              <Button size="sm" onClick={() => retMut.mutate()}>
                Save Policy
              </Button>
            </div>
            {(retentionQuery.data ?? []).map((p) => (
              <div key={p.id} className="flex justify-between border-b py-1.5 text-xs last:border-0">
                <span className="font-medium capitalize">{p.classification}</span>
                <span>
                  {p.retention_days} days • {p.auto_purge ? "auto-purge" : "manual review"}
                </span>
              </div>
            ))}
          </Card>
        </div>
      ) : null}
    </div>
  );
}
