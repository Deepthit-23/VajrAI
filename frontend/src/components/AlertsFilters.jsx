import { getRiskStyle } from "../utils/riskStyles";

const RISK_LEVELS = ["All", "Critical", "High", "Medium", "Low"];
const ACTIONS = [
  { value: "All", label: "All Actions" },
  { value: "freeze_account", label: "Freeze Account" },
  { value: "analyst_review", label: "Analyst Review" },
  { value: "otp_verification", label: "OTP Verification" },
  { value: "auto_approve", label: "Auto Approve" },
];

export default function AlertsFilters({
  search,
  onSearchChange,
  riskLevel,
  onRiskLevelChange,
  actionFilter,
  onActionFilterChange,
  sortBy,
  onSortByChange,
  includeLow,
  onIncludeLowChange,
  pendingOnly,
  onPendingOnlyChange,
  onClear,
  levelCounts,
  filteredCount,
  totalCount,
}) {
  const hasActiveFilters =
    search.trim() !== "" ||
    riskLevel !== "All" ||
    actionFilter !== "All" ||
    sortBy !== "newest" ||
    includeLow ||
    pendingOnly;

  return (
    <div className="mb-4 rounded-2xl border border-slate-800/90 bg-slate-900/75 p-5 shadow-lg backdrop-blur-md">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {RISK_LEVELS.map((lvl) => {
            const active = riskLevel === lvl;
            const count = lvl === "All" ? totalCount : levelCounts?.[lvl] ?? 0;
            const style = lvl === "All" ? null : getRiskStyle(lvl);
            const activeClass =
              lvl === "All"
                ? "bg-slate-100 text-slate-950 shadow-sm"
                : style.pillActive;

            return (
              <button
                key={lvl}
                type="button"
                onClick={() => onRiskLevelChange(lvl)}
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                  active
                    ? activeClass
                    : "bg-slate-950/70 text-slate-400 ring-1 ring-slate-800 hover:bg-slate-800 hover:text-slate-200"
                }`}
              >
                {lvl !== "All" && !active && (
                  <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
                )}
                <span>{lvl === "All" ? "All Alerts" : lvl}</span>
                <span
                  className={`rounded-full px-1.5 py-0.5 tabular-nums text-[11px] leading-none ${
                    active ? "bg-black/15 text-current" : "bg-slate-800 text-slate-300"
                  }`}
                >
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-4">
          <label className="inline-flex cursor-pointer select-none items-center gap-2.5 text-xs font-medium text-slate-300">
            <button
              type="button"
              role="switch"
              aria-checked={pendingOnly}
              onClick={() => onPendingOnlyChange(!pendingOnly)}
              className={`relative inline-flex h-5 w-9 shrink-0 rounded-full border-2 border-transparent transition-colors focus:outline-none focus:ring-2 focus:ring-cyan-400/30 ${
                pendingOnly ? "bg-cyan-500" : "bg-slate-700"
              }`}
            >
              <span
                className={`pointer-events-none inline-block h-4 w-4 transform rounded-full bg-white shadow transition ${
                  pendingOnly ? "translate-x-4" : "translate-x-0"
                }`}
              />
            </button>
            <span>Pending only</span>
          </label>

          <label className="inline-flex cursor-pointer select-none items-center gap-2.5 text-xs font-medium text-slate-300">
            <button
              type="button"
              role="switch"
              aria-checked={includeLow}
              onClick={() => onIncludeLowChange(!includeLow)}
              className={`relative inline-flex h-5 w-9 shrink-0 rounded-full border-2 border-transparent transition-colors focus:outline-none focus:ring-2 focus:ring-cyan-400/30 ${
                includeLow ? "bg-cyan-500" : "bg-slate-700"
              }`}
            >
              <span
                className={`pointer-events-none inline-block h-4 w-4 transform rounded-full bg-white shadow transition ${
                  includeLow ? "translate-x-4" : "translate-x-0"
                }`}
              />
            </button>
            <span>Include Low Risk</span>
          </label>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
        <div className="relative md:col-span-6">
          <svg
            className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth="2"
          >
            <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35m0 0A7.5 7.5 0 105.64 5.64a7.5 7.5 0 0010.61 10.61z" />
          </svg>
          <input
            type="text"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search transaction ID, sender account, or receiver..."
            className="w-full rounded-xl border border-slate-800 bg-slate-950/80 py-2.5 pl-10 pr-9 text-sm text-slate-100 placeholder:text-slate-500 transition focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/15"
          />
          {search && (
            <button
              type="button"
              onClick={() => onSearchChange("")}
              aria-label="Clear search"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              ✕
            </button>
          )}
        </div>

        <div className="md:col-span-3">
          <select
            value={actionFilter}
            onChange={(e) => onActionFilterChange(e.target.value)}
            aria-label="Filter by action"
            className="w-full rounded-xl border border-slate-800 bg-slate-950/80 px-3.5 py-2.5 text-sm text-slate-200 transition focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/15"
          >
            {ACTIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </div>

        <div className="md:col-span-3">
          <select
            value={sortBy}
            onChange={(e) => onSortByChange(e.target.value)}
            aria-label="Sort alerts"
            className="w-full rounded-xl border border-slate-800 bg-slate-950/80 px-3.5 py-2.5 text-sm text-slate-200 transition focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/15"
          >
            <option value="newest">Sort: Newest first</option>
            <option value="risk_desc">Sort: Highest risk score</option>
            <option value="amount_desc">Sort: Highest amount</option>
          </select>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
        <span>
          Showing <strong className="font-semibold text-white">{filteredCount}</strong> of{" "}
          <strong className="font-semibold text-white">{totalCount}</strong> alerts
        </span>
        {hasActiveFilters && (
          <button
            type="button"
            onClick={onClear}
            className="font-medium text-cyan-400 hover:text-cyan-300"
          >
            Reset all filters
          </button>
        )}
      </div>
    </div>
  );
}
