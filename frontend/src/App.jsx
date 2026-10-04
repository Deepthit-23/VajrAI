import { useEffect, useState } from "react";
import { getAlerts } from "./api/client";
import sampleAlerts from "./mock/sampleAlerts.json";
import AlertsTable from "./components/AlertsTable";
import DetailModal from "./components/DetailModal";

export default function App() {
  const [alerts, setAlerts] = useState([]);
  const [usingMock, setUsingMock] = useState(false);
  const [selected, setSelected] = useState(null);

  // Load alerts from the backend. If it is not running, fall back to mock data.
  useEffect(() => {
    getAlerts()
      .then((data) => {
        setAlerts(data);
        setUsingMock(false);
      })
      .catch(() => {
        setAlerts(sampleAlerts);
        setUsingMock(true);
      });
  }, []);

  return (
    <div className="min-h-screen p-6">
      <header className="mb-6">
        <h1 className="text-2xl font-bold text-gray-800">
          AI-Based Financial Fraud Detection
        </h1>
        <p className="text-sm text-gray-500">Analyst dashboard</p>
        {usingMock && (
          <p className="mt-2 text-sm text-amber-700">
            Backend not reachable — showing mock data.
          </p>
        )}
      </header>

      <AlertsTable alerts={alerts} onSelect={setSelected} />

      {selected && (
        <DetailModal alert={selected} onClose={() => setSelected(null)} />
      )}
    </div>
  );
}
