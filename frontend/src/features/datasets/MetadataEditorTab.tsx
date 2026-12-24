import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { useToast } from "@/components/toastContext";
import { Badge, Button, Card, Input } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem } from "@/types/api";

export interface EditableColumn {
  id: string;
  name: string;
  inferred_type: string;
  nullable: boolean;
  description: string | null;
  classification?: string;
  is_pii_candidate: boolean;
  sample_values: string[];
}

export function MetadataEditorTab({
  dataset,
  columns,
}: {
  dataset: DatasetItem;
  columns: EditableColumn[];
}) {
  const qc = useQueryClient();
  const { notify } = useToast();

  const [name, setName] = useState(dataset.name);
  const [description, setDescription] = useState(dataset.description ?? "");
  const [classification, setClassification] = useState(dataset.classification);
  const [visibility, setVisibility] = useState(dataset.visibility);
  const [tagsText, setTagsText] = useState(dataset.tags.join(", "));
  const [colDrafts, setColDrafts] = useState<Record<string, { description: string; is_pii: boolean }>>(
    () =>
      Object.fromEntries(
        columns.map((c) => [c.id, { description: c.description ?? "", is_pii: c.is_pii_candidate }]),
      ),
  );

  const saveMeta = useMutation({
    mutationFn: () =>
      apiFetch(`/datasets/${dataset.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: name.trim(),
          description,
          classification,
          visibility,
          tags: tagsText
            .split(",")
            .map((t) => t.trim())
            .filter(Boolean),
        }),
      }),
    onSuccess: () => {
      notify("Dataset metadata saved.", "success");
      void qc.invalidateQueries({ queryKey: ["dataset", dataset.id] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const saveCol = useMutation({
    mutationFn: ({ colId, desc, isPii }: { colId: string; desc: string; isPii: boolean }) =>
      apiFetch(`/datasets/${dataset.id}/columns/${colId}`, {
        method: "PATCH",
        body: JSON.stringify({ description: desc, is_pii_candidate: isPii }),
      }),
    onSuccess: () => {
      notify("Column metadata updated.", "success");
      void qc.invalidateQueries({ queryKey: ["dataset-schema", dataset.id] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    saveMeta.mutate();
  };

  return (
    <div className="space-y-5">
      <Card className="p-5 space-y-4">
        <h2 className="text-sm font-semibold">Dataset Metadata &amp; Classification</h2>
        <form onSubmit={handleSubmit} className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="space-y-1">
            <label htmlFor="meta-name" className="text-xs font-medium">
              Dataset Name
            </label>
            <Input id="meta-name" value={name} onChange={(e) => setName(e.target.value)} required />
          </div>
          <div className="space-y-1">
            <label htmlFor="meta-tags" className="text-xs font-medium">
              Tags (comma separated)
            </label>
            <Input
              id="meta-tags"
              value={tagsText}
              onChange={(e) => setTagsText(e.target.value)}
              placeholder="finance, quarterly, verified"
            />
          </div>
          <div className="space-y-1 md:col-span-2">
            <label htmlFor="meta-desc" className="text-xs font-medium">
              Description
            </label>
            <Input
              id="meta-desc"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Explain source, grain, and business purpose..."
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="meta-class" className="text-xs font-medium">
              Classification
            </label>
            <select
              id="meta-class"
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
              value={classification}
              onChange={(e) => setClassification(e.target.value)}
            >
              {["public", "internal", "confidential", "restricted"].map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="meta-vis" className="text-xs font-medium">
              Visibility
            </label>
            <select
              id="meta-vis"
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
              value={visibility}
              onChange={(e) => setVisibility(e.target.value)}
            >
              {["organization", "private", "restricted"].map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
          </div>
          <div>
            <Button type="submit" size="sm" disabled={saveMeta.isPending}>
              <Save className="h-4 w-4" />
              {saveMeta.isPending ? "Saving..." : "Save Metadata"}
            </Button>
          </div>
        </form>
      </Card>

      {columns.length > 0 ? (
        <Card className="p-5 space-y-3 overflow-x-auto">
          <h2 className="text-sm font-semibold">Column Data Dictionary</h2>
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-2 pr-3">Column</th>
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3">Description</th>
                <th className="py-2 pr-3">PII Flag</th>
                <th className="py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {columns.map((c) => {
                const draft = colDrafts[c.id] ?? {
                  description: c.description ?? "",
                  is_pii: c.is_pii_candidate,
                };
                return (
                  <tr key={c.id} className="border-b last:border-0">
                    <td className="py-2 pr-3 font-mono font-medium whitespace-nowrap">{c.name}</td>
                    <td className="py-2 pr-3">
                      <Badge tone="info">{c.inferred_type}</Badge>
                    </td>
                    <td className="py-2 pr-3 min-w-[220px]">
                      <Input
                        aria-label={`Description for ${c.name}`}
                        className="h-8 text-xs"
                        value={draft.description}
                        onChange={(e) =>
                          setColDrafts((prev) => ({
                            ...prev,
                            [c.id]: { ...draft, description: e.target.value },
                          }))
                        }
                      />
                    </td>
                    <td className="py-2 pr-3">
                      <label className="inline-flex items-center gap-1.5 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={draft.is_pii}
                          onChange={(e) =>
                            setColDrafts((prev) => ({
                              ...prev,
                              [c.id]: { ...draft, is_pii: e.target.checked },
                            }))
                          }
                        />
                        <span>{draft.is_pii ? "PII" : "No"}</span>
                      </label>
                    </td>
                    <td className="py-2 text-right">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          saveCol.mutate({
                            colId: c.id,
                            desc: draft.description,
                            isPii: draft.is_pii,
                          })
                        }
                      >
                        Save
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      ) : null}
    </div>
  );
}
