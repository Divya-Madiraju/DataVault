import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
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
import { Info } from "lucide-react";
import { Badge, Card, EmptyState, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";
import { formatDate } from "@/utils/format";

interface QualityOverview {
  measured_datasets: number;
  averages: Record<string, number>;
  accuracy_disclosure: string;
}

interface QualityMetric {
  id: string;
  overall_score: number;
  completeness: number;
  uniqueness: number;
  validity: number;
  consistency: number;
  accuracy_proxy: number;
  timeliness: number;
  schema_conformity: number;
  null_pct: number;
  duplicate_pct: number;
  column_scores: Record<string, { score?: number; completeness?: number; null_pct?: number }>;
  assumptions_note: string;
  created_at: string;
}

const DIM_LABELS: Record<string, string> = {
  completeness: "Completeness",
  uniqueness: "Uniqueness",
  validity: "Validity",
  consistency: "Consistency",
  accuracy_proxy: "Accuracy Proxy*",
  timeliness: "Timeliness",
  schema_conformity: "Schema Conformity",
};

export function QualityPage() {
  const [selectedId, setSelectedId] = useState("");

  const overviewQuery = useQuery({
    queryKey: ["quality-overview"],
    queryFn: () => apiFetch<QualityOverview>("/quality/overview"),
  });

  const dsQuery = useQuery({
    queryKey: ["datasets-quality"],
    queryFn: () => apiFetch<Paginated<DatasetItem>>("/datasets?page_size=50"),
  });

  const detailQuery = useQuery({
    queryKey: ["quality-detail", selectedId],
    queryFn: () => apiFetch<QualityMetric>(`/datasets/${selectedId}/quality`),
    enabled: Boolean(selectedId),
  });

  const historyQuery = useQuery({
    queryKey: ["quality-history", selectedId],
    queryFn: () => apiFetch<QualityMetric[]>(`/datasets/${selectedId}/quality/history`),
    enabled: Boolean(selectedId),
  });

  const dimData = Object.entries(DIM_LABELS)
    .filter(([key]) => overviewQuery.data?.averages?.[key] !== undefined)
    .map(([key, label]) => ({
      dimension: label,
      score: overviewQuery.data?.averages[key] ?? 0,
    }));

  const trendData = (historyQuery.data ?? [])
    .slice()
    .reverse()
    .map((h) => ({
      date: formatDate(h.created_at),
      overall: Number(h.overall_score.toFixed(1)),
      completeness: Number(h.completeness.toFixed(1)),
    }));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Data Quality Intelligence</h1>
        <p className="text-sm text-muted-foreground">
          Tracks measurable data quality indicators across all 7 dimensions, per-column scores, and historical trends.
        </p>
      </div>

      <Card className="p-4 flex items-start gap-2.5 bg-amber-500/5 border-amber-500/30 text-xs">
        <Info className="h-4 w-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
        <p className="text-muted-foreground">
          <strong className="text-foreground">*Methodology Disclosure:</strong>{" "}
          {overviewQuery.data?.accuracy_disclosure ??
            "Semantic accuracy cannot be measured without a verified ground-truth reference; accuracy_proxy reflects only measurable structural and range validity proxies."}
        </p>
      </Card>

      {overviewQuery.isLoading ? (
        <LoadingState label="Aggregating organization quality metrics..." />
      ) : overviewQuery.data && overviewQuery.data.measured_datasets > 0 ? (
        <Card className="p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">Organization Dimension Averages</h2>
            <Badge tone="info">
              {overviewQuery.data.measured_datasets} measured dataset(s) • Overall{" "}
              {overviewQuery.data.averages.overall_score?.toFixed(1) ?? "—"}%
            </Badge>
          </div>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={dimData}>
                <XAxis dataKey="dimension" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="score" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      ) : (
        <EmptyState
          title="No quality metrics recorded yet"
          description="Select a dataset below or run validation to compute measurable quality indicators."
        />
      )}

      <Card className="p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold">Dataset Health &amp; Trend Drilldown</h2>
          <select
            aria-label="Select dataset for quality drilldown"
            className="h-9 rounded-md border border-input bg-background px-3 text-xs min-w-[240px]"
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
          >
            <option value="">Choose a dataset...</option>
            {(dsQuery.data?.items ?? []).map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </div>

        {detailQuery.isLoading ? <LoadingState /> : null}
        {detailQuery.data ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="space-y-2 text-xs">
              <div className="flex flex-wrap gap-3">
                <span>Overall: <strong>{detailQuery.data.overall_score.toFixed(1)}%</strong></span>
                <span>Null rate: <strong>{detailQuery.data.null_pct.toFixed(2)}%</strong></span>
                <span>Duplicate rate: <strong>{detailQuery.data.duplicate_pct.toFixed(2)}%</strong></span>
              </div>
              <div className="overflow-x-auto border rounded-md">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b bg-muted/40 text-left text-muted-foreground">
                      <th className="p-2">Column</th>
                      <th className="p-2">Score</th>
                      <th className="p-2">Null %</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(detailQuery.data.column_scores ?? {}).map(([col, stats]) => (
                      <tr key={col} className="border-b last:border-0">
                        <td className="p-2 font-mono">{col}</td>
                        <td className="p-2">{stats.score !== undefined ? `${stats.score.toFixed(1)}%` : "—"}</td>
                        <td className="p-2">{stats.null_pct !== undefined ? `${stats.null_pct.toFixed(1)}%` : "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="h-52">
              {trendData.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trendData}>
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="overall" stroke="#3b82f6" strokeWidth={2} />
                    <Line type="monotone" dataKey="completeness" stroke="#10b981" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <p className="text-xs text-muted-foreground">Run validation multiple times to view historical trends.</p>
              )}
            </div>
          </div>
        ) : null}
      </Card>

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
                <td className="p-3 font-medium">
                  <Link to={`/datasets/${ds.id}`} className="text-primary hover:underline">
                    {ds.name}
                  </Link>
                </td>
                <td className="p-3">
                  <Badge
                    tone={
                      ds.validation_status === "passed"
                        ? "success"
                        : ds.validation_status === "failed"
                          ? "danger"
                          : "default"
                    }
                  >
                    {ds.validation_status}
                  </Badge>
                </td>
                <td className="p-3">
                  {ds.quality_score !== null && ds.quality_score !== undefined
                    ? `${ds.quality_score.toFixed(1)}%`
                    : "Not evaluated"}
                </td>
                <td className="p-3 text-xs">{ds.row_count?.toLocaleString() ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
