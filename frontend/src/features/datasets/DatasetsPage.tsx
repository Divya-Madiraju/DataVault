import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Archive, Search, Star, Trash2, Upload } from "lucide-react";
import { Badge, Button, Card, EmptyState, ErrorState, Input, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";
import { formatBytes, formatDate } from "@/utils/format";

export function DatasetsPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [format, setFormat] = useState("");
  const [page, setPage] = useState(1);

  const params = new URLSearchParams({ page: String(page), page_size: "20" });
  if (search.trim()) params.set("search", search.trim());
  if (format) params.set("file_format", format);

  const query = useQuery({
    queryKey: ["datasets", search, format, page],
    queryFn: () => apiFetch<Paginated<DatasetItem>>(`/datasets?${params.toString()}`),
  });

  const favMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/datasets/${id}/favorite`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["datasets"] }),
  });
  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/datasets/${id}`, { method: "DELETE" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["datasets"] }),
  });
  const archMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/datasets/${id}/archive`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["datasets"] }),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Datasets</h1>
          <p className="text-sm text-muted-foreground">
            Browse, filter, organize, and govern all authorized datasets in your tenant.
          </p>
        </div>
        <Link to="/upload">
          <Button>
            <Upload className="h-4 w-4" />
            Upload dataset
          </Button>
        </Link>
      </div>

      <Card className="p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-2.5" />
          <Input
            className="pl-9"
            placeholder="Search datasets by name or description..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <select
          className="h-9 rounded-md border border-input bg-background px-3 text-sm"
          value={format}
          onChange={(e) => {
            setFormat(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All formats</option>
          {["csv", "json", "jsonl", "xlsx", "parquet", "txt", "zip"].map((f) => (
            <option key={f} value={f}>
              {f.toUpperCase()}
            </option>
          ))}
        </select>
      </Card>

      {query.isLoading ? (
        <LoadingState />
      ) : query.error ? (
        <ErrorState message={(query.error as Error).message} />
      ) : !query.data?.items.length ? (
        <EmptyState
          title="No matching datasets"
          description="Try clearing filters or upload a new dataset."
          action={
            <Link to="/upload">
              <Button size="sm">Upload Dataset</Button>
            </Link>
          }
        />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-xs text-muted-foreground bg-muted/40">
                <th className="p-3">Dataset</th>
                <th className="p-3">Format</th>
                <th className="p-3">Version</th>
                <th className="p-3">Rows</th>
                <th className="p-3">Size</th>
                <th className="p-3">Quality</th>
                <th className="p-3">Classification</th>
                <th className="p-3">Updated</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {query.data.items.map((ds) => (
                <tr key={ds.id} className="border-b last:border-0 hover:bg-muted/20">
                  <td className="p-3">
                    <Link to={`/datasets/${ds.id}`} className="font-medium text-primary hover:underline">
                      {ds.name}
                    </Link>
                    {ds.is_synthetic ? (
                      <Badge tone="warning" className="ml-2">
                        Synthetic
                      </Badge>
                    ) : null}
                    <div className="text-xs text-muted-foreground truncate max-w-xs">
                      {ds.description || "No description"}
                    </div>
                  </td>
                  <td className="p-3 uppercase text-xs font-mono">{ds.file_format}</td>
                  <td className="p-3 text-xs">v{ds.current_version}</td>
                  <td className="p-3">{ds.row_count?.toLocaleString() ?? "—"}</td>
                  <td className="p-3">{formatBytes(ds.file_size_bytes)}</td>
                  <td className="p-3">
                    {ds.quality_score !== null && ds.quality_score !== undefined
                      ? `${ds.quality_score.toFixed(1)}%`
                      : "—"}
                  </td>
                  <td className="p-3">
                    <Badge tone="info">{ds.classification}</Badge>
                  </td>
                  <td className="p-3 text-xs text-muted-foreground">{formatDate(ds.updated_at)}</td>
                  <td className="p-3">
                    <div className="flex justify-end gap-1">
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label="Favorite"
                        onClick={() => favMut.mutate(ds.id)}
                      >
                        <Star
                          className={`h-4 w-4 ${ds.is_favorite ? "fill-amber-400 text-amber-400" : ""}`}
                        />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label="Archive"
                        onClick={() => archMut.mutate(ds.id)}
                      >
                        <Archive className="h-4 w-4" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label="Delete"
                        onClick={() => {
                          if (window.confirm(`Move '${ds.name}' to trash?`)) {
                            delMut.mutate(ds.id);
                          }
                        }}
                      >
                        <Trash2 className="h-4 w-4 text-destructive" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="flex items-center justify-between px-4 py-3 border-t text-xs text-muted-foreground">
            <span>
              Page {query.data.page} of {Math.max(1, query.data.pages)} ({query.data.total} total)
            </span>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= query.data.pages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
