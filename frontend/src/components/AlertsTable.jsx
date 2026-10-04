// Colour for each risk level badge.
const BADGE_COLOURS = {
  Low: "bg-green-100 text-green-800",
  Medium: "bg-yellow-100 text-yellow-800",
  High: "bg-orange-100 text-orange-800",
  Critical: "bg-red-100 text-red-800",
};

function RiskBadge({ level }) {
  return (
    <span
      className={`rounded-full px-2 py-1 text-xs font-semibold ${
        BADGE_COLOURS[level] || "bg-gray-100 text-gray-800"
      }`}
    >
      {level}
    </span>
  );
}

export default function AlertsTable({ alerts, onSelect }) {
  if (alerts.length === 0) {
    return <p className="text-gray-500">No alerts yet.</p>;
  }

  return (
    <div className="overflow-x-auto rounded-lg bg-white shadow">
      <table className="min-w-full text-left text-sm">
        <thead className="bg-gray-50 text-gray-600">
          <tr>
            <th className="px-4 py-3">Transaction</th>
            <th className="px-4 py-3">Account</th>
            <th className="px-4 py-3">Amount</th>
            <th className="px-4 py-3">Risk Score</th>
            <th className="px-4 py-3">Level</th>
            <th className="px-4 py-3">Action</th>
            <th className="px-4 py-3">Time</th>
          </tr>
        </thead>
        <tbody>
          {alerts.map((alert) => (
            <tr
              key={alert.transaction_id + alert.created_at}
              onClick={() => onSelect(alert)}
              className="cursor-pointer border-t hover:bg-gray-50"
            >
              <td className="px-4 py-3 font-mono">{alert.transaction_id}</td>
              <td className="px-4 py-3">{alert.account_id}</td>
              <td className="px-4 py-3">{alert.amount.toFixed(2)}</td>
              <td className="px-4 py-3">{alert.risk_score.toFixed(1)}</td>
              <td className="px-4 py-3">
                <RiskBadge level={alert.risk_level} />
              </td>
              <td className="px-4 py-3">{alert.action}</td>
              <td className="px-4 py-3 text-gray-500">{alert.created_at}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
