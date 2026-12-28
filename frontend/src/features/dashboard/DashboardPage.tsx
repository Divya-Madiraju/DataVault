import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, Database, HardDrive, ShieldAlert, Upload, Workflow } from "lucide-react";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";
import { formatBytes, formatDate } from "@/utils/format";

interface DashboardSummary {
  dataset_count: number;
  total_rows: number;
  avg_quality_score: number | null;
  storage_used_bytes: number;
  storage_quota_bytes: number;
  storage_utilization_pct: number;
  pipeline_count: number;
  pipeline_runs_total: number;
  validation_runs_total: number;
  failed_datasets_count: number;
  formats: { format: string; count: number }[];
  storage_by_format: { format: string; bytes: number }[];
}

const COLORS = ["#3b82f6", "#10b981", "#f59e0b", "#6366f1", "#ec4899", "#14b8a6"];

export function DashboardPage() {
  const summary = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => apiFetch<DashboardSummary>("/dashboard/summary"),
  });
  const recent = useQuery({
    queryKey: ["datasets-recent"],
    queryFn: () => apiFetch<Paginated<DatasetItem>>("/datasets?page_size=6&sort_by=updated_at"),
  });

  if (summary.isLoading) return <LoadingState label="Loading workspace metrics..." />;
  if (summary.error) return <ErrorState message={(summary.error as Error).message} />;
  const data = summary.data!;

  const kpis = [
    { label: "Active Datasets", value: data.dataset_count.toLocaleString(), icon: Database },
    { label: "Total Records", value: data.total_rows.toLocaleString(), icon: Activity },
    {
      label: "Avg Quality Score",
      value: data.avg_quality_score !== null ? `${data.avg_quality_score.toFixed(1)}%` : "—",
      icon: ShieldAlert,
    },
    {
      label: "Validation Health",
      value: `${data.validation_runs_total} runs (${data.failed_datasets_count} failed)`,
      icon: ShieldAlert,
    },
    {
      label: "Storage Used",
      value: `${formatBytes(data.storage_used_bytes)} (${data.storage_utilization_pct.toFixed(1)}%)`,
      icon: HardDrive,
    },
    { label: "ETL Pipelines", value: `${data.pipeline_count} (${data.pipeline_runs_total} runs)`, icon: Workflow },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Executive Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Live organization KPIs computed directly from PostgreSQL metadata and object storage.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/catalog">
            <Button variant="outline" size="sm">Catalog</Button>
          </Link>
          <Link to="/validation">
            <Button variant="outline" size="sm">
              Validation{data.failed_datasets_count > 0 ? ` (${data.failed_datasets_count} failed)` : ""}
            </Button>
          </Link>
          <Link to="/upload">
            <Button size="sm">
              <Upload className="h-4 w-4" />
              Upload dataset
            </Button>
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6 gap-4">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Card key={k.label} className="p-4 space-y-2">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>{k.label}</span>
                <Icon className="h-4 w-4" />
              </div>
              <div className="text-xl font-bold tracking-tight">{k.value}</div>
            </Card>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="p-5">
          <h2 className="text-sm font-semibold mb-4">Datasets by Format</h2>
          {data.formats.length === 0 ? (
            <EmptyState
              title="No datasets uploaded yet"
              description="Upload a CSV, JSON, JSONL, XLSX, Parquet, TXT, or ZIP dataset to see format metrics."
            />
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.formats}>
                  <XAxis dataKey="format" />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card className="p-5">
          <h2 className="text-sm font-semibold mb-4">Storage Footprint by Format</h2>
          {data.storage_by_format.length === 0 ? (
            <EmptyState
              title="Zero storage consumed"
              description="Dataset versions stored in object storage will appear here."
            />
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.storage_by_format}
                    dataKey="bytes"
                    nameKey="format"
                    outerRadius={85}
                    label={(entry) => String(entry.format).toUpperCase()}
                  >
                    {data.storage_by_format.map((_, idx) => (
                      <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(val: number) => formatBytes(val)} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      <Card className="p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold">Recent Datasets</h2>
          <Link to="/datasets" className="text-xs text-primary hover:underline">
            View all →
          </Link>
        </div>
        {!recent.data?.items.length ? (
          <EmptyState
            title="Workspace is empty"
            description="Create your first dataset or import one of the labeled synthetic demo datasets."
            action={
              <Link to="/upload">
                <Button size="sm">Upload Dataset</Button>
              </Link>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Format</th>
                  <th className="py-2 pr-4">Rows</th>
                  <th className="py-2 pr-4">Size</th>
                  <th className="py-2 pr-4">Quality</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Updated</th>
                </tr>
              </thead>
              <tbody>
                {recent.data.items.map((ds) => (
                  <tr key={ds.id} className="border-b last:border-0">
                    <td className="py-2.5 pr-4 font-medium">
                      <Link to={`/datasets/${ds.id}`} className="text-primary hover:underline">
                        {ds.name}
                      </Link>
                      {ds.is_synthetic ? (
                        <Badge tone="warning" className="ml-2">
                          Synthetic
                        </Badge>
                      ) : null}
                    </td>
                    <td className="py-2.5 pr-4 uppercase text-xs">{ds.file_format}</td>
                    <td className="py-2.5 pr-4">{ds.row_count?.toLocaleString() ?? "—"}</td>
                    <td className="py-2.5 pr-4">{formatBytes(ds.file_size_bytes)}</td>
                    <td className="py-2.5 pr-4">
                      {ds.quality_score !== null && ds.quality_score !== undefined
                        ? `${ds.quality_score.toFixed(1)}%`
                        : "—"}
                    </td>
                    <td className="py-2.5 pr-4">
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
                    <td className="py-2.5 text-xs text-muted-foreground">
                      {formatDate(ds.updated_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
