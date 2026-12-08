import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import { getGraph } from "../api/client";
import { formatAmount } from "../utils/riskStyles";

// Fallback example matching docs/api.md -> GET /graph/{account_id}.
const DOCS_MOCK_GRAPH = {
  account_id: "ACC1001",
  nodes: [
    { id: "ACC1001", risk: 72.5, is_center: true },
    { id: "ACC2002", risk: 15.0, is_center: false },
    { id: "ACC3003", risk: 88.0, is_center: false },
  ],
  edges: [
    { source: "ACC1001", target: "ACC2002", amount: 1250.0, count: 3 },
    { source: "ACC3003", target: "ACC1001", amount: 4000.0, count: 1 },
  ],
};

function buildFallbackGraph(accountId, receiverId) {
  if (!accountId || accountId === DOCS_MOCK_GRAPH.account_id) {
    return DOCS_MOCK_GRAPH;
  }
  const peer = receiverId && receiverId !== accountId ? receiverId : "ACC2002";
  const incoming = peer !== "ACC3003" ? "ACC3003" : "ACC4004";
  return {
    account_id: accountId,
    nodes: [
      { id: accountId, risk: 72.5, is_center: true },
      { id: peer, risk: 45.0, is_center: false },
      { id: incoming, risk: 88.0, is_center: false },
    ],
    edges: [
      { source: accountId, target: peer, amount: 1250.0, count: 3 },
      { source: incoming, target: accountId, amount: 4000.0, count: 1 },
    ],
  };
}

// Same bands as ml/risk.py: Low <= 30 < Medium <= 60 < High <= 85 < Critical.
function getRiskNodeColor(risk) {
  const score = Number(risk) || 0;
  if (score <= 30) return "#34d399"; // green  - Low
  if (score <= 60) return "#fbbf24"; // yellow - Medium
  if (score <= 85) return "#fb923c"; // orange - High
  return "#fb7185"; // red    - Critical
}

function getEdgeWidth(amount) {
  const amt = Math.max(1, Number(amount) || 1);
  return Math.max(1.5, Math.min(7, Math.log10(amt + 1) * 1.4));
}

export default function GraphViewer({ accountId, receiverId }) {
  const containerRef = useRef(null);
  const fgRef = useRef(null);
  const [width, setWidth] = useState(560);
  const [graphRaw, setGraphRaw] = useState(null);
  const [usingMock, setUsingMock] = useState(false);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return undefined;

    const updateWidth = () => {
      if (el.clientWidth > 0) setWidth(el.clientWidth);
    };
    updateWidth();

    if (typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(updateWidth);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let active = true;
    setGraphRaw(null);

    if (!accountId) {
      setGraphRaw(buildFallbackGraph("ACC1001", receiverId));
      setUsingMock(true);
      return undefined;
    }

    getGraph(accountId)
      .then((data) => {
        if (!active) return;
        setGraphRaw(data);
        setUsingMock(false);
      })
      .catch(() => {
        if (!active) return;
        setGraphRaw(buildFallbackGraph(accountId, receiverId));
        setUsingMock(true);
      });

    return () => {
      active = false;
    };
  }, [accountId, receiverId]);

  // Clone into { nodes, links } because react-force-graph-2d mutates objects in place.
  const graphData = useMemo(() => {
    if (!graphRaw) return { nodes: [], links: [] };
    return {
      nodes: (graphRaw.nodes || []).map((n) => ({ ...n })),
      links: (graphRaw.edges || []).map((e) => ({ ...e })),
    };
  }, [graphRaw]);

  return (
    <div className="space-y-2">
      <div
        ref={containerRef}
        className="relative h-[250px] w-full overflow-hidden rounded-xl border border-slate-800 bg-slate-950/80"
      >
        {graphRaw ? (
          <ForceGraph2D
            ref={fgRef}
            width={width}
            height={250}
            graphData={graphData}
            backgroundColor="rgba(2, 6, 23, 0)"
            cooldownTicks={60}
            onEngineStop={() => fgRef.current?.zoomToFit(250, 36)}
            nodeLabel={(node) => {
              const role = node.is_center
                ? " (Sender)"
                : node.id === receiverId
                  ? " (Receiver)"
                  : "";
              return `${node.id}${role} · Risk: ${Number(node.risk || 0).toFixed(1)}`;
            }}
            linkLabel={(link) =>
              `${formatAmount(link.amount)} · ${link.count} txn${link.count === 1 ? "" : "s"}`
            }
            linkWidth={(link) => getEdgeWidth(link.amount)}
            linkColor={(link) => {
              const targetId = typeof link.target === "object" ? link.target.id : link.target;
              const sourceId = typeof link.source === "object" ? link.source.id : link.source;
              if (
                (sourceId === accountId && targetId === receiverId) ||
                (sourceId === receiverId && targetId === accountId)
              ) {
                return "rgba(56, 189, 248, 0.75)";
              }
              return "rgba(148, 163, 184, 0.4)";
            }}
            linkDirectionalArrowLength={5}
            linkDirectionalArrowRelPos={1}
            nodeCanvasObject={(node, ctx, globalScale) => {
              const isCenter = Boolean(node.is_center || node.id === accountId);
              const isReceiver = Boolean(receiverId && node.id === receiverId);
              const radius = isCenter ? 10 : isReceiver ? 8 : 5.5;
              const fill = getRiskNodeColor(node.risk);

              if (isReceiver) {
                ctx.beginPath();
                ctx.arc(node.x, node.y, radius + 4, 0, 2 * Math.PI);
                ctx.strokeStyle = "#38bdf8";
                ctx.lineWidth = 2 / globalScale;
                ctx.stroke();
              } else if (isCenter) {
                ctx.beginPath();
                ctx.arc(node.x, node.y, radius + 3.5, 0, 2 * Math.PI);
                ctx.strokeStyle = "rgba(255, 255, 255, 0.75)";
                ctx.lineWidth = 1.75 / globalScale;
                ctx.stroke();
              }

              ctx.beginPath();
              ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI);
              ctx.fillStyle = fill;
              ctx.fill();

              const fontSize = Math.max(9, 11 / globalScale);
              ctx.font = `${isCenter || isReceiver ? "600 " : ""}${fontSize}px ui-monospace, SFMono-Regular, monospace`;
              ctx.textAlign = "center";
              ctx.textBaseline = "top";
              ctx.fillStyle = isReceiver ? "#7dd3fc" : isCenter ? "#f8fafc" : "#cbd5e1";
              ctx.fillText(node.id, node.x, node.y + radius + 3);
            }}
            nodePointerAreaPaint={(node, color, ctx) => {
              const isCenter = Boolean(node.is_center || node.id === accountId);
              const radius = isCenter ? 13 : 10;
              ctx.fillStyle = color;
              ctx.beginPath();
              ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI);
              ctx.fill();
            }}
          />
        ) : (
          <div className="flex h-full items-center justify-center text-xs text-slate-400">
            Loading transaction network...
          </div>
        )}

        {usingMock && (
          <span className="pointer-events-none absolute right-2.5 top-2.5 rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-300">
            Mock graph
          </span>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-slate-400">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            ≤30
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-amber-400" />
            31–60
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-orange-400" />
            61–85
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-rose-400" />
            &gt;85
          </span>
        </div>
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full border border-white/80" />
            Center
          </span>
          <span className="inline-flex items-center gap-1.5 text-sky-300">
            <span className="h-2.5 w-2.5 rounded-full border border-sky-400" />
            Receiver
          </span>
        </div>
      </div>
    </div>
  );
}
