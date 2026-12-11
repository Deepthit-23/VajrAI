import { useEffect, useRef } from "react";
import { hourLabel } from "../lib/format";

const STOPS = [
  [0, [26, 92, 92]], [22, [52, 150, 128]], [34, [196, 196, 96]], [52, [255, 208, 74]],
  [68, [255, 122, 46]], [86, [240, 48, 92]], [100, [255, 120, 150]],
];

function ramp(r) {
  let i = 1;
  while (i < STOPS.length - 1 && r > STOPS[i][0]) i += 1;
  const [a, ca] = STOPS[i - 1];
  const [b, cb] = STOPS[i];
  const t = Math.min(1, Math.max(0, (r - a) / (b - a)));
  return ca.map((v, k) => v + (cb[k] - v) * t);
}

const BASE = -5;

// The risk score as a landscape: hour of day × amount, height = risk.
// Drag to turn it, click to move the payment there.
export default function TerrainCanvas({ data, hour, amount, score, level, onPick }) {
  const canvas = useRef(null);
  const live = useRef({});
  live.current = { data, hour, amount, score, level, onPick };

  useEffect(() => {
    const el = canvas.current;
    const ctx = el.getContext("2d");
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let W = 0;
    let H = 0;
    let yaw = calm ? -0.62 : -1.5;
    let targetYaw = -0.62;
    let heights = null;
    let points = [];
    let frame;
    let drag = null;

    const resize = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      W = el.clientWidth;
      H = el.clientHeight;
      el.width = W * dpr;
      el.height = H * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const polygon = (pts) => {
      ctx.beginPath();
      pts.forEach(([x, y], k) => (k ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.closePath();
    };

    const draw = (now) => {
      frame = requestAnimationFrame(draw);
      const { data: d, hour: h, amount: a, score: r, level: lv } = live.current;
      ctx.clearRect(0, 0, W, H);
      if (!d || !W) return;

      const rows = d.risk.length;
      const cols = d.amounts.length;
      if (!heights) heights = d.risk.map((row) => row.map(() => 0));
      const ease = calm ? 1 : 0.14;
      for (let i = 0; i < rows; i += 1) {
        for (let j = 0; j < cols; j += 1) heights[i][j] += (d.risk[i][j] - heights[i][j]) * ease;
      }
      yaw += (targetYaw - yaw) * (calm ? 1 : 0.08);

      const size = Math.min(W * 0.64, H * 0.92);
      const lift = H * 0.38;
      const cx = W / 2;
      const cy = H * 0.6;
      const cos = Math.cos(yaw);
      const sin = Math.sin(yaw);
      const depthOf = (u, v) => u * sin + v * cos;
      const screen = (u, v, z) => {
        const depth = depthOf(u, v);
        return [cx + (u * cos - v * sin) * size, cy + depth * size * 0.46 - (z / 100) * lift, depth];
      };
      const U = (i) => i / (rows - 1) - 0.5;
      const V = (j) => j / (cols - 1) - 0.5;

      points = heights.map((row, i) => row.map((z, j) => screen(U(i), V(j), z)));
      const quads = [];
      for (let i = 0; i < rows - 1; i += 1) {
        for (let j = 0; j < cols - 1; j += 1) {
          const p = [points[i][j], points[i + 1][j], points[i + 1][j + 1], points[i][j + 1]];
          const z = [heights[i][j], heights[i + 1][j], heights[i + 1][j + 1], heights[i][j + 1]];
          quads.push({ p, z, depth: p[0][2] + p[1][2] + p[2][2] + p[3][2] });
        }
      }
      quads.sort((q, w) => q.depth - w.depth);
      quads.forEach(({ p, z }) => {
        const mean = (z[0] + z[1] + z[2] + z[3]) / 4;
        const slope = (z[2] + z[3] - z[0] - z[1]) / 100;
        const light = Math.max(0.62, Math.min(1.12, 1 - slope * 0.35));
        const [cr, cg, cb] = ramp(mean).map((c) => Math.min(255, Math.round(c * light)));
        ctx.fillStyle = `rgb(${cr},${cg},${cb})`;
        ctx.strokeStyle = "rgba(6, 30, 32, 0.36)";
        ctx.lineWidth = 0.7;
        polygon(p);
        ctx.fill();
        ctx.stroke();
      });

      // Cut faces on the two sides nearest the viewer, so it reads as solid ground.
      const hourSide = cos > 0 ? cols - 1 : 0;
      const amountSide = sin > 0 ? rows - 1 : 0;
      const face = (top, base, shade) => {
        const g = ctx.createLinearGradient(0, cy - lift, 0, cy + size * 0.35);
        g.addColorStop(0, shade);
        g.addColorStop(1, "#0f3a3c");
        ctx.fillStyle = g;
        polygon(top.concat(base.reverse()));
        ctx.fill();
      };
      face(
        heights.map((_, i) => points[i][hourSide]),
        heights.map((_, i) => screen(U(i), V(hourSide), BASE)),
        "#2b7573",
      );
      face(
        heights[0].map((_, j) => points[amountSide][j]),
        heights[0].map((_, j) => screen(U(amountSide), V(j), BASE)),
        "#1f5f5f",
      );

      ctx.font = "500 14px 'Anek Latin Variable', sans-serif";
      ctx.fillStyle = "#b4d6cd";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      const vs = Math.sign(V(hourSide));
      const narrow = W < 520;
      (narrow ? [6, 12, 18] : [0, 6, 12, 18, 23]).forEach((i) => {
        const [x, y] = screen(U(i), vs * 0.6, BASE);
        ctx.fillText(hourLabel(i), x, y + 8);
      });
      const us = Math.sign(U(amountSide));
      const span = Math.log(d.amounts[cols - 1] / d.amounts[0]);
      const atAmount = (v) =>
        Math.min(0.5, Math.max(-0.5, Math.log(v / d.amounts[0]) / span - 0.5));
      (narrow ? [25, 100, 500] : [5, 25, 100, 500, 2000]).forEach((v) => {
        const [x, y] = screen(us * 0.62, atAmount(v), BASE);
        ctx.fillText(`$${v.toLocaleString("en-US")}`, x, y + 8);
      });

      // The payment: a marker standing on the surface.
      const at = (atAmount(a) + 0.5) * (cols - 1);
      const j0 = Math.floor(at);
      const row = heights[Math.min(rows - 1, h)];
      const z = row[j0] + (row[Math.min(cols - 1, j0 + 1)] - row[j0]) * (at - j0);
      const [px, py] = screen(U(h), atAmount(a), z);
      const top = py - 58 - (calm ? 0 : Math.sin(now / 420) * 4);
      ctx.strokeStyle = "#e9ff70";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(px, py);
      ctx.lineTo(px, top);
      ctx.stroke();
      ctx.beginPath();
      ctx.ellipse(px, py, 9, 4.5, 0, 0, 7);
      ctx.stroke();
      const text = r === undefined ? "…" : `${Math.round(r)}  ${lv}`;
      ctx.font = "700 17px 'Anek Latin Variable', sans-serif";
      const w = ctx.measureText(text).width + 22;
      const lx = Math.max(w / 2 + 4, Math.min(W - w / 2 - 4, px));
      ctx.fillStyle = "#e9ff70";
      ctx.beginPath();
      ctx.roundRect(lx - w / 2, top - 30, w, 32, 8);
      ctx.fill();
      ctx.fillStyle = "#0b2a2c";
      ctx.fillText(text, lx, top - 13);
    };

    const down = (e) => {
      drag = { x: e.clientX, yaw: targetYaw, moved: false };
      el.setPointerCapture(e.pointerId);
    };
    const move = (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.x;
      if (Math.abs(dx) > 4) drag.moved = true;
      if (drag.moved) targetYaw = drag.yaw - dx * 0.008;
    };
    const up = (e) => {
      const click = drag && !drag.moved;
      drag = null;
      if (!click || !live.current.data) return;
      const rect = el.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      let best = null;
      points.forEach((row, i) => {
        row.forEach(([qx, qy, depth], j) => {
          const dist = Math.hypot(qx - x, qy - y);
          // Where the surface overlaps itself, prefer the part in front.
          const cost = dist - depth * 6;
          if (dist < 26 && (!best || cost < best.cost)) best = { i, j, cost };
        });
      });
      if (best) live.current.onPick(best.i, live.current.data.amounts[best.j]);
    };
    const cancel = () => {
      drag = null;
    };

    const observer = new ResizeObserver(resize);
    observer.observe(el);
    resize();
    el.addEventListener("pointerdown", down);
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", up);
    el.addEventListener("pointercancel", cancel);
    frame = requestAnimationFrame(draw);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      el.removeEventListener("pointerdown", down);
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerup", up);
      el.removeEventListener("pointercancel", cancel);
    };
  }, []);

  return (
    <canvas
      ref={canvas}
      className="terrain-canvas"
      role="img"
      aria-label={`Risk landscape by hour and amount. This payment scores ${Math.round(score || 0)}, ${level || ""}.`}
    />
  );
}
