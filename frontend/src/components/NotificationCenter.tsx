import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Check } from "lucide-react";
import { Badge, Button } from "@/components/ui";
import { apiFetch } from "@/services/api";
import { formatDate } from "@/utils/format";

interface NotificationItem {
  id: string;
  title: string;
  message: string;
  category: string;
  is_read: boolean;
  created_at: string;
}

export function NotificationCenter() {
  const [open, setOpen] = useState(false);
  const qc = useQueryClient();

  const query = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiFetch<NotificationItem[]>("/notifications"),
    refetchInterval: 60_000,
  });

  const markRead = useMutation({
    mutationFn: (id: string) => apiFetch(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const markAllRead = useMutation({
    mutationFn: () => apiFetch("/notifications/read-all", { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const items = query.data ?? [];
  const unread = items.filter((n) => !n.is_read).length;

  return (
    <div className="relative">
      <Button
        variant="outline"
        size="sm"
        aria-label="Notifications"
        onClick={() => setOpen((v) => !v)}
        className="relative"
      >
        <Bell className="h-4 w-4" />
        {unread > 0 ? (
          <span
            aria-label={`${unread} unread notifications`}
            className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-destructive px-1 text-[10px] font-bold text-destructive-foreground"
          >
            {unread}
          </span>
        ) : null}
      </Button>

      {open ? (
        <div
          role="region"
          aria-label="Notification center"
          className="absolute right-0 mt-2 z-50 w-80 max-w-[calc(100vw-2rem)] rounded-lg border bg-card p-3 shadow-xl space-y-2"
        >
          <div className="flex items-center justify-between gap-2 border-b pb-2">
            <span className="text-xs font-semibold">Notifications</span>
            <div className="flex items-center gap-2">
              {unread > 0 ? (
                <button
                  type="button"
                  onClick={() => markAllRead.mutate()}
                  disabled={markAllRead.isPending}
                  className="text-[11px] font-medium text-primary hover:underline disabled:opacity-50"
                >
                  Mark all read
                </button>
              ) : null}
              <Badge tone={unread > 0 ? "info" : "default"}>{unread} unread</Badge>
            </div>
          </div>
          {items.length === 0 ? (
            <p className="py-4 text-center text-xs text-muted-foreground">No notifications yet.</p>
          ) : (
            <div className="max-h-72 overflow-y-auto space-y-2">
              {items.map((n) => (
                <div
                  key={n.id}
                  className={`rounded-md border p-2.5 text-xs space-y-1 ${n.is_read ? "opacity-70" : "bg-primary/5"}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-medium">{n.title}</span>
                    {!n.is_read ? (
                      <button
                        type="button"
                        aria-label={`Mark ${n.title} read`}
                        onClick={() => markRead.mutate(n.id)}
                        className="text-primary hover:underline shrink-0"
                      >
                        <Check className="h-3.5 w-3.5" />
                      </button>
                    ) : null}
                  </div>
                  <p className="text-muted-foreground">{n.message}</p>
                  <div className="text-[10px] text-muted-foreground">{formatDate(n.created_at)}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
