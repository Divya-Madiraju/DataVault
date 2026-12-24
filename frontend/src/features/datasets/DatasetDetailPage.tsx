import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { Download, History, ShieldCheck } from "lucide-react";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem } from "@/types/api";
import { formatBytes, formatDate } from "@/utils/format";

interface PreviewData {
  columns: string[];
  rows: Record<string, unknown>[];
  total_rows: number | null;
  returned_rows: number;
}
interface SchemaColumn {
  id: string;
  name: string;
  inferred_type: string;
  nullable: boolean;
  description: string | null;
  is_pii_candidate: boolean;
  sample_values: string[];
}
interface SchemaData {
  schema_hash: string;
  columns: SchemaColumn[];
}
interface VersionItem {
  id: string;
  version_number: number;
  original_filename: string;
  file_format: string;
  file_size_bytes: number;
  checksum_sha256: string;
  row_count: number | null;
  change_summary: string | null;
  created_at: string;
}

export function DatasetDetailPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [tab, setTab] = useState<"preview" | "schema" | "versions">("preview");
  const [message, setMessage] = useState<string | null>(null);

  const dsQuery = useQuery({
    queryKey: ["dataset", id],
    queryFn: () => apiFetch<DatasetItem>(`/datasets/${id}`),
    enabled: Boolean(id),
  });
  const previewQuery = useQuery({
    queryKey: ["dataset-preview", id],
    queryFn: () => apiFetch<PreviewData>(`/datasets/${id}/preview?limit=30`),
    enabled: Boolean(id) && tab === "preview",
  });
  const schemaQuery = useQuery({
    queryKey: ["dataset-schema", id],
    queryFn: () => apiFetch<SchemaData>(`/datasets/${id}/schema`),
    enabled: Boolean(id) && tab === "schema",
  });
  const versionsQuery = useQuery({
    queryKey: ["dataset-versions", id],
    queryFn: () => apiFetch<VersionItem[]>(`/datasets/${id}/versions`),
    enabled: Boolean(id) && tab === "versions",
  });

  const validateMut = useMutation({
    mutationFn: () =>
      apiFetch(`/datasets/${id}/validate`, { method: "POST", body: JSON.stringify({}) }),
    onSuccess: () => {
      setMessage("Validation run completed.");
      void qc.invalidateQueries({ queryKey: ["dataset", id] });
    },
  });

  const handleDownload = async () => {
    const link = await apiFetch<{ download_url: string }>(`/datasets/${id}/download-link`);
    window.open(link.download_url, "_blank", "noopener,noreferrer");
  };

  if (dsQuery.isLoading) return <LoadingState />;
  if (dsQuery.error) return <ErrorState message={(dsQuery.error as Error).message} />;
  const ds = dsQuery.data!;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight">{ds.name}</h1>
            {ds.is_synthetic ? <Badge tone="warning">Synthetic Demo Data</Badge> : null}
            <Badge tone={ds.validation_status === "passed" ? "success" : ds.validation_status === "failed" ? "danger" : "default"}>
              {ds.validation_status}
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground mt-1">{ds.description || "No description provided."}</p>
          <div className="flex flex-wrap gap-3 text-xs text-muted-foreground mt-2">
            <span>Format: {ds.file_format.toUpperCase()}</span>
            <span>Version: v{ds.current_version}</span>
            <span>Rows: {ds.row_count?.toLocaleString() ?? "—"}</span>
            <span>Size: {formatBytes(ds.file_size_bytes)}</span>
            <span>Quality: {ds.quality_score !== null && ds.quality_score !== undefined ? `${ds.quality_score.toFixed(1)}%` : "—"}</span>
          </div>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => validateMut.mutate()}>
            <ShieldCheck className="h-4 w-4" />
            Validate
          </Button>
          <Button size="sm" onClick={handleDownload}>
            <Download className="h-4 w-4" />
            Signed Download
          </Button>
        </div>
      </div>

      {message ? <div className="rounded-md bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 px-3 py-2 text-xs">{message}</div> : null}

      <div className="flex gap-2 border-b pb-2">
        {(["preview", "schema", "versions"] as const).map((t) => (
          <Button
            key={t}
            size="sm"
            variant={tab === t ? "primary" : "ghost"}
            onClick={() => setTab(t)}
          >
            {t === "versions" ? <History className="h-3.5 w-3.5" /> : null}
            {t[0].toUpperCase() + t.slice(1)}
          </Button>
        ))}
        <Link to="/analytics" className="ml-auto">
          <Button size="sm" variant="outline">Open in Analytics</Button>
        </Link>
      </div>

      {tab === "preview" ? (
        previewQuery.isLoading ? (
          <LoadingState />
        ) : !previewQuery.data?.rows.length ? (
          <EmptyState title="No preview rows" description="Upload a file to inspect dataset contents." />
        ) : (
          <Card className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b bg-muted/40 text-left">
                  {previewQuery.data.columns.map((c) => (
                    <th key={c} className="p-2.5 font-semibold whitespace-nowrap">{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {previewQuery.data.rows.map((row, rIdx) => (
                  <tr key={rIdx} className="border-b last:border-0">
                    {previewQuery.data.columns.map((c) => (
                      <td key={c} className="p-2.5 whitespace-nowrap max-w-[220px] truncate">
                        {row[c] === null || row[c] === undefined ? <span className="text-muted-foreground italic">null</span> : String(row[c])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )
      ) : null}

      {tab === "schema" ? (
        schemaQuery.isLoading ? (
          <LoadingState />
        ) : !schemaQuery.data?.columns.length ? (
          <EmptyState title="No schema extracted" description="Upload a dataset version first." />
        ) : (
          <Card className="overflow-x-auto">
            <div className="px-4 py-2 border-b text-xs text-muted-foreground font-mono">
              Schema SHA-256: {schemaQuery.data.schema_hash}
            </div>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground bg-muted/40">
                  <th className="p-3">Column</th>
                  <th className="p-3">Type</th>
                  <th className="p-3">Nullable</th>
                  <th className="p-3">Sample Values</th>
                  <th className="p-3">Description</th>
                </tr>
              </thead>
              <tbody>
                {schemaQuery.data.columns.map((c) => (
                  <tr key={c.id} className="border-b last:border-0">
                    <td className="p-3 font-medium font-mono text-xs">{c.name}</td>
                    <td className="p-3"><Badge tone="info">{c.inferred_type}</Badge></td>
                    <td className="p-3 text-xs">{c.nullable ? "Yes" : "No"}</td>
                    <td className="p-3 text-xs text-muted-foreground truncate max-w-xs">{c.sample_values.join(", ")}</td>
                    <td className="p-3 text-xs text-muted-foreground">{c.description || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )
      ) : null}

      {tab === "versions" ? (
        versionsQuery.isLoading ? (
          <LoadingState />
        ) : (
          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground bg-muted/40">
                  <th className="p-3">Version</th>
                  <th className="p-3">File</th>
                  <th className="p-3">Rows</th>
                  <th className="p-3">Size</th>
                  <th className="p-3">Checksum</th>
                  <th className="p-3">Summary</th>
                  <th className="p-3">Created</th>
                </tr>
              </thead>
              <tbody>
                {(versionsQuery.data ?? []).map((v) => (
                  <tr key={v.id} className="border-b last:border-0">
                    <td className="p-3 font-semibold">v{v.version_number}</td>
                    <td className="p-3 text-xs">{v.original_filename}</td>
                    <td className="p-3 text-xs">{v.row_count?.toLocaleString() ?? "—"}</td>
                    <td className="p-3 text-xs">{formatBytes(v.file_size_bytes)}</td>
                    <td className="p-3 text-xs font-mono">{v.checksum_sha256.slice(0, 12)}…</td>
                    <td className="p-3 text-xs text-muted-foreground">{v.change_summary || "—"}</td>
                    <td className="p-3 text-xs text-muted-foreground">{formatDate(v.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )
      ) : null}
    </div>
  );
}
