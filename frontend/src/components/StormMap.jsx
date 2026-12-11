import { useEffect, useRef } from "react";
import { money } from "../lib/format";

// Albers equal-area projection, the usual one for a map of the United States.
const RAD = Math.PI / 180;
const N = (Math.sin(29.5 * RAD) + Math.sin(45.5 * RAD)) / 2;
const C = Math.cos(29.5 * RAD) ** 2 + 2 * N * Math.sin(29.5 * RAD);
const rho = (lat) => Math.sqrt(C - 2 * N * Math.sin(lat * RAD)) / N;
const RHO0 = rho(37.5);
function project(lon, lat) {
  const theta = N * (lon + 96) * RAD;
  return [rho(lat) * Math.sin(theta), -(RHO0 - rho(lat) * Math.cos(theta))];
}

const BOLT = "#e9ff70";
const MISS = "#ff5a6e";
const WARN = "#ffd84a";
const MINT = "#7fe0bd";
const LIFE = { genuine: 1100, held: 2200, missed: 4500, false: 4500 };

// A jagged line between two points: split in half and push the middle sideways.
function jagged(x0, y0, x1, y1, spread, depth = 6) {
  let points = [[x0, y0], [x1, y1]];
  let push = spread;
  for (let d = 0; d < depth; d += 1) {
    const next = [points[0]];
    for (let i = 1; i < points.length; i += 1) {
      const [ax, ay] = points[i - 1];
      const [bx, by] = points[i];
      next.push([(ax + bx) / 2 + (Math.random() - 0.5) * push, (ay + by) / 2], [bx, by]);
    }
    points = next;
    push /= 1.9;
  }
  return points;
}

function trace(ctx, points, upTo = 1) {
  const n = Math.max(2, Math.ceil(points.length * upTo));
  ctx.beginPath();
  ctx.moveTo(points[0][0], points[0][1]);
  for (let i = 1; i < n; i += 1) ctx.lineTo(points[i][0], points[i][1]);
  ctx.stroke();
}

