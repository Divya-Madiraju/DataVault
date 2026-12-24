import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";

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
