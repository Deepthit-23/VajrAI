import { formatAmount, getActionMeta, getReviewMeta, getRiskStyle } from "../utils/riskStyles";

function RiskBadge({ level }) {
  const style = getRiskStyle(level);
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${style.badge}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
      {level}
    </span>
  );
}

function ActionBadge({ action }) {
  const info = getActionMeta(action);
  return (
    <span className={`inline-flex rounded-md px-2.5 py-0.5 text-xs font-medium ${info.style}`}>
      {info.label}
    </span>
  );
}

function ReviewBadge({ label }) {
  const info = getReviewMeta(label);
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${info.style}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${info.dot}`} />
      {info.label}
    </span>
  );
}

export default function AlertsTable({ alerts, totalCount = 0, onSelect }) {
  if (alerts.length === 0) {
    return (
      <div className="rounded-2xl border border-slate-800/90 bg-slate-900/75 p-12 text-center shadow-lg">
        <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-slate-800 bg-slate-950 text-slate-400">
          <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.8">
            <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35m0 0A7.5 7.5 0 105.64 5.64a7.5 7.5 0 0010.61 10.61z" />
          </svg>
        </div>
        <p className="text-sm font-semibold text-slate-200">
          {totalCount > 0
            ? "No alerts match your current filters"
            : "No flagged alerts in the queue yet"}
        </p>
        <p className="mt-1 text-xs text-slate-400">
          {totalCount > 0
            ? "Try clearing your search query or switching risk severity filters."
            : "Open the Scoring Studio to score a transaction and populate live alerts."}
        </p>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-800/90 bg-slate-900/75 shadow-xl backdrop-blur-md">
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-slate-800 bg-slate-950/70 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-5 py-3.5">Transaction</th>
              <th className="px-5 py-3.5">Account Flow</th>
              <th className="px-5 py-3.5 text-right">Amount</th>
              <th className="px-5 py-3.5">Risk Index</th>
              <th className="px-5 py-3.5">Severity</th>
              <th className="px-5 py-3.5">Action</th>
              <th className="px-5 py-3.5">Review</th>
              <th className="px-5 py-3.5">Timestamp</th>
              <th className="px-5 py-3.5 text-right">Inspect</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {alerts.map((alert) => {
              const scorePct = Math.min(100, Math.max(0, Number(alert.risk_score) || 0));
              const riskStyle = getRiskStyle(alert.risk_level);
              return (
                <tr
                  key={`${alert.transaction_id}-${alert.created_at}`}
                  onClick={() => onSelect(alert)}
                  className={`group cursor-pointer border-l-4 border-l-transparent transition-colors hover:bg-slate-800/50 ${riskStyle.hoverBorderAccent}`}
                >
                  <td className="px-5 py-3.5">
                    <span className="rounded-md border border-slate-800 bg-slate-950 px-2.5 py-1 font-mono text-xs font-semibold text-cyan-300 group-hover:border-slate-700">
                      {alert.transaction_id}
                    </span>
                  </td>
                  <td className="px-5 py-3.5 text-xs">
                    <span className="font-semibold text-slate-100">{alert.account_id}</span>
                    <span className="mx-1.5 text-slate-500">→</span>
                    <span className="font-medium text-slate-400">{alert.receiver_id}</span>
                  </td>
                  <td className="px-5 py-3.5 text-right font-semibold tabular-nums text-white">
                    {formatAmount(alert.amount)}
                  </td>
                  <td className="px-5 py-3.5">
                    <div className="flex items-center gap-2.5">
                      <span className="w-10 font-bold tabular-nums text-white">
                        {scorePct.toFixed(1)}
                      </span>
                      <div className="h-2 w-20 overflow-hidden rounded-full bg-slate-800">
                        <div
                          className={`h-full rounded-full ${riskStyle.bar}`}
                          style={{ width: `${scorePct}%` }}
                        />
                      </div>
                    </div>
                  </td>
                  <td className="px-5 py-3.5">
                    <RiskBadge level={alert.risk_level} />
                  </td>
                  <td className="px-5 py-3.5">
                    <ActionBadge action={alert.action} />
                  </td>
                  <td className="px-5 py-3.5">
                    <ReviewBadge label={alert.review_label} />
                  </td>
                  <td className="whitespace-nowrap px-5 py-3.5 text-xs tabular-nums text-slate-400">
                    {alert.created_at}
                  </td>
                  <td className="px-5 py-3.5 text-right text-xs font-semibold text-cyan-400 opacity-70 transition group-hover:translate-x-0.5 group-hover:opacity-100">
                    Inspect →
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
