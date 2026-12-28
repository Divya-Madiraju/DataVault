import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Download, Play, Plus, Trash2 } from "lucide-react";
import { Tabs } from "@/components/Tabs";
import { useToast } from "@/components/toastContext";
import { Badge, Button, Card, EmptyState, ErrorState, Input, LoadingState } from "@/components/ui";
import { apiDownload, apiFetch } from "@/services/api";
import type { DatasetItem, Paginated } from "@/types/api";
import { formatDate } from "@/utils/format";

interface ValidationRuleItem {
  id?: string;
  name: string;
  rule_type: string;
  column_name: string | null;
  severity: "error" | "warning" | "info";
  parameters: Record<string, unknown>;
}

interface ValidationProfileItem {
  id: string;
  name: string;
  description: string | null;
  is_template: boolean;
  rules: ValidationRuleItem[];
}

interface ValidationRunItem {
  id: string;
  dataset_id: string;
  status: string;
  total_rows_checked: number;
  valid_rows: number;
  invalid_rows: number;
  warning_count: number;
  error_count: number;
  quality_score: number | null;
  created_at: string;
}

interface ValidationIssueItem {
  id: string;
  rule_name: string;
  rule_type: string;
  severity: string;
  row_index: number | null;
  column_name: string | null;
  observed_value: string | null;
  message: string;
}

const RULE_TYPES = [
  "not_null",
  "unique",
  "no_duplicates",
  "range",
  "regex",
  "valid_numeric",
  "valid_date",
  "required_columns",
  "custom_expression",
];

