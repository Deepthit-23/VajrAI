import GraphViewer from "./GraphViewer";
import FeedbackPanel from "./FeedbackPanel";

// Details for one alert: SHAP drivers, LLM summary, graph view and feedback.
export default function DetailModal({ alert, onClose }) {
  return (
    <div className="fixed inset-0 flex items-center justify-center bg-black/40 p-4">
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-lg bg-white p-6 shadow-lg">
        <div className="mb-4 flex items-start justify-between">
          <h2 className="text-lg font-bold">
            {alert.transaction_id} — {alert.risk_level} ({alert.risk_score})
          </h2>
          <button onClick={onClose} className="text-gray-500 hover:text-gray-800">
            ✕
          </button>
        </div>

        <section className="mb-4">
          <h3 className="mb-1 font-semibold">AI Summary</h3>
          <p className="text-sm text-gray-700">{alert.summary}</p>
        </section>

        <section className="mb-4">
          <h3 className="mb-1 font-semibold">Top Risk Drivers (SHAP)</h3>
          {/* TODO (Member 3): render a bar chart of top_drivers from /predict-fraud. */}
          <div className="flex h-32 items-center justify-center rounded border border-dashed text-sm text-gray-400">
            SHAP chart placeholder
          </div>
        </section>

        <section className="mb-4">
          <h3 className="mb-1 font-semibold">Transaction Network</h3>
          <GraphViewer accountId={alert.account_id} receiverId={alert.receiver_id} />
        </section>

        <FeedbackPanel transactionId={alert.transaction_id} />
      </div>
    </div>
  );
}
