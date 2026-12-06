import { useEffect, useState } from "react";
import { sendFeedback } from "../api/client";

// Lets the analyst label a transaction. Labels are used later for retraining.
export default function FeedbackPanel({ transactionId }) {
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState({ type: "", text: "" });

  useEffect(() => {
    setNote("");
    setStatus({ type: "", text: "" });
  }, [transactionId]);

  const submit = (label) => {
    setSaving(true);
    setStatus({ type: "info", text: "Saving analyst decision..." });
    sendFeedback(transactionId, label, note.trim() || null)
      .then(() => {
        setStatus({
          type: "success",
          text: `Saved analyst decision: ${label}.`,
        });
      })
      .catch(() => {
        setStatus({
          type: "error",
          text: "Could not save feedback (is the backend running?).",
        });
      })
      .finally(() => setSaving(false));
  };

  return (
    <div className="space-y-3 border-t border-slate-800 pt-5">
      <div>
        <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-400">
          Analyst Review &amp; Feedback
        </label>
        <input
          type="text"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Optional analyst note (e.g., verified with cardholder)..."
          className="w-full rounded-xl border border-slate-800 bg-slate-950/80 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 transition focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/15"
        />
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={saving}
          onClick={() => submit("fraud")}
          className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-60"
        >
          Confirm Fraud
        </button>
        <button
          type="button"
          disabled={saving}
          onClick={() => submit("genuine")}
          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-60"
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
