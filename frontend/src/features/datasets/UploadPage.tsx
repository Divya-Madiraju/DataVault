import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { UploadCloud } from "lucide-react";
import { Button, Card, ErrorState, Input } from "@/components/ui";
import { ApiError, apiFetch } from "@/services/api";
import type { DatasetItem } from "@/types/api";

export function UploadPage() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [tags, setTags] = useState("");
  const [classification, setClassification] = useState("internal");
  const [isSynthetic, setIsSynthetic] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a file to upload.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const ds = await apiFetch<DatasetItem>("/datasets", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          description: description.trim() || null,
          classification,
          is_synthetic: isSynthetic,
          tags: tags
            .split(",")
            .map((t) => t.trim())
            .filter(Boolean),
        }),
      });
      const form = new FormData();
      form.append("file", file);
      form.append("change_summary", "Initial upload");
      await apiFetch(`/datasets/${ds.id}/upload`, { method: "POST", body: form });
      navigate(`/datasets/${ds.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Upload Dataset</h1>
        <p className="text-sm text-muted-foreground">
          Supported: CSV, JSON, JSONL, XLSX, Parquet, TXT, and safe ZIP archives. Files are checked
          for magic-byte integrity, path traversal, bomb limits, and tenant quota.
        </p>
      </div>

      {error ? <ErrorState message={error} /> : null}

      <Card className="p-6">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="text-xs font-medium" htmlFor="ds-name">
              Dataset name
            </label>
            <Input
              id="ds-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Customer Transactions 2026"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium" htmlFor="ds-desc">
              Description
            </label>
            <Input
              id="ds-desc"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional summary of contents and source"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium" htmlFor="ds-tags">
                Tags (comma-separated)
              </label>
              <Input
                id="ds-tags"
                value={tags}
                onChange={(e) => setTags(e.target.value)}
                placeholder="finance, quarterly, raw"
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium" htmlFor="ds-class">
                Classification
              </label>
              <select
                id="ds-class"
                className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                value={classification}
                onChange={(e) => setClassification(e.target.value)}
              >
                <option value="public">Public</option>
                <option value="internal">Internal</option>
                <option value="confidential">Confidential</option>
                <option value="restricted">Restricted</option>
              </select>
            </div>
          </div>

          <label className="flex items-center gap-2 text-xs">
            <input
              type="checkbox"
              checked={isSynthetic}
              onChange={(e) => setIsSynthetic(e.target.checked)}
            />
            Label as synthetic demonstration dataset (contains no real customer/patient data)
          </label>

          <label className="flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center cursor-pointer hover:bg-accent/50 transition">
            <UploadCloud className="h-8 w-8 text-muted-foreground mb-2" />
            <span className="text-sm font-medium">
              {file ? `${file.name} (${(file.size / 1024).toFixed(1)} KB)` : "Choose dataset file"}
            </span>
            <span className="text-xs text-muted-foreground mt-1">Max 100 MB per upload</span>
            <input
              type="file"
              className="hidden"
              accept=".csv,.tsv,.json,.jsonl,.ndjson,.xlsx,.parquet,.txt,.zip"
              onChange={(e) => {
                const picked = e.target.files?.[0] ?? null;
                setFile(picked);
                if (picked && !name) {
                  setName(picked.name.replace(/\.[^.]+$/, ""));
                }
              }}
            />
          </label>

          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => navigate("/datasets")}>
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Uploading & inspecting..." : "Upload dataset"}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
