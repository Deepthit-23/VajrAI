import { useCallback, useEffect, useMemo, useState } from "react";
import { getAlerts } from "./api/client";
import sampleAlerts from "./mock/sampleAlerts.json";
import AlertsFilters from "./components/AlertsFilters";
import AlertsTable from "./components/AlertsTable";
import DetailModal from "./components/DetailModal";
import TransactionForm from "./components/TransactionForm";
import { formatAmount } from "./utils/riskStyles";

export default function App() {
  const [activeTab, setActiveTab] = useState("triage"); // "triage" | "studio"
  const [alerts, setAlerts] = useState([]);
  const [usingMock, setUsingMock] = useState(false);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState(null);

  const [includeLow, setIncludeLow] = useState(false);
  const [pendingOnly, setPendingOnly] = useState(false);
  const [search, setSearch] = useState("");
  const [riskLevel, setRiskLevel] = useState("All");
  const [actionFilter, setActionFilter] = useState("All");
  const [sortBy, setSortBy] = useState("newest");

  const fetchAlerts = useCallback((showLow, onlyPending) => {
    setLoading(true);
    const params = { include_low: showLow, limit: 100 };
    if (onlyPending) {
      params.reviewed = false;
    }
    getAlerts(params)
      .then((data) => {
        setAlerts(data);
        setUsingMock(false);
      })
      .catch(() => {
        const mockData = sampleAlerts.filter(
          (a) => (showLow || a.risk_level !== "Low") && (!onlyPending || !a.review_label)
        );
        setAlerts(mockData);
        setUsingMock(true);
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    fetchAlerts(includeLow, pendingOnly);
  }, [fetchAlerts, includeLow, pendingOnly]);

  const filteredAlerts = useMemo(() => {
    const query = search.trim().toLowerCase();
    const list = alerts.filter((alert) => {
      if (pendingOnly && alert.review_label) return false;
      if (riskLevel !== "All" && alert.risk_level !== riskLevel) return false;
      if (actionFilter !== "All" && alert.action !== actionFilter) return false;
      if (query) {
        const haystack = [alert.transaction_id, alert.account_id, alert.receiver_id]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(query)) return false;
      }
      return true;
    });

    if (sortBy === "risk_desc") {
      return [...list].sort((a, b) => b.risk_score - a.risk_score);
    }
    if (sortBy === "amount_desc") {
      return [...list].sort((a, b) => b.amount - a.amount);
    }
    return list;
  }, [alerts, pendingOnly, search, riskLevel, actionFilter, sortBy]);

  const stats = useMemo(() => {
    const count = alerts.length;
    const levelCounts = { Critical: 0, High: 0, Medium: 0, Low: 0 };
    let riskSum = 0;
    let totalAmount = 0;

    for (const a of alerts) {
      if (levelCounts[a.risk_level] !== undefined) {
        levelCounts[a.risk_level] += 1;
      }
      riskSum += Number(a.risk_score || 0);
      totalAmount += Number(a.amount || 0);
    }

    const highOrCritical = levelCounts.High + levelCounts.Critical;
    const avgRisk = count > 0 ? riskSum / count : 0;
    const highShare = count > 0 ? Math.round((highOrCritical / count) * 100) : 0;

    return { count, levelCounts, highOrCritical, highShare, avgRisk, totalAmount };
  }, [alerts]);

  const handleClearFilters = () => {
    setSearch("");
    setRiskLevel("All");
    setActionFilter("All");
    setSortBy("newest");
    setIncludeLow(false);
    setPendingOnly(false);
  };

  const handleFeedbackSaved = (transactionId, label, reviewedAt) => {
    setAlerts((prev) =>
      prev.map((a) =>
        a.transaction_id === transactionId
          ? { ...a, review_label: label, reviewed_at: reviewedAt }
          : a
      )
    );
    setSelected((prev) =>
      prev && prev.transaction_id === transactionId
        ? { ...prev, review_label: label, reviewed_at: reviewedAt }
        : prev
    );
  };

  return (
    <div className="min-h-screen text-slate-100">
      {/* Top Navigation Command Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#060A14]/85 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 via-blue-500 to-cyan-400 shadow-lg shadow-cyan-500/20">
                <svg className="h-5 w-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2.1">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M9 12.75L11.25 15 15 9.75m-3-7.036A11.959 11.959 0 013.598 6 11.99 11.99 0 003 9.749c0 5.592 3.824 10.29 9 11.623 5.176-1.332 9-6.03 9-11.622 0-1.31-.21-2.571-.598-3.751h-.152c-3.196 0-6.1-1.248-8.25-3.285z"
                  />
                </svg>
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="text-lg font-extrabold tracking-tight text-white">
                    VajrAI
                  </h1>
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      usingMock
                        ? "bg-amber-500/15 text-amber-300 ring-1 ring-amber-400/30"
                        : "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-400/30"
                    }`}
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        usingMock ? "bg-amber-400" : "animate-pulse bg-emerald-400"
                      }`}
                    />
                    {usingMock ? "Mock Mode" : "Live Engine"}
                  </span>
                </div>
                <p className="text-[11px] text-slate-400">
                  Dynamic Fraud Risk Intelligence
                </p>
              </div>
            </div>

            {/* Segmented Workspace Tabs */}
            <nav className="hidden items-center rounded-xl border border-slate-800 bg-slate-900/90 p-1 sm:flex">
              <button
                type="button"
                onClick={() => setActiveTab("triage")}
                className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                  activeTab === "triage"
                    ? "bg-slate-800 text-white shadow-sm"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <span>Alerts Triage</span>
                <span className="rounded-md bg-slate-950/80 px-1.5 py-0.5 text-[11px] tabular-nums text-cyan-300">
                  {stats.count}
                </span>
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("studio")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                  activeTab === "studio"
                    ? "bg-slate-800 text-white shadow-sm"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <span>Scoring Studio</span>
              </button>
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            {activeTab === "triage" ? (
              <button
                type="button"
                onClick={() => setActiveTab("studio")}
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-500 to-cyan-500 px-3.5 py-2 text-xs font-semibold text-white shadow-md shadow-cyan-500/15 transition hover:brightness-110"
              >
                <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2.4">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
                </svg>
                Score Transaction
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setActiveTab("triage")}
                className="rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 transition hover:bg-slate-800"
              >
                ← Back to Queue
              </button>
            )}
            <button
              type="button"
              onClick={() => fetchAlerts(includeLow, pendingOnly)}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-900/90 px-3.5 py-2 text-xs font-semibold text-slate-300 transition hover:bg-slate-800 hover:text-white disabled:opacity-60"
            >
              <svg
                className={`h-3.5 w-3.5 ${loading ? "animate-spin text-cyan-400" : ""}`}
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth="2"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0l3.181 3.183a8.25 8.25 0 0013.803-3.7M4.031 9.865a8.25 8.25 0 0113.803-3.7l3.181 3.182"
                />
              </svg>
              {loading ? "Syncing" : "Refresh"}
            </button>
          </div>
        </div>

        {/* Mobile Tab Bar */}
        <div className="flex border-t border-slate-800/70 px-4 py-2 sm:hidden">
          <button
            type="button"
            onClick={() => setActiveTab("triage")}
            className={`flex-1 rounded-lg py-1.5 text-xs font-semibold ${
              activeTab === "triage" ? "bg-slate-800 text-white" : "text-slate-400"
            }`}
          >
            Alerts Triage ({stats.count})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("studio")}
            className={`flex-1 rounded-lg py-1.5 text-xs font-semibold ${
              activeTab === "studio" ? "bg-slate-800 text-white" : "text-slate-400"
            }`}
          >
            Scoring Studio
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        {usingMock && (
          <div className="flex items-center gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
            <svg className="h-4 w-4 shrink-0 text-amber-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2">
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
            </svg>
            <span>
              Backend not reachable at <span className="font-mono font-semibold">localhost:8000</span> — displaying sample alerts from <span className="font-mono font-semibold">sampleAlerts.json</span>.
            </span>
          </div>
        )}

        {activeTab === "triage" ? (
          <>
            {/* Executive KPI Strip */}
            <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="relative overflow-hidden rounded-2xl border border-slate-800/90 bg-slate-900/75 p-5 shadow-lg">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Active Queue
                  </p>
                  <span className="rounded-md border border-slate-700/80 bg-slate-800/80 px-2 py-0.5 text-[11px] font-medium text-slate-300">
                    {includeLow ? "All Risks" : "Flagged"}
                  </span>
                </div>
                <p className="mt-2.5 text-3xl font-extrabold tracking-tight tabular-nums text-white">
                  {stats.count}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  {stats.levelCounts.Medium} Medium · {stats.levelCounts.Low} Low
                </p>
              </div>

              <div className="relative overflow-hidden rounded-2xl border border-slate-800/90 bg-slate-900/75 p-5 shadow-lg">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Critical &amp; High
                  </p>
                  <span className="rounded-md border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 text-[11px] font-semibold text-rose-300">
                    {stats.highShare}% share
                  </span>
                </div>
                <p className="mt-2.5 text-3xl font-extrabold tracking-tight tabular-nums text-rose-400">
                  {stats.highOrCritical}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  {stats.levelCounts.Critical} Critical · {stats.levelCounts.High} High
                </p>
              </div>

              <div className="relative overflow-hidden rounded-2xl border border-slate-800/90 bg-slate-900/75 p-5 shadow-lg">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Mean Risk Index
                  </p>
                  <span className="text-xs font-mono text-slate-500">/ 100</span>
                </div>
                <p className="mt-2.5 text-3xl font-extrabold tracking-tight tabular-nums text-white">
                  {stats.avgRisk.toFixed(1)}
                </p>
                <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-cyan-400 transition-all duration-500"
                    style={{ width: `${Math.min(100, stats.avgRisk)}%` }}
                  />
                </div>
              </div>

              <div className="relative overflow-hidden rounded-2xl border border-slate-800/90 bg-slate-900/75 p-5 shadow-lg">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Flagged Exposure
                  </p>
                  <span className="rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[11px] font-medium text-cyan-300">
                    Volume
                  </span>
                </div>
                <p className="mt-2.5 text-3xl font-extrabold tracking-tight tabular-nums text-white">
                  {formatAmount(stats.totalAmount)}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  Cumulative queued transaction value
                </p>
              </div>
            </section>

            <section>
              <AlertsFilters
                search={search}
                onSearchChange={setSearch}
                riskLevel={riskLevel}
                onRiskLevelChange={setRiskLevel}
                actionFilter={actionFilter}
                onActionFilterChange={setActionFilter}
                sortBy={sortBy}
                onSortByChange={setSortBy}
                includeLow={includeLow}
                onIncludeLowChange={setIncludeLow}
                pendingOnly={pendingOnly}
                onPendingOnlyChange={setPendingOnly}
                onClear={handleClearFilters}
                levelCounts={stats.levelCounts}
                filteredCount={filteredAlerts.length}
                totalCount={alerts.length}
              />

              <AlertsTable
                alerts={filteredAlerts}
                totalCount={alerts.length}
                onSelect={setSelected}
              />
            </section>
          </>
        ) : (
          <TransactionForm
            includeLow={includeLow}
            onScored={() => fetchAlerts(includeLow, pendingOnly)}
            onViewAlerts={() => setActiveTab("triage")}
            onEnableLowAndView={() => {
              setIncludeLow(true);
              setActiveTab("triage");
            }}
          />
        )}

        {selected && (
          <DetailModal
            alert={selected}
            onClose={() => setSelected(null)}
            onFeedbackSaved={handleFeedbackSaved}
          />
        )}
      </main>
    </div>
  );
}
