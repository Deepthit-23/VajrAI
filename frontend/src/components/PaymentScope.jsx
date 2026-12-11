import { useEffect, useRef } from "react";
import { compact, money } from "../lib/format";

const SPAN = 150; // seconds across the chart
const COLOR = { Low: "#7fb5ab", Medium: "#ffd84a", High: "#ff7a2e", Critical: "#ff4a72" };
const RADIUS = { Low: 3.2, Medium: 6, High: 8, Critical: 9 };
const TICKS = [1, 100, 10_000, 1_000_000, 100_000_000];

function bolt(ctx, x, top, bottom, seed) {
  ctx.beginPath();
  ctx.moveTo(x, top);
  const steps = 9;
  for (let i = 1; i < steps; i += 1) {
    const wobble = Math.sin(seed * 12.9 + i * 78.2) * 16;
    ctx.lineTo(x + wobble, top + ((bottom - top) * i) / steps);
  }
  ctx.lineTo(x, bottom);
  ctx.stroke();
}

// Every real payment as one dot: when it happened (across), how much (up).
export default function PaymentScope({ items, clockGap, onOpen }) {
  const canvas = useRef(null);
  const data = useRef(items);
  const hover = useRef(null);
  const placed = useRef([]);
  data.current = items;

  useEffect(() => {
    const el = canvas.current;
    const ctx = el.getContext("2d");
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame;
    let last = 0;
    const draw = (t) => {
      frame = requestAnimationFrame(draw);
      if (t - last < (still ? 900 : 30)) return;
      last = t;
      const W = el.clientWidth;
      const H = el.clientHeight;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      if (el.width !== Math.round(W * dpr) || el.height !== Math.round(H * dpr)) {
        el.width = Math.round(W * dpr);
        el.height = Math.round(H * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      const left = 58;
      const right = W - 14;
      const top = 12;
      const bottom = H - 30;
      const y = (usd) => bottom - (Math.min(8, Math.max(-1, Math.log10(Math.max(usd, 0.1)))) + 1) / 9 * (bottom - top);
      const now = Date.now() / 1000 + clockGap.current;
      const x = (at) => right - ((now - at) / SPAN) * (right - left);

      ctx.font = '500 14px "Anek Latin Variable", sans-serif';
      ctx.textBaseline = "middle";
      ctx.textAlign = "right";
      ctx.lineWidth = 1;
      TICKS.forEach((v) => {
        ctx.strokeStyle = "rgba(169, 201, 193, 0.16)";
        ctx.beginPath();
        ctx.moveTo(left, y(v));
        ctx.lineTo(right, y(v));
        ctx.stroke();
        ctx.fillStyle = "#a9c9c1";
        ctx.fillText(compact(v).replace(".0", ""), left - 9, y(v) + 1);
      });
      ctx.textAlign = "center";
      [0, 60, 120].forEach((s) => ctx.fillText(s ? `${s / 60} min ago` : "now", Math.min(right - 12, x(now - s)), H - 11));

      placed.current = [];
      data.current.forEach((p) => {
        const px = x(p.at);
        if (px < left || p.usd === null) return;
        const age = now - p.at;
        const py = y(p.usd);
        const r = RADIUS[p.risk_level];
        const flagged = p.risk_level === "High" || p.risk_level === "Critical";
        if (flagged && age < 2.5 && !still) {
          ctx.strokeStyle = "#e9ff70";
          ctx.lineWidth = 3 * (1 - age / 2.5) + 0.5;
          bolt(ctx, px, 0, py, p.seq + Math.floor(age * 9));
        }
        ctx.globalAlpha = p.risk_level === "Low" ? 0.62 : 1;
        ctx.fillStyle = COLOR[p.risk_level];
        ctx.beginPath();
        ctx.arc(px, py, r + (still ? 0 : Math.max(0, 1 - age) * 7), 0, 7);
        ctx.fill();
        ctx.globalAlpha = 1;
        placed.current.push([px, py, p]);
      });

      const h = hover.current && placed.current.find((q) => q[2].txid === hover.current);
      if (h) {
        const [px, py, p] = h;
        ctx.strokeStyle = "#fff";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(px, py, RADIUS[p.risk_level] + 4, 0, 7);
        ctx.stroke();
        const text = `${money(p.usd)}, ${p.risk_level}`;
        const w = ctx.measureText(text).width + 20;
        const bx = Math.min(right - w, Math.max(left, px - w / 2));
        const by = py > 60 ? py - 44 : py + 16;
        ctx.fillStyle = "#061a1c";
        ctx.fillRect(bx, by, w, 28);
        ctx.fillStyle = "#e6f3ee";
        ctx.fillText(text, bx + w / 2, by + 15);
      }
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [clockGap]);

  const nearest = (e) => {
    const box = canvas.current.getBoundingClientRect();
    const mx = e.clientX - box.left;
    const my = e.clientY - box.top;
    let best = null;
    let d = 22;
    placed.current.forEach(([px, py, p]) => {
      const away = Math.hypot(px - mx, py - my) - RADIUS[p.risk_level];
      if (away < d) {
        d = away;
        best = p;
      }
    });
    return best;
  };

  return (
    <canvas
      ref={canvas} className="scope" role="img"
      aria-label="Payments of the last two and a half minutes by time and amount. The list beside it has the same payments."
      onPointerMove={(e) => {
        hover.current = nearest(e)?.txid || null;
        canvas.current.style.cursor = hover.current ? "pointer" : "default";
      }}
      onPointerLeave={() => { hover.current = null; }}
      onClick={(e) => {
        const p = nearest(e);
        if (p) onOpen(p);
      }}
    />
  );
}