// The map is drawn only from merchant locations in the data. `mapArea` is the
// element the country should fit into; the sky covers the whole stage.
export default function StormMap({ dots, subscribe, mapArea, onStrike }) {
  const canvas = useRef(null);
  const strikeRef = useRef(onStrike);
  strikeRef.current = onStrike;

  useEffect(() => {
    if (!dots) return undefined;
    const el = canvas.current;
    const ctx = el.getContext("2d");
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const flat = dots.map(([lon, lat, n]) => [...project(lon, lat), n]);
    const xs = flat.map((p) => p[0]);
    const ys = flat.map((p) => p[1]);
    const box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    const maxN = Math.max(...flat.map((p) => p[2]));

    let W = 0;
    let H = 0;
    let place = () => [0, 0];
    let ground = null;
    let effects = [];
    let marks = [];
    let flash = 0;
    let lastFlash = 0;
    let frame;
    const rain = Array.from({ length: 70 }, () => [Math.random(), Math.random(), 0.5 + Math.random()]);

    const resize = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      W = el.clientWidth;
      H = el.clientHeight;
      if (!W || !H) return;
      el.width = W * dpr;
      el.height = H * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const stage = el.getBoundingClientRect();
      const area = mapArea.current?.getBoundingClientRect() || stage;
      const bw = box[2] - box[0];
      const bh = box[3] - box[1];
      const scale = Math.min(area.width / bw, area.height / bh) * 0.96;
      const ox = area.left - stage.left + (area.width - bw * scale) / 2 - box[0] * scale;
      const oy = area.top - stage.top + (area.height - bh * scale) / 2 - box[1] * scale;
      place = (lon, lat) => {
        const [x, y] = project(lon, lat);
        return [ox + x * scale, oy + y * scale];
      };
      ground = document.createElement("canvas");
      ground.width = W * dpr;
      ground.height = H * dpr;
      const g = ground.getContext("2d");
      g.scale(dpr, dpr);
      const unit = Math.max(0.36, (bw * scale) / 760);
      flat.forEach(([x, y, n]) => {
        const weight = Math.log(n + 1) / Math.log(maxN + 1);
        g.fillStyle = `rgba(127, 214, 196, ${0.2 + weight * 0.55})`;
        g.beginPath();
        g.arc(ox + x * scale, oy + y * scale, unit * (0.8 + weight * 2), 0, 7);
        g.fill();
      });
    };

    const label = (text, x, y, color, alpha) => {
      ctx.globalAlpha = alpha;
      ctx.font = "600 15px 'Anek Latin Variable', sans-serif";
      const w = ctx.measureText(text).width;
      const lx = Math.max(6, Math.min(W - w - 22, x + 12));
      ctx.fillStyle = "rgba(6, 26, 28, 0.85)";
      ctx.beginPath();
      ctx.roundRect(lx, y - 13, w + 16, 26, 6);
      ctx.fill();
      ctx.fillStyle = color;
      ctx.fillText(text, lx + 8, y + 5);
      ctx.globalAlpha = 1;
    };

    const ring = (x, y, r, color, alpha, width) => {
      ctx.globalAlpha = alpha;
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, 7);
      ctx.stroke();
      ctx.globalAlpha = 1;
    };

    const lightning = (e, x, y, age) => {
      if (!e.bolt) {
        e.bolt = jagged(x + (Math.random() - 0.5) * 160, -10, x, y, 110);
        e.forks = [0.35, 0.55, 0.7].map((at) => {
          const [fx, fy] = e.bolt[Math.floor(e.bolt.length * at)];
          const side = Math.random() < 0.5 ? -1 : 1;
          return jagged(fx, fy, fx + side * (30 + Math.random() * 60), fy + (y - fy) * 0.6, 40, 4);
        });
      }
      if (age > 620) return;
      const glow = (1 - age / 620) * (calm ? 1 : 0.75 + Math.random() * 0.25);
      const grown = Math.min(1, age / 70);
      ctx.lineJoin = "round";
      [[14, 0.12], [6, 0.3], [2.4, 1]].forEach(([width, alpha]) => {
        ctx.lineWidth = width;
        ctx.globalAlpha = alpha * glow;
        ctx.strokeStyle = width < 3 ? "#fdffe6" : BOLT;
        trace(ctx, e.bolt, grown);
      });
      ctx.lineWidth = 1.2;
      ctx.globalAlpha = 0.65 * glow;
      if (grown === 1) e.forks.forEach((f) => trace(ctx, f));
      ctx.globalAlpha = 1;
    };

    const drawEffect = (e, now) => {
      const age = Math.max(0, now - e.t0);
      const p = age / LIFE[e.outcome];
      const [x, y] = place(e.lon, e.lat);
      const fade = Math.min(1, (1 - p) * 3);
      if (e.outcome === "genuine") {
        ring(x, y, 1 + p * 11, MINT, (1 - p) * 0.7, 1.3);
      } else if (e.outcome === "held") {
        lightning(e, x, y, age);
        ctx.globalAlpha = (1 - p) * 0.9;
        ctx.strokeStyle = BOLT;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.ellipse(x, y, 6 + p * 46, 3 + p * 23, 0, 0, 7);
        ctx.stroke();
        ctx.globalAlpha = 1;
        label(`${money(e.amount, 0)} held`, x, y, BOLT, fade);
      } else {
        const color = e.outcome === "missed" ? MISS : WARN;
        ring(x, y, 5 + ((p * 4) % 1) * 20, color, 1 - p, 2.5);
        const text = e.outcome === "missed" ? "slipped through" : "false alarm";
        label(`${money(e.amount, 0)} ${text}`, x, y, color, fade);
      }
    };

    const draw = (now) => {
      frame = requestAnimationFrame(draw);
      ctx.clearRect(0, 0, W, H);
      if (ground) ctx.drawImage(ground, 0, 0, W, H);

      if (!calm) {
        ctx.strokeStyle = "rgba(190, 235, 225, 0.11)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        rain.forEach(([x, y, v]) => {
          const py = ((y + now * 0.00035 * v) % 1) * (H + 40) - 20;
          const px = x * W - py * 0.12;
          ctx.moveTo(px, py);
          ctx.lineTo(px - 2.2, py + 18 * v);
        });
        ctx.stroke();
      }

      marks.forEach(({ lon, lat, outcome }) => {
        const [x, y] = place(lon, lat);
        if (outcome === "held") {
          ctx.fillStyle = BOLT;
          ctx.beginPath();
          ctx.arc(x, y, 2.6, 0, 7);
          ctx.fill();
        } else {
          ring(x, y, 4, outcome === "missed" ? MISS : WARN, 1, 1.8);
        }
      });

      effects = effects.filter((e) => now - e.t0 < LIFE[e.outcome]);
      effects.forEach((e) => drawEffect(e, now));

      if (flash > 0.005) {
        ctx.fillStyle = `rgba(233, 255, 190, ${flash})`;
        ctx.fillRect(0, 0, W, H);
        flash *= 0.86;
      }
    };

    const stop = subscribe((t, outcome) => {
      if (outcome === "reset") {
        effects = [];
        marks = [];
        return;
      }
      const now = performance.now();
      const spot = { lon: t.long, lat: t.lat, outcome };
      effects.push({ ...spot, amount: t.amount, t0: now });
      if (outcome !== "genuine") marks.push(spot);
      if (outcome === "held") {
        // Soft, and at most two a second, so the stage never strobes.
        if (!calm && now - lastFlash > 500) {
          flash = 0.13;
          lastFlash = now;
        }
        strikeRef.current?.(t);
      }
    });

    const observer = new ResizeObserver(resize);
    observer.observe(el);
    if (mapArea.current) observer.observe(mapArea.current);
    resize();
    frame = requestAnimationFrame(draw);
    return () => {
      stop();
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [dots, subscribe, mapArea]);

  return (
    <canvas
      ref={canvas}
      className="storm-canvas"
      role="img"
      aria-label="Map of the United States drawn from merchant locations. Lightning marks fraud that was held."
    />
  );
}
