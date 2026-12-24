import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Play } from "lucide-react";
import { Tabs } from "@/components/Tabs";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";

interface NumericProfile {
  type: "numeric";
  count: number;
  min?: number;
  max?: number;
  mean?: number;
  std?: number;
  q1?: number;
  median?: number;
  q3?: number;
  iqr?: number;
  outlier_count?: number;
  histogram?: { bin: string; count: number }[];
}

interface CategoricalProfile {
  type: "categorical";
  count: number;
  distinct?: number;
  top_values?: { value: string; count: number }[];
}

interface ProfileResponse {
  row_count: number;
  column_count: number;
  numeric_columns: string[];
  categorical_columns: string[];
  missing_summary: Record<string, { null_count: number; null_pct: number }>;
  correlation_matrix: { columns: string[]; matrix: number[][] };
  columns: Record<string, NumericProfile | CategoricalProfile>;
}

interface AggResult {
  kind: "grouped" | "time_series" | "scalar";
  aggregation: string;
  points?: { label: string; value: number }[];
  value?: number;
}

export function AnalyticsPage() {
  const [selectedId, setSelectedId] = useState("");
  const [tab, setTab] = useState("distributions");
  const [groupBy, setGroupBy] = useState("");
  const [metricCol, setMetricCol] = useState("");
  const [aggFunc, setAggFunc] = useState("sum");
  const [dateCol, setDateCol] = useState("");
  const [dateFreq, setDateFreq] = useState("M");

  const dsQuery = useQuery({
    queryKey: ["datasets-all"],
    queryFn: () => apiFetch<Paginated<DatasetItem>>("/datasets?page_size=50"),
  });

  const profileQuery = useQuery({
    queryKey: ["profile", selectedId],
    queryFn: () => apiFetch<ProfileResponse>(`/datasets/${selectedId}/profile`),
    enabled: Boolean(selectedId),
  });

  const aggMut = useMutation({
    mutationFn: () =>
      apiFetch<AggResult>(`/datasets/${selectedId}/analytics`, {
        method: "POST",
        body: JSON.stringify({
          group_by: dateCol ? undefined : groupBy || undefined,
          metric_column: metricCol || undefined,
          agg_func: aggFunc,
          date_column: dateCol || undefined,
          date_freq: dateFreq,
          limit: 50,
        }),
      }),
  });

  const profile = profileQuery.data;
  const allCols = profile
    ? [...profile.numeric_columns, ...profile.categorical_columns]
    : [];
  const missingData = profile
    ? Object.entries(profile.missing_summary).map(([col, info]) => ({
        col,
        null_pct: info.null_pct,
        null_count: info.null_count,
      }))
    : [];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Analytics Workspace</h1>
        <p className="text-sm text-muted-foreground">
          Server-side profiling, descriptive statistics, IQR outliers, correlations, missing values, and safe aggregations.
        </p>
      </div>

      <Card className="p-4 flex flex-wrap items-center gap-3">
        <select
          aria-label="Select dataset to profile"
          className="h-9 rounded-md border border-input bg-background px-3 text-sm min-w-[260px]"
          value={selectedId}
          onChange={(e) => {
            setSelectedId(e.target.value);
            setGroupBy("");
            setMetricCol("");
            setDateCol("");
            aggMut.reset();
          }}
        >
          <option value="">Select dataset to profile...</option>
          {(dsQuery.data?.items ?? []).map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
        {profile ? (
          <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
            <Badge tone="info">{profile.row_count.toLocaleString()} rows</Badge>
            <Badge>{profile.column_count} cols</Badge>
            <Badge>{profile.numeric_columns.length} numeric</Badge>
          </div>
        ) : null}
      </Card>

      {profileQuery.isLoading ? <LoadingState label="Profiling dataset on server..." /> : null}
      {profileQuery.error ? <ErrorState message={(profileQuery.error as Error).message} /> : null}

      {profile ? (
        <div className="space-y-4">
          <Tabs
            items={[
              { id: "distributions", label: "Distributions & Outliers" },
              { id: "correlations", label: "Correlations & Missing" },
              { id: "builder", label: "Aggregation Builder" },
            ]}
            active={tab}
            onChange={setTab}
          />

          {tab === "distributions" ? (
            <div className="space-y-4">
              {profile.numeric_columns.length === 0 ? (
                <EmptyState
                  title="No numeric columns"
                  description="Check Categorical distributions or try a dataset with numeric fields."
                />
              ) : (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  {profile.numeric_columns.map((col) => {
                    const info = profile.columns[col] as NumericProfile;
                    return (
                      <Card key={col} className="p-4 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-sm font-mono">{col}</span>
                          <span className="text-xs text-muted-foreground">
                            mean {info.mean ?? "—"} • IQR [{info.q1 ?? "—"}, {info.q3 ?? "—"}]
                          </span>
                        </div>
                        <div className="flex flex-wrap gap-2 text-[11px] text-muted-foreground">
                          <span>min: {info.min ?? "—"}</span>
                          <span>median: {info.median ?? "—"}</span>
                          <span>max: {info.max ?? "—"}</span>
                          <span>std: {info.std ?? "—"}</span>
                          {(info.outlier_count ?? 0) > 0 ? (
                            <Badge tone="warning">{info.outlier_count} IQR outliers</Badge>
                          ) : (
                            <Badge tone="success">0 outliers</Badge>
                          )}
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
              )}

              {profile.categorical_columns.length > 0 ? (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  {profile.categorical_columns.slice(0, 4).map((col) => {
                    const info = profile.columns[col] as CategoricalProfile;
                    return (
                      <Card key={col} className="p-4 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-sm font-mono">{col}</span>
                          <Badge>{info.distinct ?? 0} distinct</Badge>
                        </div>
                        {info.top_values?.length ? (
                          <div className="h-40">
                            <ResponsiveContainer width="100%" height="100%">
                              <BarChart data={info.top_values}>
                                <XAxis dataKey="value" tick={{ fontSize: 10 }} />
                                <YAxis allowDecimals={false} />
                                <Tooltip />
                                <Bar dataKey="count" fill="#10b981" radius={[3, 3, 0, 0]} />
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
          ) : null}

          {tab === "correlations" ? (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <Card className="p-4 space-y-3 overflow-x-auto">
                <h2 className="text-sm font-semibold">Correlation Matrix (Pearson)</h2>
                {profile.correlation_matrix.columns.length < 2 ? (
                  <p className="text-xs text-muted-foreground">
                    At least 2 numeric columns are required to compute correlations.
                  </p>
                ) : (
                  <table className="text-[11px] border-collapse">
                    <thead>
                      <tr>
                        <th className="p-1.5" />
                        {profile.correlation_matrix.columns.map((c) => (
                          <th key={c} className="p-1.5 font-mono text-left">
                            {c.slice(0, 10)}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {profile.correlation_matrix.matrix.map((row, ri) => (
                        <tr key={profile.correlation_matrix.columns[ri]}>
                          <td className="p-1.5 font-mono font-medium">
                            {profile.correlation_matrix.columns[ri].slice(0, 10)}
                          </td>
                          {row.map((val, ci) => {
                            const intensity = Math.min(1, Math.abs(val));
                            const bg =
                              val >= 0
                                ? `rgba(59, 130, 246, ${0.12 + intensity * 0.65})`
                                : `rgba(239, 68, 68, ${0.12 + intensity * 0.65})`;
                            return (
                              <td
                                key={ci}
                                className="p-2 text-center font-mono border border-background rounded"
                                style={{ backgroundColor: bg }}
                              >
                                {val.toFixed(2)}
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </Card>

              <Card className="p-4 space-y-3">
                <h2 className="text-sm font-semibold">Missing Values by Column (%)</h2>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={missingData}>
                      <XAxis dataKey="col" tick={{ fontSize: 10 }} />
                      <YAxis domain={[0, 100]} />
                      <Tooltip />
                      <Bar dataKey="null_pct" fill="#f59e0b" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            </div>
          ) : null}

          {tab === "builder" ? (
            <Card className="p-5 space-y-4">
              <div className="flex flex-wrap items-end gap-3 text-xs">
                <label className="space-y-1">
                  <span className="block font-medium">Group By</span>
                  <select
                    aria-label="Group by column"
                    className="h-9 rounded-md border border-input bg-background px-2.5"
                    value={groupBy}
                    onChange={(e) => setGroupBy(e.target.value)}
                  >
                    <option value="">None</option>
                    {allCols.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="block font-medium">Date Column (optional)</span>
                  <select
                    aria-label="Date column"
                    className="h-9 rounded-md border border-input bg-background px-2.5"
                    value={dateCol}
                    onChange={(e) => setDateCol(e.target.value)}
                  >
                    <option value="">None</option>
                    {allCols.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </label>
                {dateCol ? (
                  <label className="space-y-1">
                    <span className="block font-medium">Interval</span>
                    <select
                      aria-label="Date frequency"
                      className="h-9 rounded-md border border-input bg-background px-2.5"
                      value={dateFreq}
                      onChange={(e) => setDateFreq(e.target.value)}
                    >
                      <option value="D">Daily</option>
                      <option value="W">Weekly</option>
                      <option value="M">Monthly</option>
                      <option value="Q">Quarterly</option>
                      <option value="Y">Yearly</option>
                    </select>
                  </label>
                ) : null}
                <label className="space-y-1">
                  <span className="block font-medium">Metric</span>
                  <select
                    aria-label="Metric column"
                    className="h-9 rounded-md border border-input bg-background px-2.5"
                    value={metricCol}
                    onChange={(e) => setMetricCol(e.target.value)}
                  >
                    <option value="">Row count</option>
                    {profile.numeric_columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="block font-medium">Aggregation</span>
                  <select
                    aria-label="Aggregation function"
                    className="h-9 rounded-md border border-input bg-background px-2.5"
                    value={aggFunc}
                    onChange={(e) => setAggFunc(e.target.value)}
                  >
                    {["sum", "mean", "count", "min", "max", "median"].map((fn) => (
                      <option key={fn} value={fn}>
                        {fn.toUpperCase()}
                      </option>
                    ))}
                  </select>
                </label>
                <Button size="sm" onClick={() => aggMut.mutate()} disabled={aggMut.isPending}>
                  <Play className="h-4 w-4" />
                  Run Query
                </Button>
              </div>

              {aggMut.error ? <ErrorState message={(aggMut.error as Error).message} /> : null}
              {aggMut.data ? (
                aggMut.data.kind === "scalar" ? (
                  <div className="rounded-md border bg-muted/40 p-6 text-center">
                    <div className="text-xs text-muted-foreground uppercase">{aggMut.data.aggregation}</div>
                    <div className="text-3xl font-bold mt-1">
                      {aggMut.data.value?.toLocaleString() ?? 0}
                    </div>
                  </div>
                ) : (
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      {aggMut.data.kind === "time_series" ? (
                        <LineChart data={aggMut.data.points ?? []}>
                          <XAxis dataKey="label" tick={{ fontSize: 10 }} />
                          <YAxis />
                          <Tooltip />
                          <Line type="monotone" dataKey="value" stroke="#3b82f6" strokeWidth={2} />
                        </LineChart>
                      ) : (
                        <BarChart data={aggMut.data.points ?? []}>
                          <XAxis dataKey="label" tick={{ fontSize: 10 }} />
                          <YAxis />
                          <Tooltip />
                          <Bar dataKey="value" fill="#6366f1" radius={[3, 3, 0, 0]} />
                        </BarChart>
                      )}
                    </ResponsiveContainer>
                  </div>
                )
              ) : null}
            </Card>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
