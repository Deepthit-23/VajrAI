import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import { getGraph } from "../api/client";
import { LEVEL_COLOR, money } from "../lib/format";

// Same bands as ml/risk.py: Low <= 30 < Medium <= 60 < High <= 85 < Critical.
function riskColor(risk) {
  const level = risk <= 30 ? "Low" : risk <= 60 ? "Medium" : risk <= 85 ? "High" : "Critical";
  return LEVEL_COLOR[level].dark;
}

const HEIGHT = 260;
const idOf = (end) => (typeof end === "object" ? end.id : end);

// Accounts that paid each other, from every payment scored so far.
export default function GraphViewer({ accountId, receiverId }) {
  const box = useRef(null);
  const graphRef = useRef(null);
  const [width, setWidth] = useState(0);
  const [depth, setDepth] = useState(2);
  const [graph, setGraph] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let active = true;
    setGraph(null);
    setError("");
    getGraph(accountId, depth)
      .then((g) => active && setGraph(g))
      .catch(() => active && setError("The network could not be loaded."));
    return () => {
      active = false;
    };
  }, [accountId, depth]);

  // Copied, because the graph library changes these objects in place.
  const data = useMemo(() => ({
    nodes: (graph?.nodes || []).map((n) => ({ ...n })),
    links: (graph?.edges || []).map((e) => ({ ...e })),
  }), [graph]);

  return (
    <div>
      <div className="graph" ref={box} style={{ height: HEIGHT }}>
        {error && <p>{error}</p>}
        {!error && !graph && <p>Loading the network…</p>}
        {graph && width > 0 && (
          <ForceGraph2D
            ref={graphRef}
            width={width}
            height={HEIGHT}
            graphData={data}
            backgroundColor="rgba(0,0,0,0)"
            cooldownTicks={60}
            enableZoomInteraction={false}
            maxZoom={2.4}
            onEngineStop={() => graphRef.current?.zoomToFit(250, 44)}
            nodeLabel={(n) => `${n.id}, average risk ${Math.round(n.risk)}`}
            linkLabel={(l) => `${money(l.amount)} in ${l.count} payment${l.count === 1 ? "" : "s"}`}
            linkWidth={(l) => Math.min(6, 1 + Math.log10(l.amount + 1))}
            linkColor={(l) =>
              idOf(l.source) === accountId && idOf(l.target) === receiverId
                ? "#e9ff70" : "rgba(180, 214, 205, 0.4)"}
            linkDirectionalArrowLength={5}
            linkDirectionalArrowRelPos={1}
            linkDirectionalParticles={(l) => (idOf(l.source) === accountId ? 2 : 0)}
            linkDirectionalParticleColor={() => "#e9ff70"}
            nodeCanvasObject={(n, ctx, scale) => {
              const r = n.is_center ? 8 : 5.5;
              ctx.beginPath();
              ctx.arc(n.x, n.y, r, 0, 7);
              ctx.fillStyle = riskColor(n.risk);
              ctx.fill();
              if (n.is_center || n.id === receiverId) {
                ctx.beginPath();
                ctx.arc(n.x, n.y, r + 3, 0, 7);
                ctx.strokeStyle = "#e9ff70";
                ctx.lineWidth = 1.6 / scale;
                ctx.stroke();
              }
              ctx.font = `600 ${13 / scale}px 'Anek Latin Variable', sans-serif`;
              ctx.textAlign = "center";
              ctx.textBaseline = "top";
              ctx.fillStyle = "#e6f3ee";
              ctx.fillText(n.id, n.x, n.y + r + 4 / scale);
            }}
          />
        )}
      </div>
      <div className="row graph-foot">
        <span className="muted">The ringed accounts are the two in this payment. Colour is average risk.</span>
        <button type="button" className="btn small no-print" onClick={() => setDepth(depth === 1 ? 2 : 1)}>
          {depth === 1 ? "Show two steps away" : "Show direct links only"}
        </button>
      </div>
    </div>
  );
}
