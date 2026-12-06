import { getActionMeta, getRiskStyle } from "../utils/riskStyles";

export default function RiskGauge({ score, level, action }) {
  const clamped = Math.min(100, Math.max(0, Number(score) || 0));
  const radius = 64;
  const strokeWidth = 10;
  const circumference = Math.PI * radius; // semicircle arc
  const dashOffset = circumference * (1 - clamped / 100);
  const style = getRiskStyle(level);
  const actionMeta = getActionMeta(action);

  return (
    <div className="flex flex-col items-center">
      <div className="relative flex h-28 w-44 items-end justify-center">
        <svg viewBox="0 0 160 95" className="h-full w-full overflow-visible">
          <defs>
            <filter id="gaugeGlow" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="3" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>
          {/* Track arc */}
          <path
            d="M 16 80 A 64 64 0 0 1 144 80"
            fill="none"
            stroke="#1e293b"
            strokeWidth={strokeWidth}
            strokeLinecap="round"
          />
          {/* Active risk arc */}
          <path
            d="M 16 80 A 64 64 0 0 1 144 80"
            fill="none"
            stroke={style.hex}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
            filter="url(#gaugeGlow)"
            style={{ transition: "stroke-dashoffset 500ms cubic-bezier(0.16, 1, 0.3, 1)" }}
          />
        </svg>

        <div className="absolute bottom-1 flex flex-col items-center">
          <span className="text-3xl font-extrabold tracking-tight tabular-nums text-white">
            {clamped.toFixed(1)}
          </span>
          <span className="text-[10px] font-medium uppercase tracking-widest text-slate-400">
            Risk Index
          </span>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-center gap-2">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${style.badge}`}
        >
          <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
          {level}
        </span>
        <span className={`inline-flex rounded-md px-2.5 py-1 text-xs font-medium ${actionMeta.style}`}>
          {actionMeta.label}
        </span>
      </div>
    </div>
  );
}
