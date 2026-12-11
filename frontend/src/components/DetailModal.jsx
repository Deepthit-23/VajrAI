import { useEffect } from "react";
import GraphViewer from "./GraphViewer";
import FeedbackPanel from "./FeedbackPanel";
import { formatAmount, getActionMeta, getReviewMeta, getRiskStyle } from "../utils/riskStyles";

const DRIVER_LABELS = {
  amount: "Transaction amount (USD)",
  merchant_category: "Merchant category",
  amt: "Transaction amount (USD)",
  log_amt: "Transaction amount (log)",
  amount_to_avg_ratio_30d: "Amount vs 30-day average",
  amount_to_avg_ratio: "Amount vs average",
  is_night: "Night-time transaction",
  hour: "Hour of day",
  day_of_week: "Day of week",
  distance_km: "Distance to merchant",
  txn_count_1h: "Transactions in last 1h",
  txn_count_last_1h: "Transactions in last 1h",
  time_delta_seconds: "Time since last transaction",
  age: "Customer age",
  gender: "Customer gender",
  city_pop: "City population",
};

function driverLabel(feature) {
  if (DRIVER_LABELS[feature]) return DRIVER_LABELS[feature];
  // Older alerts may still contain one-hot columns such as category_grocery_pos.
  if (feature?.startsWith("category_")) return `Category: ${feature.slice(9)}`;
  return feature;
}

function formatDriverValue(value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number") {
    return Number.isInteger(value) ? String(value) : value.toFixed(2);
  }
  return String(value);
}

// Details for one alert: SHAP drivers, LLM summary, graph view and feedback.
export default function DetailModal({ alert, onClose, onFeedbackSaved }) {
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  const riskStyle = getRiskStyle(alert.risk_level);
  const actionMeta = getActionMeta(alert.action);
  const reviewMeta = getReviewMeta(alert.review_label);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="animate-modal-in max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-slate-800 bg-slate-950/70 px-6 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="font-mono text-lg font-bold text-white">
                {alert.transaction_id}
              </h2>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${riskStyle.badge}`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${riskStyle.dot}`} />
                {alert.risk_level} · {Number(alert.risk_score).toFixed(1)}
              </span>
              <span className={`inline-flex rounded-md px-2 py-0.5 text-xs font-medium ${actionMeta.style}`}>
                {actionMeta.label}
              </span>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${reviewMeta.style}`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${reviewMeta.dot}`} />
                {reviewMeta.label}
              </span>
            </div>
            <p className="mt-1 text-xs tabular-nums text-slate-400">
              Recorded {alert.created_at}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close details"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
          >
            <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2">
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div className="space-y-5 p-6">
          <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-sm sm:grid-cols-4">
            <div>
              <span className="block text-[11px] font-medium uppercase tracking-wide text-slate-500">
                Sender
              </span>
              <span className="mt-0.5 block font-semibold text-slate-100">{alert.account_id}</span>
            </div>
            <div>
              <span className="block text-[11px] font-medium uppercase tracking-wide text-slate-500">
                Receiver
              </span>
              <span className="mt-0.5 block font-semibold text-slate-100">{alert.receiver_id}</span>
            </div>
            <div>
              <span className="block text-[11px] font-medium uppercase tracking-wide text-slate-500">
                Amount
              </span>
              <span className="mt-0.5 block font-semibold tabular-nums text-white">
                {formatAmount(alert.amount)}
              </span>
            </div>
            <div>
              <span className="block text-[11px] font-medium uppercase tracking-wide text-slate-500">
                Risk Score
              </span>
              <span className="mt-0.5 block font-bold tabular-nums text-white">
                {Number(alert.risk_score).toFixed(1)} / 100
              </span>
            </div>
          </div>

          <section>
            <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
              AI Summary
            </h3>
            <p className="rounded-xl border border-indigo-500/20 bg-indigo-500/5 p-3.5 text-sm leading-relaxed text-slate-200">
              {alert.summary}
            </p>
          </section>

          <section>
            <div className="mb-2 flex items-center justify-between">
              <h3
                className="text-xs font-semibold uppercase tracking-wide text-slate-400"
                title="SHAP impact in log-odds: how much each feature moved the model's fraud score up (+) or down (-)."
              >
                Top Risk Drivers (SHAP, log-odds)
              </h3>
              {alert.top_drivers?.length > 0 && (
                <div className="flex items-center gap-3 text-[11px] text-slate-400">
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-rose-500" />
                    Increases risk
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-emerald-500" />
                    Reduces risk
                  </span>
                </div>
              )}
            </div>
            {!alert.top_drivers || alert.top_drivers.length === 0 ? (
              <div className="flex h-24 items-center justify-center rounded-xl border border-dashed border-slate-700 bg-slate-950/40 text-sm text-slate-400">
                No driver data
              </div>
            ) : (
              (() => {
                const maxImpact = Math.max(
                  ...alert.top_drivers.map((d) => Math.abs(Number(d.impact) || 0)),
                  0
                );
                return (
                  <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                    {alert.top_drivers.map((driver, idx) => {
                      const impact = Number(driver.impact) || 0;
                      const isPositive = impact > 0;
                      const widthPct =
                        maxImpact > 0
                          ? Math.max(4, Math.round((Math.abs(impact) / maxImpact) * 100))
                          : 0;
                      const label = driverLabel(driver.feature);
                      const barColor = isPositive
                        ? "bg-rose-500"
                        : impact < 0
                          ? "bg-emerald-500"
                          : "bg-slate-600";
                      const impactTextColor = isPositive
                        ? "text-rose-400"
                        : impact < 0
                          ? "text-emerald-400"
                          : "text-slate-400";

                      return (
                        <div key={`${driver.feature}-${idx}`} className="space-y-1.5">
                          <div className="flex items-center justify-between gap-3 text-xs">
                            <div className="flex min-w-0 items-center gap-2">
                              <span className="truncate font-medium text-slate-200">
                                {label}
                              </span>
                              <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[11px] text-slate-300">
                                {formatDriverValue(driver.value)}
                              </span>
                            </div>
                            <span
                              className={`shrink-0 font-mono font-semibold tabular-nums ${impactTextColor}`}
                            >
                              {impact > 0 ? "+" : ""}
                              {impact.toFixed(3)}
                            </span>
                          </div>
                          <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
                            <div
                              className={`h-full rounded-full transition-all duration-300 ${barColor}`}
                              style={{ width: `${widthPct}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                );
              })()
            )}
          </section>

          <section>
            <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
              Transaction Network
            </h3>
            <div className="rounded-xl bg-slate-950/40">
              <GraphViewer accountId={alert.account_id} receiverId={alert.receiver_id} />
            </div>
          </section>

          <FeedbackPanel
            transactionId={alert.transaction_id}
            reviewLabel={alert.review_label}
            reviewedAt={alert.reviewed_at}
            onFeedbackSaved={onFeedbackSaved}
          />
        </div>
      </div>
    </div>
  );
}
