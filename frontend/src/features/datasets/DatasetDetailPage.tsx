import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { Download, ShieldCheck, Upload } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Tabs } from "@/components/Tabs";
import { useToast } from "@/components/toastContext";
import { Badge, Button, Card, EmptyState, ErrorState, Input, LoadingState } from "@/components/ui";
import { MetadataEditorTab, type EditableColumn } from "@/features/datasets/MetadataEditorTab";
import { PermissionsTab } from "@/features/datasets/PermissionsTab";
import { VersionHistoryTab, type VersionItem } from "@/features/datasets/VersionHistoryTab";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiError, apiDownload, apiFetch } from "@/services/api";
import type { DatasetItem } from "@/types/api";
import { formatBytes } from "@/utils/format";

interface PreviewData {
  columns: string[];
  rows: Record<string, unknown>[];
  total_rows: number | null;
  returned_rows: number;
}
interface SchemaData {
  schema_hash: string;
  columns: EditableColumn[];
}

export function DatasetDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const { notify } = useToast();
  const [tab, setTab] = useState("preview");
  const [exportFmt, setExportFmt] = useState("csv");
  const [message, setMessage] = useState<string | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [versionFile, setVersionFile] = useState<File | null>(null);
  const [changeSummary, setChangeSummary] = useState("");
  const [uploadError, setUploadError] = useState<string | null>(null);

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
    enabled: Boolean(id) && (tab === "schema" || tab === "metadata"),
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

  const uploadMut = useMutation({
    mutationFn: async () => {
      if (!versionFile) throw new Error("Please select a file.");
      const form = new FormData();
      form.append("file", versionFile);
      if (changeSummary.trim()) {
        form.append("change_summary", changeSummary.trim());
      }
      return apiFetch(`/datasets/${id}/upload`, { method: "POST", body: form });
    },
    onSuccess: () => {
      setUploadOpen(false);
      setVersionFile(null);
      setChangeSummary("");
      setUploadError(null);
      notify("Uploaded new dataset version.", "success");
      void qc.invalidateQueries({ queryKey: ["dataset", id] });
      void qc.invalidateQueries({ queryKey: ["dataset-preview", id] });
      void qc.invalidateQueries({ queryKey: ["dataset-schema", id] });
      void qc.invalidateQueries({ queryKey: ["dataset-versions", id] });
    },
    onError: (err) => {
      setUploadError(err instanceof ApiError ? err.message : (err as Error).message);
    },
  });

  const handleVersionFilePick = (picked: File | null) => {
    setUploadError(null);
    if (!picked) {
      setVersionFile(null);
      return;
    }
    const allowed = new Set(["csv", "tsv", "json", "jsonl", "ndjson", "xlsx", "parquet", "txt", "zip"]);
    const ext = picked.name.split(".").pop()?.toLowerCase() ?? "";
    if (!allowed.has(ext)) {
      setVersionFile(null);
      setUploadError(`Unsupported file extension '.${ext}'.`);
      return;
    }
    if (picked.size > 100 * 1024 * 1024) {
      setVersionFile(null);
      setUploadError("File exceeds 100 MB upload limit.");
      return;
    }
    setVersionFile(picked);
  };

  const handleDownload = async () => {
    const link = await apiFetch<{ download_url: string }>(`/datasets/${id}/download-link`);
    window.open(link.download_url, "_blank", "noopener,noreferrer");
  };

  const handleExport = async () => {
    try {
      await apiDownload(`/datasets/${id}/export?fmt=${exportFmt}`, `dataset.${exportFmt}`);
      notify(`Exported as ${exportFmt.toUpperCase()}.`, "success");
    } catch (err) {
      notify((err as Error).message, "error");
    }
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
        <div className="flex flex-wrap gap-2">
          {hasPermission("dataset:upload") ? (
            <Button variant="outline" size="sm" onClick={() => setUploadOpen(true)}>
              <Upload className="h-4 w-4" />
              New Version
            </Button>
          ) : null}
          <Button variant="outline" size="sm" onClick={() => validateMut.mutate()}>
            <ShieldCheck className="h-4 w-4" />
            Validate
          </Button>
          <select
            aria-label="Export format"
            className="h-8 rounded-md border border-input bg-background px-2 text-xs"
            value={exportFmt}
            onChange={(e) => setExportFmt(e.target.value)}
          >
            <option value="csv">CSV</option>
            <option value="json">JSON</option>
            <option value="jsonl">JSONL</option>
            <option value="xlsx">XLSX</option>
          </select>
          <Button variant="outline" size="sm" onClick={() => void handleExport()}>
            Export
          </Button>
          <Button size="sm" onClick={handleDownload}>
            <Download className="h-4 w-4" />
            Signed Download
          </Button>
        </div>
      </div>

      {message ? <div className="rounded-md bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 px-3 py-2 text-xs">{message}</div> : null}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <Tabs
          items={[
            { id: "preview", label: "Preview" },
            { id: "schema", label: "Schema" },
            { id: "metadata", label: "Metadata & Dictionary" },
            { id: "versions", label: "Versions" },
            ...(hasPermission("dataset:share") ? [{ id: "permissions", label: "Sharing" }] : []),
          ]}
          active={tab}
          onChange={setTab}
          className="flex-1"
        />
        <Link to="/analytics">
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

      {tab === "metadata" ? (
        <MetadataEditorTab dataset={ds} columns={schemaQuery.data?.columns ?? []} />
      ) : null}

      {tab === "versions" ? (
        versionsQuery.isLoading ? (
          <LoadingState />
        ) : (
          <VersionHistoryTab
            datasetId={ds.id}
            currentVersion={ds.current_version}
            versions={versionsQuery.data ?? []}
          />
        )
      ) : null}

      {tab === "permissions" ? <PermissionsTab datasetId={ds.id} /> : null}

      <Modal
        open={uploadOpen}
        title="Upload New Dataset Version"
        description={`Replace contents of '${ds.name}' while preserving version history and lineage.`}
        onClose={() => {
          setUploadOpen(false);
          setVersionFile(null);
          setChangeSummary("");
          setUploadError(null);
        }}
      >
        <div className="space-y-3">
          {uploadError ? <ErrorState message={uploadError} /> : null}
          <div>
            <label htmlFor="version-file-input" className="text-xs font-medium block mb-1">
              Dataset File
            </label>
            <input
              id="version-file-input"
              aria-label="New version file"
              type="file"
              accept=".csv,.tsv,.json,.jsonl,.ndjson,.xlsx,.parquet,.txt,.zip"
              className="block w-full text-xs file:mr-3 file:rounded-md file:border file:border-input file:bg-background file:px-3 file:py-1.5 file:text-xs file:font-medium"
              onChange={(e) => handleVersionFilePick(e.target.files?.[0] ?? null)}
            />
          </div>
          <div>
            <label htmlFor="version-change-summary" className="text-xs font-medium block mb-1">
              Change Summary
            </label>
            <Input
              id="version-change-summary"
              aria-label="Change summary"
              value={changeSummary}
              onChange={(e) => setChangeSummary(e.target.value)}
              placeholder="e.g. Backfilled Q4 rows and normalized currency column"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setUploadOpen(false);
                setUploadError(null);
              }}
            >
              Cancel
            </Button>
            <Button
              size="sm"
              disabled={!versionFile || uploadMut.isPending}
              onClick={() => uploadMut.mutate()}
            >
              {uploadMut.isPending ? "Uploading..." : "Upload Version"}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
