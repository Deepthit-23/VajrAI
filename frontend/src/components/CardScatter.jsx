import { useEffect, useRef } from "react";

// Each real card payment: time across, model score up. The line can be dragged.
export default function CardScatter({ payments, from, to, line, setLine, selected, onSelect }) {
  const canvas = useRef(null);
  const placed = useRef([]);
  const dragging = useRef(false);
  const scale = useRef({ lineY: 0, scoreAt: () => 50 });

  useEffect(() => {
    const el = canvas.current;
    const draw = () => {
      const W = el.clientWidth;
      const H = el.clientHeight;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      el.width = W * dpr;
      el.height = H * dpr;
      const ctx = el.getContext("2d");
      ctx.scale(dpr, dpr);
      const left = 44;
      const right = W - 16;
      const top = 14;
      const bottom = H - 34;
      const x = (t) => left + ((t / 3600 - from) / (to - from)) * (right - left);
      const y = (s) => bottom - (s / 100) * (bottom - top);
      scale.current = {
        lineY: y(line),
        scoreAt: (cy) => Math.round(Math.min(99, Math.max(1, ((bottom - cy) / (bottom - top)) * 100))),
      };

      ctx.font = '500 14px "Anek Latin Variable", sans-serif';
      ctx.textBaseline = "middle";
      ctx.fillStyle = "rgba(233, 255, 112, 0.07)";
      ctx.fillRect(left, top, right - left, y(line) - top);
      ctx.textAlign = "right";
      ctx.lineWidth = 1;
      [0, 25, 50, 75, 100].forEach((v) => {
        ctx.fillStyle = "#a9c9c1";
        ctx.fillText(v, left - 10, y(v) + 1);
        ctx.strokeStyle = "rgba(169, 201, 193, 0.15)";
        ctx.beginPath();
        ctx.moveTo(left, y(v));
        ctx.lineTo(right, y(v));
        ctx.stroke();
      });
      ctx.textAlign = "center";
      for (let h = Math.ceil(from); h < to; h += W < 600 ? 2 : 1) {
        ctx.fillText(`Hour ${h}`, Math.min(right - 22, x(h * 3600)), H - 14);
      }

      placed.current = payments.map((p) => [x(p.time), y(p.score), p]);
      const drawOne = ([px, py, p]) => {
        const held = p.score >= line;
        ctx.beginPath();
        if (p.fraud) {
          ctx.moveTo(px, py - 8);
          ctx.lineTo(px + 7, py);
          ctx.lineTo(px, py + 8);
          ctx.lineTo(px - 7, py);
          ctx.closePath();
          ctx.fillStyle = held ? "#e9ff70" : "#0f3537";
          ctx.fill();
          if (!held) {
            ctx.lineWidth = 2;
            ctx.strokeStyle = "#ff8292";
            ctx.stroke();
          }
        } else {
          ctx.arc(px, py, held ? 6 : 2.2, 0, 7);
          ctx.fillStyle = held ? "#ff7a2e" : "rgba(127, 181, 171, 0.55)";
          ctx.fill();
        }
        if (selected === p.id) {
          ctx.beginPath();
          ctx.arc(px, py, 13, 0, 7);
          ctx.lineWidth = 2;
          ctx.strokeStyle = "#fff";
          ctx.stroke();
        }
      };
      // Genuine first, so the rare frauds stay on top.
      placed.current.filter((q) => !q[2].fraud).forEach(drawOne);
      placed.current.filter((q) => q[2].fraud).forEach(drawOne);

      ctx.strokeStyle = "#e9ff70";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(left, y(line));
      ctx.lineTo(right, y(line));
      ctx.stroke();
      ctx.fillStyle = "#e9ff70";
      ctx.fillRect(left, y(line) - 13, 116, 26);
      ctx.fillStyle = "#0b2a2c";
      ctx.textAlign = "left";
      ctx.font = '700 15px "Anek Latin Variable", sans-serif';
      ctx.fillText(`Hold from ${line}`, left + 8, y(line) + 2);
    };
    const observer = new ResizeObserver(draw);
    observer.observe(el);
    document.fonts.ready.then(draw);
    draw();
    return () => observer.disconnect();
  }, [payments, from, to, line, selected]);

  const spot = (e) => {
    const box = canvas.current.getBoundingClientRect();
    return [e.clientX - box.left, e.clientY - box.top];
  };
  const onHandle = (mx, my) => mx < 170 && Math.abs(my - scale.current.lineY) < 14;

  return (
    <canvas
      ref={canvas} className="card-scatter" role="img"
      aria-label="Real card payments by time and fraud score. Use the slider below to move the line."
      onPointerDown={(e) => {
        const [mx, my] = spot(e);
        if (onHandle(mx, my)) {
          dragging.current = true;
          canvas.current.setPointerCapture(e.pointerId);
          return;
        }
        let best = null;
        let d = 14;
        placed.current.forEach(([px, py, p]) => {
          const away = Math.hypot(px - mx, py - my) - (p.fraud ? 4 : 0);
          if (away < d) {
            d = away;
            best = p;
          }
        });
        if (best) onSelect(best.id);
      }}
      onPointerMove={(e) => {
        const [mx, my] = spot(e);
        if (dragging.current) setLine(scale.current.scoreAt(my));
        else canvas.current.style.cursor = onHandle(mx, my) ? "ns-resize" : "crosshair";
      }}
      onPointerUp={() => { dragging.current = false; }}
      onPointerCancel={() => { dragging.current = false; }}
    />
  );
}
