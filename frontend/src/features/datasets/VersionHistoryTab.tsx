import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitCompare, RotateCcw } from "lucide-react";
import { ConfirmDialog } from "@/components/Modal";
import { useToast } from "@/components/toastContext";
import { Badge, Button, Card, EmptyState, ErrorState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import { formatBytes, formatDate } from "@/utils/format";

export interface VersionItem {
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

interface CompareResult {
  from_version: number;
  to_version: number;
  row_delta: number | null;
  size_delta_bytes: number;
  added_columns: string[];
  removed_columns: string[];
  type_changes: { column: string; from_type: string; to_type: string }[];
  checksum_changed: boolean;
}

export function VersionHistoryTab({
  datasetId,
  currentVersion,
  versions,
}: {
  datasetId: string;
  currentVersion: number;
  versions: VersionItem[];
}) {
  const qc = useQueryClient();
  const { notify } = useToast();
  const [fromId, setFromId] = useState(versions.length >= 2 ? versions[1].id : "");
  const [toId, setToId] = useState(versions.length >= 1 ? versions[0].id : "");
  const [restoreTarget, setRestoreTarget] = useState<VersionItem | null>(null);

  const compareQuery = useQuery({
    queryKey: ["version-compare", datasetId, fromId, toId],
    queryFn: () =>
      apiFetch<CompareResult>(
        `/datasets/${datasetId}/versions/compare?from_version_id=${fromId}&to_version_id=${toId}`,
      ),
    enabled: Boolean(fromId && toId && fromId !== toId),
  });

  const restoreMut = useMutation({
    mutationFn: (versionId: string) =>
      apiFetch(`/datasets/${datasetId}/restore/${versionId}`, { method: "POST" }),
    onSuccess: () => {
      setRestoreTarget(null);
      notify("Version restored as the new active version.", "success");
      void qc.invalidateQueries({ queryKey: ["dataset", datasetId] });
      void qc.invalidateQueries({ queryKey: ["dataset-versions", datasetId] });
      void qc.invalidateQueries({ queryKey: ["dataset-preview", datasetId] });
      void qc.invalidateQueries({ queryKey: ["dataset-schema", datasetId] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  if (!versions.length) {
    return <EmptyState title="No versions yet" description="Upload a file to create version 1." />;
  }

  return (
    <div className="space-y-4">
      {versions.length >= 2 ? (
        <Card className="p-4 space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <GitCompare className="h-4 w-4 text-primary" />
            <span className="font-semibold">Compare Versions:</span>
            <select
              aria-label="Baseline version"
              className="h-8 rounded-md border border-input bg-background px-2"
              value={fromId}
              onChange={(e) => setFromId(e.target.value)}
            >
              {versions.map((v) => (
                <option key={v.id} value={v.id}>
                  v{v.version_number} ({v.original_filename})
                </option>
              ))}
            </select>
            <span>→</span>
            <select
              aria-label="Target version"
              className="h-8 rounded-md border border-input bg-background px-2"
              value={toId}
              onChange={(e) => setToId(e.target.value)}
            >
              {versions.map((v) => (
                <option key={v.id} value={v.id}>
                  v{v.version_number} ({v.original_filename})
                </option>
              ))}
            </select>
          </div>

          {compareQuery.error ? <ErrorState message={(compareQuery.error as Error).message} /> : null}
          {compareQuery.data ? (
            <div className="rounded-md border bg-muted/30 p-3 text-xs space-y-2">
              <div className="flex flex-wrap gap-4">
                <span>
                  Row delta: <strong>{compareQuery.data.row_delta ?? "n/a"}</strong>
                </span>
                <span>
                  Size delta: <strong>{compareQuery.data.size_delta_bytes} B</strong>
                </span>
                <span>
                  Checksum:{" "}
                  <Badge tone={compareQuery.data.checksum_changed ? "warning" : "success"}>
                    {compareQuery.data.checksum_changed ? "Changed" : "Identical"}
                  </Badge>
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {compareQuery.data.added_columns.map((c) => (
                  <Badge key={`add-${c}`} tone="success">
                    + {c}
                  </Badge>
                ))}
                {compareQuery.data.removed_columns.map((c) => (
                  <Badge key={`rem-${c}`} tone="danger">
                    − {c}
                  </Badge>
                ))}
                {compareQuery.data.type_changes.map((t) => (
                  <Badge key={`typ-${t.column}`} tone="warning">
                    {t.column}: {t.from_type} → {t.to_type}
                  </Badge>
                ))}
              </div>
            </div>
          ) : null}
        </Card>
      ) : null}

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
              <th className="p-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody>
            {versions.map((v) => (
              <tr key={v.id} className="border-b last:border-0">
                <td className="p-3 font-semibold">
                  v{v.version_number}
                  {v.version_number === currentVersion ? (
                    <Badge tone="success" className="ml-2">
                      Active
                    </Badge>
                  ) : null}
                </td>
                <td className="p-3 text-xs">{v.original_filename}</td>
                <td className="p-3 text-xs">{v.row_count?.toLocaleString() ?? "—"}</td>
                <td className="p-3 text-xs">{formatBytes(v.file_size_bytes)}</td>
                <td className="p-3 text-xs font-mono">{v.checksum_sha256.slice(0, 12)}…</td>
                <td className="p-3 text-xs text-muted-foreground">{v.change_summary || "—"}</td>
                <td className="p-3 text-xs text-muted-foreground">{formatDate(v.created_at)}</td>
                <td className="p-3 text-right">
                  {v.version_number !== currentVersion ? (
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={`Restore version v${v.version_number}`}
                      onClick={() => setRestoreTarget(v)}
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Restore
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <ConfirmDialog
        open={Boolean(restoreTarget)}
        title={`Restore version v${restoreTarget?.version_number ?? ""}?`}
        description="Creates a new immutable active version copied from the selected historical snapshot."
        confirmLabel="Restore Version"
        loading={restoreMut.isPending}
        onCancel={() => setRestoreTarget(null)}
        onConfirm={() => restoreTarget && restoreMut.mutate(restoreTarget.id)}
      />
    </div>
  );
}
