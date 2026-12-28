import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Archive,
  Copy,
  FolderPlus,
  RotateCcw,
  Search,
  Star,
  Trash2,
  Upload,
} from "lucide-react";
import { ConfirmDialog, Modal } from "@/components/Modal";
import { Pagination } from "@/components/Pagination";
import { useToast } from "@/components/toastContext";
import { Badge, Button, Card, EmptyState, ErrorState, Input, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";
import { formatBytes, formatDate } from "@/utils/format";

interface FolderItem {
  id: string;
  name: string;
  description: string | null;
  parent_id: string | null;
}

export function DatasetsPage() {
  const qc = useQueryClient();
  const { notify } = useToast();

  const [search, setSearch] = useState("");
  const [format, setFormat] = useState("");
  const [classification, setClassification] = useState("");
  const [folderId, setFolderId] = useState("");
  const [viewMode, setViewMode] = useState<"active" | "archived" | "trash" | "favorites">("active");
  const [sortBy, setSortBy] = useState("updated_at");
  const [page, setPage] = useState(1);

  const [deleteTarget, setDeleteTarget] = useState<DatasetItem | null>(null);
  const [dupTarget, setDupTarget] = useState<DatasetItem | null>(null);
  const [dupName, setDupName] = useState("");
  const [folderOpen, setFolderOpen] = useState(false);
  const [newFolderName, setNewFolderName] = useState("");
  const [editingFolderId, setEditingFolderId] = useState<string | null>(null);
  const [editingFolderName, setEditingFolderName] = useState("");

  const params = new URLSearchParams({ page: String(page), page_size: "15", sort_by: sortBy });
  if (search.trim()) params.set("search", search.trim());
  if (format) params.set("file_format", format);
  if (classification) params.set("classification", classification);
  if (folderId) params.set("folder_id", folderId);
  if (viewMode === "archived") params.set("only_archived", "true");
  if (viewMode === "trash") params.set("only_deleted", "true");
  if (viewMode === "favorites") params.set("favorites_only", "true");

  const query = useQuery({
    queryKey: ["datasets", search, format, classification, folderId, viewMode, sortBy, page],
    queryFn: () => apiFetch<Paginated<DatasetItem>>(`/datasets?${params.toString()}`),
  });

  const foldersQuery = useQuery({
    queryKey: ["folders"],
    queryFn: () => apiFetch<FolderItem[]>("/datasets/folders"),
  });

  const refresh = () => void qc.invalidateQueries({ queryKey: ["datasets"] });

  const favMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/datasets/${id}/favorite`, { method: "POST" }),
    onSuccess: refresh,
  });
  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/datasets/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setDeleteTarget(null);
      notify("Dataset moved to trash.", "info");
      refresh();
    },
  });
  const archMut = useMutation({
    mutationFn: ({ id, archived }: { id: string; archived: boolean }) =>
      apiFetch(`/datasets/${id}/${archived ? "unarchive" : "archive"}`, { method: "POST" }),
    onSuccess: () => {
      notify("Dataset archive status updated.", "success");
      refresh();
    },
  });
  const restoreMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/datasets/${id}/restore`, { method: "POST" }),
    onSuccess: () => {
      notify("Dataset restored to active workspace.", "success");
      refresh();
    },
  });
  const dupMut = useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) =>
      apiFetch(`/datasets/${id}/duplicate?new_name=${encodeURIComponent(name)}`, {
        method: "POST",
      }),
    onSuccess: () => {
      setDupTarget(null);
      setDupName("");
      notify("Dataset duplicated.", "success");
      refresh();
    },
  });
  const folderMut = useMutation({
    mutationFn: (name: string) =>
      apiFetch<FolderItem>("/datasets/folders", {
        method: "POST",
        body: JSON.stringify({ name }),
      }),
    onSuccess: () => {
      setNewFolderName("");
      notify("Folder created.", "success");
      void qc.invalidateQueries({ queryKey: ["folders"] });
    },
  });
  const renameFolderMut = useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) =>
      apiFetch<FolderItem>(`/datasets/folders/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ name }),
      }),
    onSuccess: () => {
      setEditingFolderId(null);
      notify("Folder renamed.", "success");
      void qc.invalidateQueries({ queryKey: ["folders"] });
    },
  });
  const deleteFolderMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/datasets/folders/${id}`, { method: "DELETE" }),
    onSuccess: (_, id) => {
      if (folderId === id) setFolderId("");
      notify("Folder deleted; datasets moved to root.", "info");
      void qc.invalidateQueries({ queryKey: ["folders"] });
      refresh();
    },
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Datasets</h1>
          <p className="text-sm text-muted-foreground">
            Browse, filter, organize into folders, duplicate, archive, and govern tenant datasets.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => setFolderOpen(true)}>
            <FolderPlus className="h-4 w-4" />
            Manage Folders
          </Button>
          <Link to="/upload">
            <Button size="sm">
              <Upload className="h-4 w-4" />
              Upload dataset
            </Button>
          </Link>
        </div>
      </div>

      <Card className="p-4 space-y-3">
        <div className="flex flex-wrap gap-2">
          {(["active", "favorites", "archived", "trash"] as const).map((m) => (
            <Button
              key={m}
              size="sm"
              variant={viewMode === m ? "primary" : "ghost"}
              onClick={() => {
                setViewMode(m);
                setPage(1);
              }}
            >
              {m[0].toUpperCase() + m.slice(1)}
            </Button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[200px]">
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
            aria-label="Filter by folder"
            className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
            value={folderId}
            onChange={(e) => {
              setFolderId(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All folders</option>
            {(foldersQuery.data ?? []).map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter by format"
            className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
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
          <select
            aria-label="Filter by classification"
            className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
            value={classification}
            onChange={(e) => {
              setClassification(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All classifications</option>
            {["public", "internal", "confidential", "restricted"].map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            aria-label="Sort datasets"
            className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
          >
            <option value="updated_at">Recently updated</option>
            <option value="name">Name</option>
            <option value="file_size_bytes">Size</option>
            <option value="row_count">Row count</option>
            <option value="quality_score">Quality score</option>
          </select>
        </div>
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
        <div className="space-y-2">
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
                      <Link
                        to={`/datasets/${ds.id}`}
                        className="font-medium text-primary hover:underline"
                      >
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
                    <td className="p-3 text-xs text-muted-foreground">
                      {formatDate(ds.updated_at)}
                    </td>
                    <td className="p-3">
                      <div className="flex justify-end gap-1">
                        {viewMode === "trash" ? (
                          <Button
                            variant="outline"
                            size="sm"
                            aria-label={`Restore ${ds.name}`}
                            onClick={() => restoreMut.mutate(ds.id)}
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                            Restore
                          </Button>
                        ) : (
                          <>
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
                              aria-label={`Duplicate ${ds.name}`}
                              onClick={() => {
                                setDupTarget(ds);
                                setDupName(`${ds.name} (Copy)`);
                              }}
                            >
                              <Copy className="h-4 w-4" />
                            </Button>
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={ds.is_archived ? "Unarchive" : "Archive"}
                              onClick={() =>
                                archMut.mutate({ id: ds.id, archived: ds.is_archived })
                              }
                            >
                              <Archive className="h-4 w-4" />
                            </Button>
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={`Delete ${ds.name}`}
                              onClick={() => setDeleteTarget(ds)}
                            >
                              <Trash2 className="h-4 w-4 text-destructive" />
                            </Button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Pagination
            page={page}
            pageSize={15}
            total={query.data.total}
            onPageChange={setPage}
          />
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Move dataset to trash?"
        description={`"${deleteTarget?.name ?? ""}" will be soft-deleted and can be restored from the Trash tab.`}
        confirmLabel="Move to Trash"
        destructive
        loading={delMut.isPending}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => deleteTarget && delMut.mutate(deleteTarget.id)}
      />

      <Modal
        open={Boolean(dupTarget)}
        title="Duplicate dataset"
        description="Create an independent copy of the dataset metadata and active file version."
        onClose={() => setDupTarget(null)}
      >
        <Input
          value={dupName}
          onChange={(e) => setDupName(e.target.value)}
          placeholder="New dataset name"
          aria-label="Duplicate dataset name"
        />
        <div className="flex justify-end gap-2">
          <Button variant="outline" size="sm" onClick={() => setDupTarget(null)}>
            Cancel
          </Button>
          <Button
            size="sm"
            disabled={!dupName.trim() || dupMut.isPending}
            onClick={() => dupTarget && dupMut.mutate({ id: dupTarget.id, name: dupName.trim() })}
          >
            Duplicate
          </Button>
        </div>
      </Modal>

      <Modal
        open={folderOpen}
        title="Manage Folders"
        description="Create, rename, or safely remove folders without deleting datasets."
        onClose={() => {
          setFolderOpen(false);
          setEditingFolderId(null);
        }}
      >
        <div className="space-y-4">
          <div className="flex gap-2">
            <Input
              value={newFolderName}
              onChange={(e) => setNewFolderName(e.target.value)}
              placeholder="e.g. Finance, IoT Telemetry"
              aria-label="Folder name"
            />
            <Button
              size="sm"
              disabled={!newFolderName.trim() || folderMut.isPending}
              onClick={() => folderMut.mutate(newFolderName.trim())}
            >
              Create
            </Button>
          </div>

          {(foldersQuery.data ?? []).length > 0 ? (
            <div className="max-h-56 overflow-y-auto divide-y rounded-md border">
              {(foldersQuery.data ?? []).map((f) => (
                <div key={f.id} className="flex items-center justify-between gap-2 p-2.5 text-xs">
                  {editingFolderId === f.id ? (
                    <div className="flex flex-1 gap-1.5">
                      <Input
                        className="h-7 text-xs"
                        aria-label={`Rename ${f.name}`}
                        value={editingFolderName}
                        onChange={(e) => setEditingFolderName(e.target.value)}
                      />
                      <Button
                        size="sm"
                        disabled={!editingFolderName.trim() || renameFolderMut.isPending}
                        onClick={() =>
                          renameFolderMut.mutate({ id: f.id, name: editingFolderName.trim() })
                        }
                      >
                        Save
                      </Button>
                    </div>
                  ) : (
                    <>
                      <span className="font-medium">{f.name}</span>
                      <div className="flex gap-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => {
                            setEditingFolderId(f.id);
                            setEditingFolderName(f.name);
                          }}
                        >
                          Rename
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Delete folder ${f.name}`}
                          onClick={() => deleteFolderMut.mutate(f.id)}
                        >
                          <Trash2 className="h-3.5 w-3.5 text-destructive" />
                        </Button>
                      </div>
                    </>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">No folders created yet.</p>
          )}
        </div>
      </Modal>
    </div>
  );
}
