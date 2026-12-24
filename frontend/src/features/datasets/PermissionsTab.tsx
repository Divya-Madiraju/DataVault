import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Shield } from "lucide-react";
import { useToast } from "@/components/toastContext";
import { Badge, Button, Card, EmptyState, ErrorState, Input, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";

interface PermissionOverride {
  id: string;
  dataset_id: string;
  user_id: string;
  access_level: string;
}

export function PermissionsTab({ datasetId }: { datasetId: string }) {
  const qc = useQueryClient();
  const { notify } = useToast();
  const [userId, setUserId] = useState("");
  const [level, setLevel] = useState("view");

  const query = useQuery({
    queryKey: ["dataset-permissions", datasetId],
    queryFn: () => apiFetch<PermissionOverride[]>(`/datasets/${datasetId}/permissions`),
  });

  const saveMut = useMutation({
    mutationFn: () =>
      apiFetch(`/datasets/${datasetId}/permissions`, {
        method: "PUT",
        body: JSON.stringify({ user_id: userId.trim(), access_level: level }),
      }),
    onSuccess: () => {
      setUserId("");
      notify("Dataset permission override saved.", "success");
      void qc.invalidateQueries({ queryKey: ["dataset-permissions", datasetId] });
    },
    onError: (err) => notify((err as Error).message, "error"),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    saveMut.mutate();
  };

  return (
    <div className="space-y-4">
      <Card className="p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Shield className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold">Grant or Override User Access</h2>
        </div>
        <form onSubmit={handleSubmit} className="flex flex-wrap items-center gap-2">
          <Input
            className="flex-1 min-w-[240px]"
            placeholder="User UUID"
            aria-label="User UUID"
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            required
          />
          <select
            aria-label="Access level"
            className="h-9 rounded-md border border-input bg-background px-3 text-sm"
            value={level}
            onChange={(e) => setLevel(e.target.value)}
          >
            <option value="view">View</option>
            <option value="edit">Edit</option>
            <option value="manage">Manage</option>
            <option value="deny">Explicit Deny</option>
          </select>
          <Button type="submit" size="sm" disabled={saveMut.isPending}>
            Save Override
          </Button>
        </form>
      </Card>

      {query.isLoading ? (
        <LoadingState />
      ) : query.error ? (
        <ErrorState message={(query.error as Error).message} />
      ) : !query.data?.length ? (
        <EmptyState
          title="No resource-level overrides"
          description="Organization RBAC roles currently govern access to this dataset."
        />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-xs text-muted-foreground bg-muted/40">
                <th className="p-3">User ID</th>
                <th className="p-3">Access Level</th>
              </tr>
            </thead>
            <tbody>
              {query.data.map((p) => (
                <tr key={p.id} className="border-b last:border-0">
                  <td className="p-3 font-mono text-xs">{p.user_id}</td>
                  <td className="p-3">
                    <Badge tone={p.access_level === "deny" ? "danger" : "info"}>
                      {p.access_level}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
