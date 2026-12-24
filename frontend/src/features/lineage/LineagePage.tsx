import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Badge, Card, EmptyState, LoadingState } from "@/components/ui";
import { apiFetch } from "@/services/api";

interface LineageNodeItem {
  id: string;
  node_type: string;
  entity_id?: string;
  label: string;
}

interface LineageEdgeItem {
  id: string;
  source: string;
  target: string;
  edge_type: string;
}

export function LineagePage() {
  const [selected, setSelected] = useState<LineageNodeItem | null>(null);
  const query = useQuery({
    queryKey: ["lineage-graph"],
    queryFn: () => apiFetch<{ nodes: LineageNodeItem[]; edges: LineageEdgeItem[] }>("/lineage/graph"),
  });

  if (query.isLoading) return <LoadingState />;
  const nodes = query.data?.nodes ?? [];
  const edges = query.data?.edges ?? [];

  const positions = new Map<string, { x: number; y: number }>();
  nodes.forEach((n, i) => {
    positions.set(n.id, {
      x: 110 + (i % 4) * 190,
      y: 65 + Math.floor(i / 4) * 120,
    });
  });

  const rowsCount = Math.max(1, Math.ceil(nodes.length / 4));
  const svgHeight = Math.max(260, rowsCount * 120 + 40);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Data Lineage Explorer</h1>
        <p className="text-sm text-muted-foreground">
          Directed source-to-target transformation graph across datasets and ETL pipelines.
        </p>
      </div>

      {!nodes.length ? (
        <EmptyState
          title="No lineage edges yet"
          description="Execute an ETL pipeline to automatically record lineage relationships."
        />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-4 gap-4">
          <Card className="p-4 overflow-x-auto xl:col-span-3">
            <svg viewBox={`0 0 860 ${svgHeight}`} className="w-full min-w-[640px]">
              <defs>
                <marker
                  id="dv-arrow"
                  viewBox="0 0 10 10"
                  refX="9"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 0 L 10 5 L 0 10 z" className="fill-primary" />
                </marker>
              </defs>

              {edges.map((e) => {
                const s = positions.get(e.source);
                const t = positions.get(e.target);
                if (!s || !t) return null;
                return (
                  <g key={e.id}>
                    <line
                      x1={s.x + 70}
                      y1={s.y}
                      x2={t.x - 74}
                      y2={t.y}
                      className="stroke-primary/70"
                      strokeWidth={2}
                      markerEnd="url(#dv-arrow)"
                    />
                    <text
                      x={(s.x + t.x) / 2}
                      y={(s.y + t.y) / 2 - 6}
                      textAnchor="middle"
                      className="fill-muted-foreground text-[9px]"
                    >
                      {e.edge_type}
                    </text>
                  </g>
                );
              })}

              {nodes.map((n) => {
                const pos = positions.get(n.id)!;
                const isSel = selected?.id === n.id;
                return (
                  <g
                    key={n.id}
                    className="cursor-pointer"
                    onClick={() => setSelected(n)}
                    role="button"
                    aria-label={`Inspect node ${n.label}`}
                  >
                    <rect
                      x={pos.x - 70}
                      y={pos.y - 24}
                      width={140}
                      height={48}
                      rx={8}
                      className={
                        isSel
                          ? "fill-primary/15 stroke-primary"
                          : "fill-muted stroke-border hover:stroke-primary"
                      }
                      strokeWidth={isSel ? 2.5 : 1.5}
                    />
                    <text
                      x={pos.x}
                      y={pos.y - 3}
                      textAnchor="middle"
                      className="fill-foreground text-[11px] font-semibold"
                    >
                      {n.label.slice(0, 18)}
                    </text>
                    <text
                      x={pos.x}
                      y={pos.y + 13}
                      textAnchor="middle"
                      className="fill-muted-foreground text-[9px] uppercase"
                    >
                      {n.node_type}
                    </text>
                  </g>
                );
              })}
            </svg>
            <div className="text-xs text-muted-foreground mt-2">
              {nodes.length} node(s) • {edges.length} directed edge(s)
            </div>
          </Card>

          <Card className="p-4 space-y-3 text-xs">
            <h2 className="text-sm font-semibold">Node Details</h2>
            {!selected ? (
              <p className="text-muted-foreground">Click any node in the graph to inspect details.</p>
            ) : (
              <div className="space-y-2">
                <div className="font-semibold text-sm">{selected.label}</div>
                <Badge tone="info">{selected.node_type}</Badge>
                <div className="text-muted-foreground font-mono break-all">
                  ID: {selected.entity_id ?? selected.id}
                </div>
                {selected.node_type === "dataset" && selected.entity_id ? (
                  <Link
                    to={`/datasets/${selected.entity_id}`}
                    className="inline-block text-primary hover:underline pt-1"
                  >
                    Open dataset →
                  </Link>
                ) : null}
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
