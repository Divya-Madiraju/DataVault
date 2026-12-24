import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Button, Card, ErrorState, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";

export function ValidationPage() {
  const dsQuery = useQuery({ queryKey: ["datasets-all"], queryFn: () => apiFetch<Paginated<DatasetItem>>("/datasets?page_size=50") });
  const [selectedId, setSelectedId] = useState("");
  const runMut = useMutation({
    mutationFn: (id: string) => apiFetch<{ id: string; total_rows_checked: number; error_count: number; warning_count: number; quality_score: number }>(`/datasets/${id}/validate`, { method: "POST", body: JSON.stringify({}) }),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Validation Workspace</h1>
        <p className="text-sm text-muted-foreground">Run chunk-based rule checks and export CSV/JSON issue reports.</p>
      </div>
      <Card className="p-5 flex flex-wrap items-center gap-3">
        <select className="h-9 rounded-md border border-input bg-background px-3 text-sm min-w-[240px]" value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
          <option value="">Select dataset...</option>
          {(dsQuery.data?.items ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        <Button disabled={!selectedId || runMut.isPending} onClick={() => runMut.mutate(selectedId)}>
          {runMut.isPending ? "Validating..." : "Run Validation"}
        </Button>
      </Card>
      {runMut.error ? <ErrorState message={(runMut.error as Error).message} /> : null}
      {runMut.data ? (
        <Card className="p-5 space-y-2 text-sm">
          <div className="font-semibold">Run completed ({runMut.data.total_rows_checked} rows checked)</div>
          <div className="flex flex-wrap gap-4 text-xs">
            <span>Errors: <strong>{runMut.data.error_count}</strong></span>
            <span>Warnings: <strong>{runMut.data.warning_count}</strong></span>
            <span>Quality score: <strong>{runMut.data.quality_score?.toFixed(1)}%</strong></span>
          </div>
          <a href={`/api/v1/validation-runs/${runMut.data.id}/report?fmt=csv`} className="text-xs text-primary hover:underline inline-block pt-1">
            Download CSV report →
          </a>
        </Card>
      ) : null}
    </div>
  );
}

export function AnalyticsPage() {
  const dsQuery = useQuery({ queryKey: ["datasets-all"], queryFn: () => apiFetch<Paginated<DatasetItem>>("/datasets?page_size=50") });
  const [selectedId, setSelectedId] = useState("");
  const profileQuery = useQuery({
    queryKey: ["profile", selectedId],
    queryFn: () => apiFetch<{ row_count: number; column_count: number; numeric_columns: string[]; columns: Record<string, { type: string; min?: number; max?: number; mean?: number; histogram?: { bin: string; count: number }[] }> }>(`/datasets/${selectedId}/profile`),
    enabled: Boolean(selectedId),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Analytics Workspace</h1>
        <p className="text-sm text-muted-foreground">Server-side profiling, descriptive statistics, and distribution histograms.</p>
      </div>
      <Card className="p-4">
        <select className="h-9 rounded-md border border-input bg-background px-3 text-sm min-w-[260px]" value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
          <option value="">Select dataset to profile...</option>
          {(dsQuery.data?.items ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
      </Card>
      {profileQuery.isLoading ? <LoadingState label="Profiling dataset on server..." /> : null}
      {profileQuery.data ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {profileQuery.data.numeric_columns.map((col) => {
            const info = profileQuery.data.columns[col];
            return (
              <Card key={col} className="p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-sm font-mono">{col}</span>
                  <span className="text-xs text-muted-foreground">mean {info.mean} • [{info.min}, {info.max}]</span>
                </div>
                {info.histogram ? (
                  <div className="h-44">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={info.histogram}>
                        <XAxis dataKey="bin" hide />
                        <YAxis allowDecimals={false} />
                        <Tooltip />
                        <Bar dataKey="count" fill="#6366f1" radius={[3, 3, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : null}
              </Card>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}

export function QualityPage() {
  const dsQuery = useQuery({ queryKey: ["datasets-quality"], queryFn: () => apiFetch<Paginated<DatasetItem>>("/datasets?page_size=50") });
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Data Quality Dashboard</h1>
        <p className="text-sm text-muted-foreground">
          Tracks measurable quality dimensions (completeness, uniqueness, validity, consistency, schema conformity, timeliness).
          Semantic accuracy requires an external reference standard.
        </p>
      </div>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b text-left text-xs text-muted-foreground bg-muted/40">
              <th className="p-3">Dataset</th>
              <th className="p-3">Status</th>
              <th className="p-3">Overall Score</th>
              <th className="p-3">Rows</th>
            </tr>
          </thead>
          <tbody>
            {(dsQuery.data?.items ?? []).map((ds) => (
              <tr key={ds.id} className="border-b last:border-0">
                <td className="p-3 font-medium"><Link to={`/datasets/${ds.id}`} className="text-primary hover:underline">{ds.name}</Link></td>
                <td className="p-3"><Badge tone={ds.validation_status === "passed" ? "success" : ds.validation_status === "failed" ? "danger" : "default"}>{ds.validation_status}</Badge></td>
                <td className="p-3">{ds.quality_score !== null && ds.quality_score !== undefined ? `${ds.quality_score.toFixed(1)}%` : "Not evaluated"}</td>
                <td className="p-3 text-xs">{ds.row_count?.toLocaleString() ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
