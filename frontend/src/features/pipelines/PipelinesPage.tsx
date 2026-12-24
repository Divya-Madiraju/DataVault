import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Play, Plus, Trash2, XCircle } from "lucide-react";
import { Tabs } from "@/components/Tabs";
import { useToast } from "@/components/toastContext";
import { Badge, Button, Card, EmptyState, ErrorState, Input, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";
import { formatDate } from "@/utils/format";

interface PipelineStepItem {
  step_order: number;
  name: string;
  operation: string;
  config: Record<string, unknown>;
}

interface PipelineItem {
  id: string;
  name: string;
  description: string | null;
  pipeline_type: string;
  source_dataset_id: string | null;
  target_dataset_id: string | null;
  is_active: boolean;
  steps: PipelineStepItem[];
  created_at: string;
}

interface PipelineLogItem {
  id: string;
  level: string;
  step_name: string | null;
  message: string;
  created_at: string;
}

interface PipelineRunItem {
  id: string;
  pipeline_id: string;
  status: string;
  rows_input: number;
  rows_output: number;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  logs: PipelineLogItem[];
}

interface ScheduledJobItem {
  id: string;
  pipeline_id: string | null;
  name: string;
  job_type: string;
  cron_expression: string;
  timezone: string;
  is_enabled: boolean;
  last_run_at: string | null;
  last_status: string | null;
}

const OPERATIONS = [
  "deduplicate",
  "sort",
  "drop_nulls",
  "fill_nulls",
  "select_columns",
  "rename_columns",
  "filter",
  "group_aggregate",
  "normalize_numeric",
];

export function PipelinesPage() {
  const qc = useQueryClient();
  const { notify } = useToast();
  const [tab, setTab] = useState("pipelines");
  const [selectedPipeId, setSelectedPipeId] = useState("");

  // Create pipeline state
  const [name, setName] = useState("");
  const [sourceId, setSourceId] = useState("");
  const [targetId, setTargetId] = useState("");
  const [steps, setSteps] = useState<PipelineStepItem[]>([
    { step_order: 1, name: "dedup_step", operation: "deduplicate", config: {} },
  ]);

  // Scheduled job state
  const [jobName, setJobName] = useState("");
  const [jobPipeId, setJobPipeId] = useState("");
  const [cron, setCron] = useState("0 2 * * *");

  const dsQuery = useQuery({
    queryKey: ["datasets-all"],
    queryFn: () => apiFetch<Paginated<DatasetItem>>("/datasets?page_size=50"),
  });

  const pipesQuery = useQuery({
    queryKey: ["pipelines"],
    queryFn: () => apiFetch<PipelineItem[]>("/pipelines"),
  });

  const runsQuery = useQuery({
    queryKey: ["pipeline-runs", selectedPipeId],
    queryFn: () => apiFetch<PipelineRunItem[]>(`/pipelines/${selectedPipeId}/runs`),
    enabled: Boolean(selectedPipeId),
  });

  const jobsQuery = useQuery({
    queryKey: ["scheduled-jobs"],
    queryFn: () => apiFetch<ScheduledJobItem[]>("/scheduled-jobs"),
    enabled: tab === "schedules",
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch<PipelineItem>("/pipelines", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          pipeline_type: "transform",
          source_dataset_id: sourceId || null,
          target_dataset_id: targetId || null,
          steps: steps.map((s, idx) => ({ ...s, step_order: idx + 1 })),
        }),
      }),
    onSuccess: (p) => {
      setName("");
      setSelectedPipeId(p.id);
      notify("Pipeline created.", "success");
      void qc.invalidateQueries({ queryKey: ["pipelines"] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const runMut = useMutation({
    mutationFn: (pid: string) => apiFetch<PipelineRunItem>(`/pipelines/${pid}/run`, { method: "POST" }),
    onSuccess: (res) => {
      setSelectedPipeId(res.pipeline_id);
      notify(`Pipeline run ${res.status} (${res.rows_input} → ${res.rows_output} rows).`, res.status === "completed" ? "success" : "error");
      void qc.invalidateQueries({ queryKey: ["pipeline-runs", res.pipeline_id] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const cancelMut = useMutation({
    mutationFn: (runId: string) =>
      apiFetch<PipelineRunItem>(`/pipelines/runs/${runId}/cancel`, { method: "POST" }),
    onSuccess: () => {
      notify("Cancellation requested.", "info");
      void qc.invalidateQueries({ queryKey: ["pipeline-runs", selectedPipeId] });
    },
  });

  const createJobMut = useMutation({
    mutationFn: () =>
      apiFetch<ScheduledJobItem>("/scheduled-jobs", {
        method: "POST",
        body: JSON.stringify({
          name: jobName.trim(),
          job_type: "pipeline",
          pipeline_id: jobPipeId,
          cron_expression: cron.trim(),
        }),
      }),
    onSuccess: () => {
      setJobName("");
      notify("Scheduled job created.", "success");
      void qc.invalidateQueries({ queryKey: ["scheduled-jobs"] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const triggerJobMut = useMutation({
    mutationFn: (id: string) => apiFetch<ScheduledJobItem>(`/scheduled-jobs/${id}/trigger`, { method: "POST" }),
    onSuccess: (j) => {
      notify(`Triggered job (${j.last_status ?? "done"}).`, "success");
      void qc.invalidateQueries({ queryKey: ["scheduled-jobs"] });
    },
  });

  const toggleJobMut = useMutation({
    mutationFn: (j: ScheduledJobItem) =>
      apiFetch(`/scheduled-jobs/${j.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_enabled: !j.is_enabled }),
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["scheduled-jobs"] }),
  });

  const handleCreate = (e: FormEvent) => {
    e.preventDefault();
    createMut.mutate();
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">ETL Pipelines &amp; Scheduler</h1>
        <p className="text-sm text-muted-foreground">
          Build DAG-validated transformation pipelines, inspect execution logs, cancel active runs, and manage cron schedules.
        </p>
      </div>

      <Tabs
        items={[
          { id: "pipelines", label: "Pipelines & Runs" },
          { id: "schedules", label: "Scheduled Jobs" },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === "pipelines" ? (
        <div className="space-y-5">
          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold">Create Transformation Pipeline</h2>
            <form onSubmit={handleCreate} className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <Input
                  placeholder="Pipeline name"
                  aria-label="Pipeline name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
                <select
                  aria-label="Source dataset"
                  className="h-9 rounded-md border border-input bg-background px-3 text-xs"
                  value={sourceId}
                  onChange={(e) => setSourceId(e.target.value)}
                  required
                >
                  <option value="">Source dataset...</option>
                  {(dsQuery.data?.items ?? []).map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Target dataset (optional)"
                  className="h-9 rounded-md border border-input bg-background px-3 text-xs"
                  value={targetId}
                  onChange={(e) => setTargetId(e.target.value)}
                >
                  <option value="">Target: overwrite new version on source</option>
                  {(dsQuery.data?.items ?? []).map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-2">
                {steps.map((s, idx) => (
                  <div key={idx} className="flex flex-wrap gap-2 items-center">
                    <Input
                      className="w-48"
                      value={s.name}
                      onChange={(e) =>
                        setSteps((prev) =>
                          prev.map((it, i) => (i === idx ? { ...it, name: e.target.value } : it)),
                        )
                      }
                    />
                    <select
                      className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
                      value={s.operation}
                      onChange={(e) =>
                        setSteps((prev) =>
                          prev.map((it, i) =>
                            i === idx ? { ...it, operation: e.target.value } : it,
                          ),
                        )
                      }
                    >
                      {OPERATIONS.map((op) => (
                        <option key={op} value={op}>
                          {op}
                        </option>
                      ))}
                    </select>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setSteps((prev) => prev.filter((_, i) => i !== idx))}
                    >
                      <Trash2 className="h-4 w-4 text-destructive" />
                    </Button>
                  </div>
                ))}
              </div>
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    setSteps((prev) => [
                      ...prev,
                      {
                        step_order: prev.length + 1,
                        name: `step_${prev.length + 1}`,
                        operation: "deduplicate",
                        config: {},
                      },
                    ])
                  }
                >
                  <Plus className="h-4 w-4" />
                  Add Step
                </Button>
                <Button type="submit" size="sm" disabled={!name.trim() || !sourceId || createMut.isPending}>
                  Create Pipeline
                </Button>
              </div>
            </form>
          </Card>

          {pipesQuery.isLoading ? (
            <LoadingState />
          ) : pipesQuery.error ? (
            <ErrorState message={(pipesQuery.error as Error).message} />
          ) : !pipesQuery.data?.length ? (
            <EmptyState
              title="No pipelines configured"
              description="Create a transformation pipeline above to automate processing and record lineage."
            />
          ) : (
            <div className="grid gap-3">
              {pipesQuery.data.map((p) => (
                <Card key={p.id} className="p-4 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="font-semibold text-sm">{p.name}</div>
                    <div className="text-xs text-muted-foreground">
                      {p.pipeline_type} • {p.steps.length} step(s) • {formatDate(p.created_at)}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone={p.is_active ? "success" : "default"}>
                      {p.is_active ? "active" : "paused"}
                    </Badge>
                    <Button variant="outline" size="sm" onClick={() => setSelectedPipeId(p.id)}>
                      View Runs
                    </Button>
                    <Button size="sm" onClick={() => runMut.mutate(p.id)} disabled={runMut.isPending}>
                      <Play className="h-3.5 w-3.5" />
                      Run
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
          )}

          {selectedPipeId ? (
            <Card className="p-4 space-y-3">
              <h2 className="text-sm font-semibold">Execution History &amp; Step Logs</h2>
              {runsQuery.isLoading ? (
                <LoadingState />
              ) : !runsQuery.data?.length ? (
                <p className="text-xs text-muted-foreground">No executions recorded yet.</p>
              ) : (
                <div className="space-y-3">
                  {runsQuery.data.map((r) => (
                    <div key={r.id} className="rounded-md border p-3 text-xs space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <Badge
                            tone={
                              r.status === "completed"
                                ? "success"
                                : r.status === "failed"
                                  ? "danger"
                                  : "warning"
                            }
                          >
                            {r.status}
                          </Badge>
                          <span>
                            {r.rows_input} → {r.rows_output} rows
                          </span>
                        </div>
                        {r.status === "running" || r.status === "pending" ? (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => cancelMut.mutate(r.id)}
                          >
                            <XCircle className="h-3.5 w-3.5" />
                            Cancel
                          </Button>
                        ) : null}
                      </div>
                      {r.error_message ? (
                        <div className="text-destructive font-mono">{r.error_message}</div>
                      ) : null}
                      {r.logs.length > 0 ? (
                        <div className="rounded bg-muted/40 p-2 font-mono text-[11px] space-y-0.5 max-h-36 overflow-y-auto">
                          {r.logs.map((l) => (
                            <div key={l.id}>
                              [{l.level}] {l.step_name ? `${l.step_name}: ` : ""}
                              {l.message}
                            </div>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  ))}
                </div>
              )}
            </Card>
          ) : null}
        </div>
      ) : (
        <div className="space-y-4">
          <Card className="p-5 space-y-3">
            <div className="flex items-center gap-2">
              <CalendarClock className="h-4 w-4 text-primary" />
              <h2 className="text-sm font-semibold">Schedule Pipeline Job</h2>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
              <Input
                placeholder="Schedule name"
                aria-label="Job name"
                value={jobName}
                onChange={(e) => setJobName(e.target.value)}
              />
              <select
                aria-label="Pipeline to schedule"
                className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
                value={jobPipeId}
                onChange={(e) => setJobPipeId(e.target.value)}
              >
                <option value="">Select pipeline...</option>
                {(pipesQuery.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <Input
                placeholder="0 2 * * *"
                aria-label="Cron expression"
                className="font-mono text-xs"
                value={cron}
                onChange={(e) => setCron(e.target.value)}
              />
              <Button
                size="sm"
                disabled={!jobName.trim() || !jobPipeId || createJobMut.isPending}
                onClick={() => createJobMut.mutate()}
              >
                Create Schedule
              </Button>
            </div>
          </Card>

          {jobsQuery.isLoading ? (
            <LoadingState />
          ) : !jobsQuery.data?.length ? (
            <EmptyState
              title="No scheduled jobs yet"
              description="Add a cron schedule above to automate pipeline runs."
            />
          ) : (
            <div className="grid gap-3">
              {jobsQuery.data.map((j) => (
                <Card key={j.id} className="p-4 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <div className="font-semibold text-sm">{j.name}</div>
                    <div className="text-muted-foreground font-mono">
                      {j.cron_expression} ({j.timezone}) • last: {j.last_status ?? "never"}
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <Button variant="outline" size="sm" onClick={() => toggleJobMut.mutate(j)}>
                      {j.is_enabled ? "Pause" : "Enable"}
                    </Button>
                    <Button size="sm" onClick={() => triggerJobMut.mutate(j.id)}>
                      Trigger Now
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
