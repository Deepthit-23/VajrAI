import { useState } from "react";
import { sendFeedback } from "../api/client";

// Lets the analyst label a transaction. Labels are used later for retraining.
export default function FeedbackPanel({ transactionId }) {
  const [status, setStatus] = useState("");

  const submit = (label) => {
    setStatus("Saving...");
    sendFeedback(transactionId, label)
      .then(() => setStatus(`Saved as ${label}.`))
      .catch(() => setStatus("Could not save feedback (is the backend running?)."));
  };

  return (
    <div className="flex items-center gap-3 border-t pt-4">
      <button
        onClick={() => submit("fraud")}
        className="rounded bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700"
      >
        Confirm Fraud
      </button>
      <button
        onClick={() => submit("genuine")}
        className="rounded bg-green-600 px-4 py-2 text-sm font-semibold text-white hover:bg-green-700"
      >
        Mark Genuine
      </button>
      {status && <span className="text-sm text-gray-600">{status}</span>}
    </div>
  );
}