export function ValidationPage() {
  const qc = useQueryClient();
  const { notify } = useToast();
  const [tab, setTab] = useState("run");
  const [selectedId, setSelectedId] = useState("");
  const [profileId, setProfileId] = useState("");
  const [activeRunId, setActiveRunId] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");

  // Rule profile builder state
  const [newProfileName, setNewProfileName] = useState("");
  const [draftRules, setDraftRules] = useState<ValidationRuleItem[]>([
    { name: "no_null_id", rule_type: "not_null", column_name: "id", severity: "error", parameters: {} },
  ]);

  const dsQuery = useQuery({
    queryKey: ["datasets-all"],
    queryFn: () => apiFetch<Paginated<DatasetItem>>("/datasets?page_size=50"),
  });

  const profilesQuery = useQuery({
    queryKey: ["validation-profiles"],
    queryFn: () => apiFetch<ValidationProfileItem[]>("/validation/profiles"),
  });

  const runsQuery = useQuery({
    queryKey: ["validation-runs", selectedId],
    queryFn: () => apiFetch<ValidationRunItem[]>(`/datasets/${selectedId}/validation-runs`),
    enabled: Boolean(selectedId),
  });

  const issuesQuery = useQuery({
    queryKey: ["validation-issues", activeRunId, severityFilter],
    queryFn: () => {
      const qs = severityFilter ? `?severity=${severityFilter}` : "";
      return apiFetch<ValidationIssueItem[]>(`/validation-runs/${activeRunId}/issues${qs}`);
    },
    enabled: Boolean(activeRunId),
  });

  const runMut = useMutation({
    mutationFn: () =>
      apiFetch<ValidationRunItem>(`/datasets/${selectedId}/validate`, {
        method: "POST",
        body: JSON.stringify(profileId ? { profile_id: profileId } : {}),
      }),
    onSuccess: (res) => {
      setActiveRunId(res.id);
      notify(`Validation complete: ${res.error_count} error(s), ${res.warning_count} warning(s).`, "success");
      void qc.invalidateQueries({ queryKey: ["validation-runs", selectedId] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const createProfileMut = useMutation({
    mutationFn: () =>
      apiFetch<ValidationProfileItem>("/validation/profiles", {
        method: "POST",
        body: JSON.stringify({
          name: newProfileName.trim(),
          is_template: true,
          rules: draftRules,
        }),
      }),
    onSuccess: () => {
      setNewProfileName("");
      notify("Validation profile created.", "success");
      void qc.invalidateQueries({ queryKey: ["validation-profiles"] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const deleteProfileMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/validation/profiles/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      notify("Validation profile deleted.", "info");
      void qc.invalidateQueries({ queryKey: ["validation-profiles"] });
    },
  });

  const cloneProfileMut = useMutation({
    mutationFn: (p: ValidationProfileItem) =>
      apiFetch(`/validation/profiles/${p.id}/clone?name=${encodeURIComponent(`${p.name} (Copy)`)}`, {
        method: "POST",
      }),
    onSuccess: () => {
      notify("Profile cloned.", "success");
      void qc.invalidateQueries({ queryKey: ["validation-profiles"] });
    },
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Validation Workspace</h1>
        <p className="text-sm text-muted-foreground">
          Build reusable rule profiles, run chunk-based validation checks, inspect row-level issues, and download authenticated reports.
        </p>
      </div>

      <Tabs
        items={[
          { id: "run", label: "Run & Issue Explorer" },
          { id: "profiles", label: "Rule Profiles & Builder" },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === "run" ? (
        <div className="space-y-4">
          <Card className="p-4 flex flex-wrap items-center gap-3">
            <select
              aria-label="Select dataset"
              className="h-9 rounded-md border border-input bg-background px-3 text-sm min-w-[220px]"
              value={selectedId}
              onChange={(e) => {
                setSelectedId(e.target.value);
                setActiveRunId("");
              }}
            >
              <option value="">Select dataset...</option>
              {(dsQuery.data?.items ?? []).map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
            <select
              aria-label="Select validation profile"
              className="h-9 rounded-md border border-input bg-background px-3 text-sm min-w-[200px]"
              value={profileId}
              onChange={(e) => setProfileId(e.target.value)}
            >
              <option value="">Default baseline rules</option>
              {(profilesQuery.data ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.rules.length} rules)
                </option>
              ))}
            </select>
            <Button size="sm" disabled={!selectedId || runMut.isPending} onClick={() => runMut.mutate()}>
              <Play className="h-4 w-4" />
              {runMut.isPending ? "Validating..." : "Run Validation"}
            </Button>
          </Card>

          {runMut.error ? <ErrorState message={(runMut.error as Error).message} /> : null}

          {selectedId ? (
            <Card className="p-4 space-y-3 overflow-x-auto">
              <h2 className="text-sm font-semibold">Run History</h2>
              {runsQuery.isLoading ? (
                <LoadingState />
              ) : !runsQuery.data?.length ? (
                <EmptyState
                  title="No validation runs yet"
                  description="Click Run Validation to execute checks against this dataset."
                />
              ) : (
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="py-2 pr-3">Executed</th>
                      <th className="py-2 pr-3">Rows</th>
                      <th className="py-2 pr-3">Errors</th>
                      <th className="py-2 pr-3">Warnings</th>
                      <th className="py-2 pr-3">Quality</th>
                      <th className="py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runsQuery.data.map((r) => (
                      <tr
                        key={r.id}
                        className={`border-b last:border-0 ${activeRunId === r.id ? "bg-primary/5" : ""}`}
                      >
                        <td className="py-2 pr-3">{formatDate(r.created_at)}</td>
                        <td className="py-2 pr-3">{r.total_rows_checked.toLocaleString()}</td>
                        <td className="py-2 pr-3">
                          <Badge tone={r.error_count > 0 ? "danger" : "success"}>{r.error_count}</Badge>
                        </td>
                        <td className="py-2 pr-3">{r.warning_count}</td>
                        <td className="py-2 pr-3">
                          {r.quality_score !== null ? `${r.quality_score.toFixed(1)}%` : "—"}
                        </td>
                        <td className="py-2 text-right">
                          <div className="flex justify-end gap-1.5">
                            <Button size="sm" variant="outline" onClick={() => setActiveRunId(r.id)}>
                              Inspect Issues
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              aria-label="Download CSV report"
                              onClick={() =>
                                void apiDownload(
                                  `/validation-runs/${r.id}/report?fmt=csv`,
                                  `validation_${r.id}.csv`,
                                )
                              }
                            >
                              <Download className="h-3.5 w-3.5" />
                              CSV
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Card>
          ) : null}

          {activeRunId ? (
            <Card className="p-4 space-y-3 overflow-x-auto">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold">Row-Level Issues</h2>
                <div className="flex items-center gap-2">
                  <select
                    aria-label="Filter issues by severity"
                    className="h-8 rounded-md border border-input bg-background px-2 text-xs"
                    value={severityFilter}
                    onChange={(e) => setSeverityFilter(e.target.value)}
                  >
                    <option value="">All severities</option>
                    <option value="error">Error</option>
                    <option value="warning">Warning</option>
                    <option value="info">Info</option>
                  </select>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      void apiDownload(
                        `/validation-runs/${activeRunId}/report?fmt=json`,
                        `validation_${activeRunId}.json`,
                      )
                    }
                  >
                    JSON Report
                  </Button>
                </div>
              </div>
              {issuesQuery.isLoading ? (
                <LoadingState />
              ) : !issuesQuery.data?.length ? (
                <EmptyState title="Zero issues found" description="All checked rows passed the active rule set." />
              ) : (
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="py-2 pr-3">Row</th>
                      <th className="py-2 pr-3">Rule</th>
                      <th className="py-2 pr-3">Severity</th>
                      <th className="py-2 pr-3">Column</th>
                      <th className="py-2 pr-3">Observed</th>
                      <th className="py-2">Message</th>
                    </tr>
                  </thead>
                  <tbody>
                    {issuesQuery.data.map((iss) => (
                      <tr key={iss.id} className="border-b last:border-0">
                        <td className="py-2 pr-3 font-mono">{iss.row_index ?? "—"}</td>
                        <td className="py-2 pr-3 font-medium">{iss.rule_name}</td>
                        <td className="py-2 pr-3">
                          <Badge tone={iss.severity === "error" ? "danger" : "warning"}>
                            {iss.severity}
                          </Badge>
                        </td>
                        <td className="py-2 pr-3 font-mono">{iss.column_name ?? "—"}</td>
                        <td className="py-2 pr-3 font-mono truncate max-w-[140px]">
                          {iss.observed_value ?? "—"}
                        </td>
                        <td className="py-2 text-muted-foreground">{iss.message}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Card>
          ) : null}
        </div>
      ) : (
        <div className="space-y-4">
          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold">Create Reusable Validation Profile</h2>
            <div className="flex flex-wrap gap-2">
              <Input
                className="flex-1 min-w-[220px]"
                placeholder="Profile name (e.g. Financial Ledger Strict)"
                aria-label="Profile name"
                value={newProfileName}
                onChange={(e) => setNewProfileName(e.target.value)}
              />
              <Button
                size="sm"
                variant="outline"
                onClick={() =>
                  setDraftRules((prev) => [
                    ...prev,
                    {
                      name: `rule_${prev.length + 1}`,
                      rule_type: "not_null",
                      column_name: "",
                      severity: "error",
                      parameters: {},
                    },
                  ])
                }
              >
                <Plus className="h-4 w-4" />
                Add Rule
              </Button>
            </div>
            <div className="space-y-3">
              {draftRules.map((r, idx) => (
                <div key={idx} className="rounded-md border p-2.5 space-y-2">
                  <div className="grid grid-cols-1 sm:grid-cols-5 gap-2 items-center">
                    <Input
                      placeholder="Rule name"
                      aria-label={`Rule ${idx + 1} name`}
                      value={r.name}
                      onChange={(e) =>
                        setDraftRules((prev) =>
                          prev.map((item, i) => (i === idx ? { ...item, name: e.target.value } : item)),
                        )
                      }
                    />
                    <select
                      aria-label={`Rule ${idx + 1} type`}
                      className="h-9 rounded-md border border-input bg-background px-2 text-xs"
                      value={r.rule_type}
                      onChange={(e) =>
                        setDraftRules((prev) =>
                          prev.map((item, i) =>
                            i === idx ? { ...item, rule_type: e.target.value, parameters: {} } : item,
                          ),
                        )
                      }
                    >
                      {RULE_TYPES.map((rt) => (
                        <option key={rt} value={rt}>
                          {rt}
                        </option>
                      ))}
                    </select>
                    <Input
                      placeholder="Column (optional)"
                      aria-label={`Rule ${idx + 1} column`}
                      value={r.column_name ?? ""}
                      onChange={(e) =>
                        setDraftRules((prev) =>
                          prev.map((item, i) =>
                            i === idx ? { ...item, column_name: e.target.value || null } : item,
                          ),
                        )
                      }
                    />
                    <select
                      aria-label={`Rule ${idx + 1} severity`}
                      className="h-9 rounded-md border border-input bg-background px-2 text-xs"
                      value={r.severity}
                      onChange={(e) =>
                        setDraftRules((prev) =>
                          prev.map((item, i) =>
                            i === idx
                              ? { ...item, severity: e.target.value as "error" | "warning" | "info" }
                              : item,
                          ),
                        )
                      }
                    >
                      <option value="error">Error</option>
                      <option value="warning">Warning</option>
                      <option value="info">Info</option>
                    </select>
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={`Remove rule ${idx + 1}`}
                      onClick={() => setDraftRules((prev) => prev.filter((_, i) => i !== idx))}
                    >
                      <Trash2 className="h-4 w-4 text-destructive" />
                    </Button>
                  </div>

                  {r.rule_type === "range" ? (
                    <div className="grid grid-cols-2 gap-2">
                      <Input
                        type="number"
                        placeholder="Min value"
                        aria-label={`Rule ${idx + 1} min`}
                        value={r.parameters.min !== undefined ? String(r.parameters.min) : ""}
                        onChange={(e) =>
                          setDraftRules((prev) =>
                            prev.map((item, i) => {
                              if (i !== idx) return item;
                              const nextParams = { ...item.parameters };
                              if (e.target.value === "") delete nextParams.min;
                              else nextParams.min = Number(e.target.value);
                              return { ...item, parameters: nextParams };
                            }),
                          )
                        }
                      />
                      <Input
                        type="number"
                        placeholder="Max value"
                        aria-label={`Rule ${idx + 1} max`}
                        value={r.parameters.max !== undefined ? String(r.parameters.max) : ""}
                        onChange={(e) =>
                          setDraftRules((prev) =>
                            prev.map((item, i) => {
                              if (i !== idx) return item;
                              const nextParams = { ...item.parameters };
                              if (e.target.value === "") delete nextParams.max;
                              else nextParams.max = Number(e.target.value);
                              return { ...item, parameters: nextParams };
                            }),
                          )
                        }
                      />
                    </div>
                  ) : null}

                  {r.rule_type === "regex" ? (
                    <Input
                      placeholder="Regex pattern (e.g. ^[A-Z]{2}-\\d+$)"
                      aria-label={`Rule ${idx + 1} regex pattern`}
                      value={typeof r.parameters.pattern === "string" ? r.parameters.pattern : ""}
                      onChange={(e) =>
                        setDraftRules((prev) =>
                          prev.map((item, i) =>
                            i === idx
                              ? { ...item, parameters: { ...item.parameters, pattern: e.target.value } }
                              : item,
                          ),
                        )
                      }
                    />
                  ) : null}

                  {r.rule_type === "custom_expression" ? (
                    <Input
                      placeholder="Safe expression (e.g. total >= 0)"
                      aria-label={`Rule ${idx + 1} expression`}
                      value={typeof r.parameters.expression === "string" ? r.parameters.expression : ""}
                      onChange={(e) =>
                        setDraftRules((prev) =>
                          prev.map((item, i) =>
                            i === idx
                              ? { ...item, parameters: { ...item.parameters, expression: e.target.value } }
                              : item,
                          ),
                        )
                      }
                    />
                  ) : null}

                  {r.rule_type === "required_columns" ? (
                    <Input
                      placeholder="Required columns (comma-separated, e.g. id, email)"
                      aria-label={`Rule ${idx + 1} required columns`}
                      value={Array.isArray(r.parameters.columns) ? r.parameters.columns.join(", ") : ""}
                      onChange={(e) =>
                        setDraftRules((prev) =>
                          prev.map((item, i) =>
                            i === idx
                              ? {
                                  ...item,
                                  parameters: {
                                    ...item.parameters,
                                    columns: e.target.value
                                      .split(",")
                                      .map((c) => c.trim())
                                      .filter(Boolean),
                                  },
                                }
                              : item,
                          ),
                        )
                      }
                    />
                  ) : null}
                </div>
              ))}
            </div>
            <Button
              size="sm"
              disabled={!newProfileName.trim() || !draftRules.length || createProfileMut.isPending}
              onClick={() => createProfileMut.mutate()}
            >
              Save Profile
            </Button>
          </Card>

          <Card className="p-4 space-y-2">
            <h2 className="text-sm font-semibold">Saved Profiles</h2>
            {!profilesQuery.data?.length ? (
              <p className="text-xs text-muted-foreground">No custom profiles saved yet.</p>
            ) : (
              <div className="space-y-2">
                {profilesQuery.data.map((p) => (
                  <div
                    key={p.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-xs"
                  >
                    <div>
                      <span className="font-semibold">{p.name}</span>{" "}
                      <Badge tone="info" className="ml-1">
                        {p.rules.length} rules
                      </Badge>
                    </div>
                    <div className="flex gap-1.5">
                      <Button variant="outline" size="sm" onClick={() => cloneProfileMut.mutate(p)}>
                        <Copy className="h-3.5 w-3.5" />
                        Clone
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Delete ${p.name}`}
                        onClick={() => deleteProfileMut.mutate(p.id)}
                      >
                        <Trash2 className="h-4 w-4 text-destructive" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
