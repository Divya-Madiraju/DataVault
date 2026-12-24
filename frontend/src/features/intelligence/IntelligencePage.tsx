import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Search, Sparkles } from "lucide-react";
import { Tabs } from "@/components/Tabs";
import { useToast } from "@/components/toastContext";
import { Badge, Button, Card, EmptyState, ErrorState, Input, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";
import { formatDate } from "@/utils/format";

interface AnomalyRow {
  row_index: number;
  score: number;
  top_driver_column: string;
  observed_value: number;
  explanation: string;
}

interface AnomalyResponse {
  method: string;
  total_rows: number;
  anomaly_count: number;
  anomaly_rate_pct: number;
  elapsed_ms: number;
  baseline_note?: string;
  anomalies: AnomalyRow[];
}

interface AnomalyHistoryItem {
  id: string;
  method: string;
  anomaly_count: number;
  total_rows: number;
  elapsed_ms?: number;
  created_at: string;
}

interface DriftHistoryItem {
  id: string;
  baseline_version_id: string;
  current_version_id: string;
  drift_detected: boolean;
  created_at: string;
}

interface VersionOption {
  id: string;
  version_number: number;
  original_filename: string;
}

export function IntelligencePage() {
  const { notify } = useToast();
  const [tab, setTab] = useState("anomalies");
  const [selectedId, setSelectedId] = useState("");
  const [method, setMethod] = useState<"isolation_forest" | "robust_zscore">("isolation_forest");
  const [baseVerId, setBaseVerId] = useState("");
  const [currVerId, setCurrVerId] = useState("");
  const [discoverQ, setDiscoverQ] = useState("Find csv datasets updated recently");
  const [askQ, setAskQ] = useState("Show total amount by region");

  const dsQuery = useQuery({
    queryKey: ["datasets-all"],
    queryFn: () => apiFetch<Paginated<DatasetItem>>("/datasets?page_size=50"),
  });

  const versionsQuery = useQuery({
    queryKey: ["dataset-versions", selectedId],
    queryFn: () => apiFetch<VersionOption[]>(`/datasets/${selectedId}/versions`),
    enabled: Boolean(selectedId) && tab === "drift",
  });

  const anomHistQuery = useQuery({
    queryKey: ["anomaly-history", selectedId],
    queryFn: () => apiFetch<AnomalyHistoryItem[]>(`/intelligence/datasets/${selectedId}/anomalies/history`),
    enabled: Boolean(selectedId) && tab === "anomalies",
  });

  const driftHistQuery = useQuery({
    queryKey: ["drift-history", selectedId],
    queryFn: () => apiFetch<DriftHistoryItem[]>(`/intelligence/datasets/${selectedId}/drift/history`),
    enabled: Boolean(selectedId) && tab === "drift",
  });

  const recQuery = useQuery({
    queryKey: ["ml-recommendations", selectedId],
    queryFn: () => apiFetch<Record<string, unknown>>(`/intelligence/datasets/${selectedId}/recommendations`),
    enabled: Boolean(selectedId) && tab === "recommendations",
  });

  const anomalyMut = useMutation({
    mutationFn: () =>
      apiFetch<AnomalyResponse>(`/intelligence/datasets/${selectedId}/anomalies`, {
        method: "POST",
        body: JSON.stringify({ method }),
      }),
    onSuccess: (res) => {
      notify(`Detected ${res.anomaly_count} anomaly row(s) (${res.method}).`, "success");
      void anomHistQuery.refetch();
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const driftMut = useMutation({
    mutationFn: () =>
      apiFetch<Record<string, unknown>>(`/intelligence/datasets/${selectedId}/drift`, {
        method: "POST",
        body: JSON.stringify({ baseline_version_id: baseVerId, current_version_id: currVerId }),
      }),
    onSuccess: () => {
      notify("Drift comparison completed.", "success");
      void driftHistQuery.refetch();
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const discoverMut = useMutation({
    mutationFn: () =>
      apiFetch<{ interpreted_filters: Record<string, unknown>; matches: DatasetItem[] }>(
        "/intelligence/discover",
        { method: "POST", body: JSON.stringify({ query: discoverQ }) },
      ),
  });

  const askMut = useMutation({
    mutationFn: () =>
      apiFetch<Record<string, unknown>>(`/intelligence/datasets/${selectedId}/ask`, {
        method: "POST",
        body: JSON.stringify({ query: askQ }),
      }),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">AI/ML Intelligence Workspace</h1>
        <p className="text-sm text-muted-foreground">
          Explainable Isolation Forest anomalies with robust Z-score baseline, KS/PSI drift detection, PII heuristics, and safe NL discovery/analytics.
        </p>
      </div>

      <Card className="p-4 flex flex-wrap items-center gap-3">
        <select
          aria-label="Select dataset"
          className="h-9 rounded-md border border-input bg-background px-3 text-sm min-w-[260px]"
          value={selectedId}
          onChange={(e) => {
            setSelectedId(e.target.value);
            setBaseVerId("");
            setCurrVerId("");
          }}
        >
          <option value="">Select dataset...</option>
          {(dsQuery.data?.items ?? []).map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
        <Badge tone="info">No arbitrary SQL or code execution</Badge>
      </Card>

      <Tabs
        items={[
          { id: "anomalies", label: "Anomaly Detection" },
          { id: "drift", label: "Data Drift" },
          { id: "recommendations", label: "Profiling & PII" },
          { id: "nl", label: "Natural Language" },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === "anomalies" ? (
        <div className="space-y-4">
          <Card className="p-4 flex flex-wrap items-center gap-3">
            <select
              aria-label="Detection method"
              className="h-9 rounded-md border border-input bg-background px-3 text-xs"
              value={method}
              onChange={(e) => setMethod(e.target.value as "isolation_forest" | "robust_zscore")}
            >
              <option value="isolation_forest">Isolation Forest (Multivariate)</option>
              <option value="robust_zscore">Robust Z-Score / MAD (Baseline)</option>
            </select>
            <Button
              size="sm"
              disabled={!selectedId || anomalyMut.isPending}
              onClick={() => anomalyMut.mutate()}
            >
              <Sparkles className="h-4 w-4" />
              {anomalyMut.isPending ? "Running..." : "Run Detection"}
            </Button>
          </Card>

          {anomalyMut.error ? <ErrorState message={(anomalyMut.error as Error).message} /> : null}
          {anomalyMut.data ? (
            <Card className="p-4 space-y-3">
              <div className="flex flex-wrap gap-3 text-xs">
                <span>Flagged: <strong>{anomalyMut.data.anomaly_count}</strong> / {anomalyMut.data.total_rows}</span>
                <span>Rate: <strong>{anomalyMut.data.anomaly_rate_pct}%</strong></span>
                <span>Runtime: <strong>{anomalyMut.data.elapsed_ms} ms</strong></span>
              </div>
              {anomalyMut.data.baseline_note ? (
                <p className="text-xs text-muted-foreground">{anomalyMut.data.baseline_note}</p>
              ) : null}
              {anomalyMut.data.anomalies.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b text-left text-muted-foreground">
                        <th className="py-2 pr-3">Row</th>
                        <th className="py-2 pr-3">Score</th>
                        <th className="py-2 pr-3">Top Driver</th>
                        <th className="py-2 pr-3">Observed</th>
                        <th className="py-2">Explanation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {anomalyMut.data.anomalies.slice(0, 20).map((a) => (
                        <tr key={a.row_index} className="border-b last:border-0">
                          <td className="py-2 pr-3 font-mono">{a.row_index}</td>
                          <td className="py-2 pr-3 font-mono">{a.score}</td>
                          <td className="py-2 pr-3 font-mono">{a.top_driver_column}</td>
                          <td className="py-2 pr-3">{a.observed_value}</td>
                          <td className="py-2 text-muted-foreground">{a.explanation}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}
            </Card>
          ) : null}

          {selectedId && anomHistQuery.data?.length ? (
            <Card className="p-4 space-y-2 text-xs">
              <h2 className="text-sm font-semibold">Previous Runs</h2>
              {anomHistQuery.data.map((h) => (
                <div key={h.id} className="flex flex-wrap justify-between border-b py-1.5 last:border-0">
                  <span>{h.method} • {h.anomaly_count}/{h.total_rows} flagged</span>
                  <span className="text-muted-foreground">{formatDate(h.created_at)}</span>
                </div>
              ))}
            </Card>
          ) : null}
        </div>
      ) : null}

      {tab === "drift" ? (
        <div className="space-y-4">
          <Card className="p-4 flex flex-wrap items-center gap-2 text-xs">
            <select
              aria-label="Baseline version"
              className="h-9 rounded-md border border-input bg-background px-2.5"
              value={baseVerId}
              onChange={(e) => setBaseVerId(e.target.value)}
            >
              <option value="">Baseline version...</option>
              {(versionsQuery.data ?? []).map((v) => (
                <option key={v.id} value={v.id}>
                  v{v.version_number} ({v.original_filename})
                </option>
              ))}
            </select>
            <span>→</span>
            <select
              aria-label="Current version"
              className="h-9 rounded-md border border-input bg-background px-2.5"
              value={currVerId}
              onChange={(e) => setCurrVerId(e.target.value)}
            >
              <option value="">Current version...</option>
              {(versionsQuery.data ?? []).map((v) => (
                <option key={v.id} value={v.id}>
                  v{v.version_number} ({v.original_filename})
                </option>
              ))}
            </select>
            <Button
              size="sm"
              disabled={!selectedId || !baseVerId || !currVerId || driftMut.isPending}
              onClick={() => driftMut.mutate()}
            >
              Compare Drift (KS / PSI / JS)
            </Button>
          </Card>

          {driftMut.error ? <ErrorState message={(driftMut.error as Error).message} /> : null}
          {driftMut.data ? (
            <Card className="p-4 text-xs font-mono overflow-x-auto">
              <pre>{JSON.stringify(driftMut.data, null, 2)}</pre>
            </Card>
          ) : null}
          {selectedId && driftHistQuery.data?.length ? (
            <Card className="p-4 space-y-2 text-xs">
              <h2 className="text-sm font-semibold">Drift History</h2>
              {driftHistQuery.data.map((d) => (
                <div key={d.id} className="flex justify-between border-b py-1.5 last:border-0">
                  <Badge tone={d.drift_detected ? "danger" : "success"}>
                    {d.drift_detected ? "Drift Detected" : "Stable"}
                  </Badge>
                  <span className="text-muted-foreground">{formatDate(d.created_at)}</span>
                </div>
              ))}
            </Card>
          ) : null}
        </div>
      ) : null}

      {tab === "recommendations" ? (
        !selectedId ? (
          <EmptyState
            title="Select a dataset"
            description="Choose a dataset above to inspect PII candidate heuristics and suggested quality rules."
          />
        ) : recQuery.isLoading ? (
          <LoadingState />
        ) : recQuery.data ? (
          <Card className="p-4 text-xs font-mono overflow-x-auto">
            <pre>{JSON.stringify(recQuery.data, null, 2)}</pre>
          </Card>
        ) : null
      ) : null}

      {tab === "nl" ? (
        <div className="space-y-4">
          <Card className="p-4 space-y-3">
            <h2 className="text-sm font-semibold">Natural Language Dataset Discovery</h2>
            <div className="flex flex-wrap gap-2">
              <Input
                className="flex-1 min-w-[240px]"
                aria-label="Natural language catalog search"
                value={discoverQ}
                onChange={(e) => setDiscoverQ(e.target.value)}
              />
              <Button size="sm" onClick={() => discoverMut.mutate()} disabled={discoverMut.isPending}>
                <Search className="h-4 w-4" />
                Discover
              </Button>
            </div>
            {discoverMut.data ? (
              <div className="space-y-2 text-xs">
                <div className="text-muted-foreground font-mono">
                  Filters: {JSON.stringify(discoverMut.data.interpreted_filters)}
                </div>
                {discoverMut.data.matches.map((m) => (
                  <div key={m.id} className="rounded border p-2 flex justify-between">
                    <Link to={`/datasets/${m.id}`} className="text-primary hover:underline font-medium">
                      {m.name}
                    </Link>
                    <Badge>{m.file_format.toUpperCase()}</Badge>
                  </div>
                ))}
              </div>
            ) : null}
          </Card>

          <Card className="p-4 space-y-3">
            <h2 className="text-sm font-semibold">Safe Natural Language Analytics</h2>
            <div className="flex flex-wrap gap-2">
              <Input
                className="flex-1 min-w-[240px]"
                aria-label="Natural language analytics query"
                value={askQ}
                onChange={(e) => setAskQ(e.target.value)}
              />
              <Button
                size="sm"
                variant="outline"
                disabled={!selectedId || askMut.isPending}
                onClick={() => askMut.mutate()}
              >
                Ask Dataset
              </Button>
            </div>
            {askMut.data ? (
              <pre className="rounded bg-muted/40 p-3 text-xs font-mono overflow-x-auto">
                {JSON.stringify(askMut.data, null, 2)}
              </pre>
            ) : null}
          </Card>
        </div>
      ) : null}
    </div>
  );
}
