import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Badge, Button, Card, EmptyState, ErrorState, Input, LoadingState } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";
import { formatBytes, formatDate } from "@/utils/format";

export function PipelinesPage() {
  const query = useQuery({
    queryKey: ["pipelines"],
    queryFn: () => apiFetch<{ id: string; name: string; pipeline_type: string; is_active: boolean; steps: { name: string; operation: string }[]; created_at: string }[]>("/pipelines"),
  });
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">ETL Pipelines</h1>
        <p className="text-sm text-muted-foreground">DAG-validated, parameterized transformation pipelines backed by Celery workers.</p>
      </div>
      {query.isLoading ? <LoadingState /> : !query.data?.length ? (
        <EmptyState title="No pipelines configured" description="Create pipelines via the REST API (/api/v1/pipelines) to automate transformations and lineage." />
      ) : (
        <div className="grid gap-3">
          {query.data.map((p) => (
            <Card key={p.id} className="p-4 flex items-center justify-between">
              <div>
                <div className="font-semibold text-sm">{p.name}</div>
                <div className="text-xs text-muted-foreground">{p.pipeline_type} • {p.steps.length} steps • {formatDate(p.created_at)}</div>
              </div>
              <Badge tone={p.is_active ? "success" : "default"}>{p.is_active ? "active" : "paused"}</Badge>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function LineagePage() {
  const query = useQuery({
    queryKey: ["lineage-graph"],
    queryFn: () => apiFetch<{ nodes: { id: string; node_type: string; label: string }[]; edges: { id: string; source: string; target: string; edge_type: string }[] }>("/lineage/graph"),
  });
  if (query.isLoading) return <LoadingState />;
  const nodes = query.data?.nodes ?? [];
  const edges = query.data?.edges ?? [];
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Data Lineage Explorer</h1>
        <p className="text-sm text-muted-foreground">Directed source-to-target transformation graph across datasets and pipelines.</p>
      </div>
      {!nodes.length ? (
        <EmptyState title="No lineage edges yet" description="Execute an ETL pipeline to automatically record lineage relationships." />
      ) : (
        <Card className="p-6 overflow-x-auto">
          <svg viewBox="0 0 800 300" className="w-full min-w-[600px] h-72">
            {nodes.map((n, i) => {
              const x = 100 + (i % 4) * 185;
              const y = 60 + Math.floor(i / 4) * 110;
              return (
                <g key={n.id}>
                  <rect x={x - 70} y={y - 24} width={140} height={48} rx={8} className="fill-muted stroke-primary" strokeWidth={1.5} />
                  <text x={x} y={y - 4} textAnchor="middle" className="fill-foreground text-[11px] font-semibold">{n.label.slice(0, 18)}</text>
                  <text x={x} y={y + 12} textAnchor="middle" className="fill-muted-foreground text-[9px] uppercase">{n.node_type}</text>
                </g>
              );
            })}
          </svg>
          <div className="text-xs text-muted-foreground mt-2">{nodes.length} nodes • {edges.length} directed edges</div>
        </Card>
      )}
    </div>
  );
}

export function IntelligencePage() {
  const dsQuery = useQuery({ queryKey: ["datasets-all"], queryFn: () => apiFetch<Paginated<DatasetItem>>("/datasets?page_size=50") });
  const [selectedId, setSelectedId] = useState("");
  const [question, setQuestion] = useState("Show total amount by region");
  const anomalyMut = useMutation({
    mutationFn: (id: string) => apiFetch<{ anomaly_count: number; total_rows: number; method: string; elapsed_ms: number }>(`/intelligence/datasets/${id}/anomalies`, { method: "POST", body: JSON.stringify({ method: "isolation_forest" }) }),
  });
  const askMut = useMutation({
    mutationFn: ({ id, q }: { id: string; q: string }) => apiFetch<Record<string, unknown>>(`/intelligence/datasets/${id}/ask`, { method: "POST", body: JSON.stringify({ query: q }) }),
  });
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">AI Intelligence Workspace</h1>
        <p className="text-sm text-muted-foreground">Explainable Isolation Forest anomalies, drift detection, PII heuristics, and safe NL analytics.</p>
      </div>
      <Card className="p-5 space-y-4">
        <select className="h-9 rounded-md border border-input bg-background px-3 text-sm min-w-[260px]" value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
          <option value="">Select dataset...</option>
          {(dsQuery.data?.items ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        <div className="flex flex-wrap gap-2">
          <Button disabled={!selectedId || anomalyMut.isPending} onClick={() => anomalyMut.mutate(selectedId)}>Detect Anomalies (Isolation Forest)</Button>
        </div>
        <div className="flex flex-wrap gap-2">
          <Input className="flex-1 min-w-[240px]" value={question} onChange={(e) => setQuestion(e.target.value)} />
          <Button variant="outline" disabled={!selectedId || askMut.isPending} onClick={() => askMut.mutate({ id: selectedId, q: question })}>Ask Safe NL Query</Button>
        </div>
      </Card>
      {anomalyMut.error ? <ErrorState message={(anomalyMut.error as Error).message} /> : null}
      {anomalyMut.data ? (
        <Card className="p-4 text-sm">
          Flagged <strong>{anomalyMut.data.anomaly_count}</strong> anomalies out of {anomalyMut.data.total_rows} rows ({anomalyMut.data.method}, {anomalyMut.data.elapsed_ms} ms).
        </Card>
      ) : null}
      {askMut.data ? (
        <Card className="p-4 text-xs font-mono overflow-x-auto"><pre>{JSON.stringify(askMut.data, null, 2)}</pre></Card>
      ) : null}
    </div>
  );
}

export function AdminPage() {
  const users = useQuery({ queryKey: ["admin-users"], queryFn: () => apiFetch<Paginated<{ id: string; email: string; full_name: string; role: string; mfa_enabled: boolean }>>("/admin/users") });
  const logs = useQuery({ queryKey: ["audit-logs"], queryFn: () => apiFetch<Paginated<{ id: string; actor_email: string; action: string; resource_type: string; outcome: string; created_at: string }>>("/admin/audit-logs?page_size=20") });
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Administration &amp; Audit</h1>
        <p className="text-sm text-muted-foreground">Manage organization members, RBAC roles, and inspect redacted security audit logs.</p>
      </div>
      <Card className="overflow-x-auto p-4">
        <h2 className="text-sm font-semibold mb-3">Members</h2>
        <table className="w-full text-sm">
          <thead><tr className="border-b text-left text-xs text-muted-foreground"><th className="py-2">Name</th><th className="py-2">Email</th><th className="py-2">Role</th><th className="py-2">MFA</th></tr></thead>
          <tbody>
            {(users.data?.items ?? []).map((u) => (
              <tr key={u.id} className="border-b last:border-0">
                <td className="py-2 font-medium">{u.full_name}</td>
                <td className="py-2 text-xs">{u.email}</td>
                <td className="py-2"><Badge tone="info">{u.role}</Badge></td>
                <td className="py-2">{u.mfa_enabled ? <Badge tone="success">Enabled</Badge> : <Badge>Off</Badge>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card className="overflow-x-auto p-4">
        <h2 className="text-sm font-semibold mb-3">Recent Audit Events</h2>
        {!logs.data?.items.length ? <EmptyState title="No audit events yet" description="Security and governance events will appear here." /> : (
          <table className="w-full text-xs">
            <thead><tr className="border-b text-left text-muted-foreground"><th className="py-2">Time</th><th className="py-2">Actor</th><th className="py-2">Action</th><th className="py-2">Resource</th><th className="py-2">Outcome</th></tr></thead>
            <tbody>
              {logs.data.items.map((l) => (
                <tr key={l.id} className="border-b last:border-0">
                  <td className="py-2">{formatDate(l.created_at)}</td>
                  <td className="py-2">{l.actor_email || "system"}</td>
                  <td className="py-2 font-mono">{l.action}</td>
                  <td className="py-2">{l.resource_type}</td>
                  <td className="py-2"><Badge tone={l.outcome === "success" ? "success" : "danger"}>{l.outcome}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}

export function StoragePage() {
  const q = useQuery({ queryKey: ["dashboard-summary"], queryFn: () => apiFetch<{ storage_used_bytes: number; storage_quota_bytes: number; storage_utilization_pct: number; storage_by_format: { format: string; bytes: number }[] }>("/dashboard/summary") });
  if (q.isLoading) return <LoadingState />;
  const d = q.data!;
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold tracking-tight">Storage &amp; Quota Usage</h1>
      <Card className="p-6 space-y-3">
        <div className="flex justify-between text-sm font-medium">
          <span>{formatBytes(d.storage_used_bytes)} used</span>
          <span>{formatBytes(d.storage_quota_bytes)} quota ({d.storage_utilization_pct.toFixed(1)}%)</span>
        </div>
        <div className="h-3 rounded-full bg-muted overflow-hidden">
          <div className="h-full bg-primary transition-all" style={{ width: `${Math.min(100, d.storage_utilization_pct)}%` }} />
        </div>
      </Card>
    </div>
  );
}

export function SettingsPage() {
  const { me } = useAuth();
  return (
    <div className="space-y-5 max-w-xl">
      <h1 className="text-2xl font-bold tracking-tight">Profile &amp; Security Settings</h1>
      <Card className="p-5 space-y-2 text-sm">
        <div><strong>Name:</strong> {me?.user.full_name}</div>
        <div><strong>Email:</strong> {me?.user.email}</div>
        <div><strong>Role:</strong> {me?.role}</div>
        <div><strong>MFA Status:</strong> {me?.user.mfa_enabled ? "Enabled (TOTP)" : "Not enabled"}</div>
        <div><strong>Permissions:</strong> {me?.permissions.length ?? 0} granted</div>
      </Card>
    </div>
  );
}
