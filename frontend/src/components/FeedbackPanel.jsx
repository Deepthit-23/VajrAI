import { useEffect, useState } from "react";
import { sendFeedback } from "../api/client";
import { getReviewMeta } from "../utils/riskStyles";

// Lets the analyst label a transaction. Labels are used later for retraining.
export default function FeedbackPanel({
  transactionId,
  reviewLabel = null,
  reviewedAt = null,
  onFeedbackSaved,
}) {
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [pendingConfirm, setPendingConfirm] = useState(null);
  const [status, setStatus] = useState({ type: "", text: "" });

  useEffect(() => {
    setNote("");
    setPendingConfirm(null);
    setStatus({ type: "", text: "" });
  }, [transactionId]);

  const submit = (label) => {
    setSaving(true);
    setPendingConfirm(null);
    setStatus({ type: "info", text: "Saving analyst decision..." });
    sendFeedback(transactionId, label, note.trim() || null)
      .then(() => {
        const savedAt = new Date().toISOString().slice(0, 19).replace("T", " ");
        setStatus({
          type: "success",
          text: `Saved analyst decision: ${label}.`,
        });
        if (onFeedbackSaved) {
          onFeedbackSaved(transactionId, label, savedAt);
        }
      })
      .catch(() => {
        setStatus({
          type: "error",
          text: "Could not save feedback (is the backend running?).",
        });
      })
      .finally(() => setSaving(false));
  };

  const handleActionClick = (label) => {
    if (reviewLabel && reviewLabel !== label) {
      setPendingConfirm(label);
      setStatus({ type: "", text: "" });
      return;
    }
    submit(label);
  };

  const currentMeta = reviewLabel ? getReviewMeta(reviewLabel) : null;
  const targetMeta = pendingConfirm ? getReviewMeta(pendingConfirm) : null;

  return (
    <div className="space-y-3 border-t border-slate-800 pt-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label className="text-xs font-semibold uppercase tracking-wide text-slate-400">
          Analyst Review &amp; Feedback
        </label>
        {currentMeta && (
          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-400">Current label:</span>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-semibold ${currentMeta.style}`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${currentMeta.dot}`} />
              {currentMeta.label}
            </span>
            {reviewedAt && (
              <span className="tabular-nums text-slate-500">({reviewedAt})</span>
            )}
          </div>
        )}
      </div>

      <input
        type="text"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder="Optional analyst note (e.g., verified with cardholder)..."
        className="w-full rounded-xl border border-slate-800 bg-slate-950/80 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 transition focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/15"
      />

      {pendingConfirm && currentMeta && targetMeta && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
          <span>
            This alert is already labeled <strong>{currentMeta.label}</strong>. Change it to{" "}
            <strong>{targetMeta.label}</strong>?
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={saving}
              onClick={() => submit(pendingConfirm)}
              className="rounded-lg bg-amber-500 px-3 py-1.5 font-semibold text-slate-950 transition hover:bg-amber-400 disabled:opacity-60"
            >
              Confirm Change
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => setPendingConfirm(null)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 font-medium text-slate-300 transition hover:bg-slate-800"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={saving || reviewLabel === "fraud"}
          onClick={() => handleActionClick("fraud")}
          className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Confirm Fraud
        </button>
        <button
          type="button"
          disabled={saving || reviewLabel === "genuine"}
          onClick={() => handleActionClick("genuine")}
          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Mark Genuine
        </button>
        {status.text && (
          <span
            className={`text-xs font-medium ${
              status.type === "error"
                ? "text-rose-400"
                : status.type === "success"
                  ? "text-emerald-400"
                  : "text-slate-400"
            }`}
          >
            {status.text}
          </span>
        )}
      </div>
    </div>
  );
}
