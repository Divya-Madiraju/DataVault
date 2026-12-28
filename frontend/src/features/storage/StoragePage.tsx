import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import { formatBytes } from "@/utils/format";

interface StorageSummary {
  storage_used_bytes: number;
  storage_quota_bytes: number;
  storage_utilization_pct: number;
  storage_by_format: { format: string; bytes: number }[];
}

export function StoragePage() {
  const q = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => apiFetch<StorageSummary>("/dashboard/summary"),
  });

  if (q.isLoading) return <LoadingState label="Calculating storage usage..." />;
  const d = q.data!;
  const chartData = (d.storage_by_format ?? []).map((item) => ({
    format: item.format.toUpperCase(),
    kib: Number((item.bytes / 1024).toFixed(2)),
  }));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Storage &amp; Quota Usage</h1>
        <p className="text-sm text-muted-foreground">
          Monitor organization object-storage consumption and breakdown by file format.
        </p>
      </div>

      <Card className="p-6 space-y-3">
        <div className="flex justify-between text-sm font-medium">
          <span>{formatBytes(d.storage_used_bytes)} used</span>
          <span>
            {formatBytes(d.storage_quota_bytes)} quota ({d.storage_utilization_pct.toFixed(1)}%)
          </span>
        </div>
        <div className="h-3 rounded-full bg-muted overflow-hidden">
          <div
            className="h-full bg-primary transition-all"
            style={{ width: `${Math.min(100, d.storage_utilization_pct)}%` }}
          />
        </div>
      </Card>

      {chartData.length > 0 ? (
        <Card className="p-5 space-y-3">
          <h2 className="text-sm font-semibold">Storage by Format (KiB)</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <XAxis dataKey="format" />
                <YAxis />
                <Tooltip />
                <Bar dataKey="kib" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      ) : null}
    </div>
  );
}
