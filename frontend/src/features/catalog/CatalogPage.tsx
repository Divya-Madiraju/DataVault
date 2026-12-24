import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { BookOpen, Search, Tag } from "lucide-react";
import { Tabs } from "@/components/Tabs";
import { Badge, Card, EmptyState, Input, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";
import { formatBytes } from "@/utils/format";

interface TagItem {
  id: string;
  name: string;
  color: string;
}

interface DictionaryEntry {
  column_id: string;
  dataset_id: string;
  dataset_name: string;
  name: string;
  inferred_type: string;
  nullable: boolean;
  description: string | null;
  classification: string;
  is_pii_candidate: boolean;
}

export function CatalogPage() {
  const [tab, setTab] = useState("discover");
  const [q, setQ] = useState("");
  const [mode, setMode] = useState("all");
  const [fileFormat, setFileFormat] = useState("");
  const [classification, setClassification] = useState("");
  const [selectedTag, setSelectedTag] = useState("");
  const [minQuality, setMinQuality] = useState("");
  const [dictQ, setDictQ] = useState("");

  const tagsQuery = useQuery({
    queryKey: ["catalog-tags"],
    queryFn: () => apiFetch<TagItem[]>("/catalog/tags"),
  });

  const searchParams = new URLSearchParams({ mode, page_size: "30" });
  if (q.trim()) searchParams.set("q", q.trim());
  if (fileFormat) searchParams.set("file_format", fileFormat);
  if (classification) searchParams.set("classification", classification);
  if (selectedTag) searchParams.set("tag", selectedTag);
  if (minQuality) searchParams.set("min_quality", minQuality);

  const query = useQuery({
    queryKey: ["catalog", q, mode, fileFormat, classification, selectedTag, minQuality],
    queryFn: () => apiFetch<Paginated<DatasetItem>>(`/catalog/search?${searchParams.toString()}`),
    enabled: tab === "discover",
  });

  const dictQuery = useQuery({
    queryKey: ["catalog-dictionary", dictQ],
    queryFn: () =>
      apiFetch<DictionaryEntry[]>(`/catalog/dictionary?q=${encodeURIComponent(dictQ.trim())}`),
    enabled: tab === "dictionary",
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Data Catalog</h1>
        <p className="text-sm text-muted-foreground">
          Discover datasets by metadata, tags, quality threshold, or search the global column data dictionary.
        </p>
      </div>

      <Tabs
        items={[
          { id: "discover", label: "Dataset Discovery" },
          { id: "dictionary", label: "Data Dictionary" },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === "discover" ? (
        <div className="space-y-4">
          <Card className="p-4 space-y-3">
            <div className="flex flex-wrap gap-2">
              <div className="relative flex-1 min-w-[220px]">
                <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-2.5" />
                <Input
                  className="pl-9"
                  placeholder="Search datasets or column names..."
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                />
              </div>
              <select
                aria-label="Discovery mode"
                className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
                value={mode}
                onChange={(e) => setMode(e.target.value)}
              >
                <option value="all">All</option>
                <option value="recent">Recently Accessed</option>
                <option value="popular">Most Popular</option>
                <option value="favorites">Favorites</option>
              </select>
              <select
                aria-label="Catalog format filter"
                className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
                value={fileFormat}
                onChange={(e) => setFileFormat(e.target.value)}
              >
                <option value="">All formats</option>
                {["csv", "json", "jsonl", "xlsx", "parquet", "txt", "zip"].map((f) => (
                  <option key={f} value={f}>
                    {f.toUpperCase()}
                  </option>
                ))}
              </select>
              <select
                aria-label="Catalog classification filter"
                className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
                value={classification}
                onChange={(e) => setClassification(e.target.value)}
              >
                <option value="">All classifications</option>
                {["public", "internal", "confidential", "restricted"].map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <Input
                type="number"
                min={0}
                max={100}
                aria-label="Minimum quality score"
                placeholder="Min quality %"
                className="w-32 text-xs"
                value={minQuality}
                onChange={(e) => setMinQuality(e.target.value)}
              />
            </div>

            {tagsQuery.data?.length ? (
              <div className="flex flex-wrap items-center gap-1.5 text-xs">
                <Tag className="h-3.5 w-3.5 text-muted-foreground" />
                <button
                  type="button"
                  onClick={() => setSelectedTag("")}
                  className={`rounded-full px-2.5 py-0.5 border ${!selectedTag ? "bg-primary text-primary-foreground" : "bg-background"}`}
                >
                  All tags
                </button>
                {tagsQuery.data.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSelectedTag(selectedTag === t.name ? "" : t.name)}
                    className={`rounded-full px-2.5 py-0.5 border ${selectedTag === t.name ? "bg-primary text-primary-foreground" : "bg-background hover:bg-accent"}`}
                  >
                    {t.name}
                  </button>
                ))}
              </div>
            ) : null}
          </Card>

          {query.isLoading ? (
            <LoadingState />
          ) : !query.data?.items.length ? (
            <EmptyState
              title="No catalog matches"
              description="Upload datasets or adjust your metadata filters."
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {query.data.items.map((ds) => (
                <Card key={ds.id} className="p-4 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <Link
                      to={`/datasets/${ds.id}`}
                      className="font-semibold text-primary hover:underline"
                    >
                      {ds.name}
                    </Link>
                    <Badge tone="info">{ds.file_format.toUpperCase()}</Badge>
                  </div>
                  <p className="text-xs text-muted-foreground line-clamp-2">
                    {ds.description || "No description"}
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {ds.is_synthetic ? <Badge tone="warning">Synthetic</Badge> : null}
                    <Badge>{ds.classification}</Badge>
                    {ds.tags.map((t) => (
                      <Badge key={t} tone="success">
                        {t}
                      </Badge>
                    ))}
                  </div>
                  <div className="text-[11px] text-muted-foreground pt-1 flex justify-between">
                    <span>{ds.row_count?.toLocaleString() ?? "—"} rows</span>
                    <span>
                      {ds.quality_score !== null && ds.quality_score !== undefined
                        ? `Quality ${ds.quality_score.toFixed(1)}% • `
                        : ""}
                      {formatBytes(ds.file_size_bytes)}
                    </span>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <Card className="p-4 flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search column names or descriptions across all datasets..."
              aria-label="Search data dictionary"
              value={dictQ}
              onChange={(e) => setDictQ(e.target.value)}
            />
          </Card>
          {dictQuery.isLoading ? (
            <LoadingState />
          ) : !dictQuery.data?.length ? (
            <EmptyState
              title="No matching columns"
              description="Upload datasets with schemas or adjust your search term."
            />
          ) : (
            <Card className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b bg-muted/40 text-left text-muted-foreground">
                    <th className="p-3">Column</th>
                    <th className="p-3">Dataset</th>
                    <th className="p-3">Type</th>
                    <th className="p-3">PII</th>
                    <th className="p-3">Description</th>
                  </tr>
                </thead>
                <tbody>
                  {dictQuery.data.map((col) => (
                    <tr key={col.column_id} className="border-b last:border-0">
                      <td className="p-3 font-mono font-medium">{col.name}</td>
                      <td className="p-3">
                        <Link
                          to={`/datasets/${col.dataset_id}`}
                          className="text-primary hover:underline"
                        >
                          {col.dataset_name}
                        </Link>
                      </td>
                      <td className="p-3">
                        <Badge tone="info">{col.inferred_type}</Badge>
                      </td>
                      <td className="p-3">
                        {col.is_pii_candidate ? <Badge tone="warning">Candidate</Badge> : "—"}
                      </td>
                      <td className="p-3 text-muted-foreground">{col.description || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
