import { useEffect } from "react";
import GraphViewer from "./GraphViewer";
import FeedbackPanel from "./FeedbackPanel";
import { formatAmount, getActionMeta, getRiskStyle } from "../utils/riskStyles";

// Details for one alert: SHAP drivers, LLM summary, graph view and feedback.
export default function DetailModal({ alert, onClose }) {
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  const riskStyle = getRiskStyle(alert.risk_level);
  const actionMeta = getActionMeta(alert.action);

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
            <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
              Top Risk Drivers (SHAP)
            </h3>
            {/* TODO (Member 3): render a bar chart of top_drivers from /predict-fraud. */}
            <div className="flex h-32 items-center justify-center rounded-xl border border-dashed border-slate-700 bg-slate-950/40 text-sm text-gray-400">
              SHAP chart placeholder
            </div>
          </section>

          <section>
            <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
              Transaction Network
            </h3>
            <div className="rounded-xl bg-slate-950/40">
              <GraphViewer accountId={alert.account_id} receiverId={alert.receiver_id} />
            </div>
          </section>

          <FeedbackPanel transactionId={alert.transaction_id} />
        </div>
      </div>
    </div>
  );
}
