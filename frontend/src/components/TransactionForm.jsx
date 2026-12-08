import { useState } from "react";
import { predictFraud } from "../api/client";
import RiskGauge from "./RiskGauge";

const MERCHANT_CATEGORIES = [
  "shopping_net",
  "shopping_pos",
  "grocery_pos",
  "grocery_net",
  "gas_transport",
  "food_dining",
  "entertainment",
  "health_fitness",
  "home",
  "kids_pets",
  "misc_net",
  "misc_pos",
  "personal_care",
  "travel",
];

const CHANNELS = ["online", "pos", "atm", "mobile"];

const SCORE_COMPONENTS = [
  { key: "M", label: "XGBoost Classifier", weight: "60%", bar: "from-indigo-500 to-cyan-400" },
  { key: "B", label: "Isolation Forest", weight: "20%", bar: "from-violet-500 to-fuchsia-400" },
  { key: "S", label: "Sequence & Velocity", weight: "15%", bar: "from-sky-500 to-teal-400" },
  { key: "G", label: "Network Graph", weight: "5%", bar: "from-teal-500 to-emerald-400" },
];

const SCENARIOS = [
  {
    id: "normal",
    title: "Normal Daytime POS",
    subtitle: "$45 groceries · Nearby store · 14:30",
    dot: "bg-emerald-400",
    ring: "hover:border-emerald-500/40 hover:bg-emerald-500/5",
  },
  {
    id: "suspicious",
    title: "Night & Distant CNP",
    subtitle: "$1,250 online · 02:15 AM · Cross-city",
    dot: "bg-rose-400",
    ring: "hover:border-rose-500/40 hover:bg-rose-500/5",
  },
  {
    id: "burst",
    title: "Repeat Burst Check",
    subtitle: "$900 repeated · Watch S and G rise",
    dot: "bg-amber-400",
    ring: "hover:border-amber-500/40 hover:bg-amber-500/5",
  },
];

const INPUT_CLASS =
  "w-full rounded-xl border border-slate-800 bg-slate-950/80 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 transition focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/15";

function generateTxnId() {
  const rand = Math.floor(1000 + Math.random() * 9000);
  return `TXN${Date.now().toString().slice(-4)}${rand}`;
}

function getLocalDatetimeInputValue() {
  const now = new Date();
  const offsetMs = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offsetMs).toISOString().slice(0, 16);
}

function createInitialForm() {
  return {
    transaction_id: generateTxnId(),
    account_id: "ACC1001",
    receiver_id: "ACC2002",
    amount: "125",
    timestamp: getLocalDatetimeInputValue(),
    merchant_category: "shopping_net",
    channel: "online",
    customer_age: "",
    gender: "",
    city_pop: "",
    customer_lat: "",
    customer_long: "",
    merchant_lat: "",
    merchant_long: "",
  };
}

function toOptionalNumber(val, parser = Number) {
  if (val === "" || val === null || val === undefined) return null;
  const parsed = parser(val);
  return Number.isNaN(parsed) ? null : parsed;
}

function formatError(err) {
  const detail = err?.response?.data?.detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => `${d.loc?.slice(-1)[0] || "field"}: ${d.msg}`).join("; ");
  }
  if (typeof detail === "string") return detail;
  return "Could not reach backend (/api/v1/predict-fraud). Start FastAPI to score live transactions.";
}

export default function TransactionForm({ onScored, onViewAlerts, includeLow, onEnableLowAndView }) {
  const [form, setForm] = useState(createInitialForm);
  const [activeScenario, setActiveScenario] = useState("");
  const [showOptional, setShowOptional] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const updateField = (name, value) => {
    setForm((prev) => ({ ...prev, [name]: value }));
  };

  const applyPreset = (preset) => {
    setError("");
    setActiveScenario(preset);
    if (preset === "normal") {
      setForm({
        transaction_id: generateTxnId(),
        account_id: "ACC1004",
        receiver_id: "ACC1005",
        amount: "45",
        timestamp: "2026-10-05T14:30",
        merchant_category: "grocery_pos",
        channel: "pos",
        customer_age: "34",
        gender: "F",
        city_pop: "150000",
        customer_lat: "17.3850",
        customer_long: "78.4867",
        merchant_lat: "17.3920",
        merchant_long: "78.4910",
      });
      setShowOptional(true);
      return;
    }

    if (preset === "burst") {
      setForm({
        transaction_id: generateTxnId(),
        account_id: "ACC1001",
        receiver_id: "ACC2002",
        amount: "900",
        timestamp: getLocalDatetimeInputValue(),
        merchant_category: "misc_net",
        channel: "online",
        customer_age: "28",
        gender: "M",
        city_pop: "420000",
        customer_lat: "17.3850",
        customer_long: "78.4867",
        merchant_lat: "28.6139",
        merchant_long: "77.2090",
      });
      setShowOptional(true);
      return;
    }

    setForm({
      transaction_id: generateTxnId(),
      account_id: "ACC1001",
      receiver_id: "ACC2002",
      amount: "1250",
      timestamp: "2026-10-05T02:15",
      merchant_category: "shopping_net",
      channel: "online",
      customer_age: "26",
      gender: "M",
      city_pop: "850000",
      customer_lat: "17.3850",
      customer_long: "78.4867",
      merchant_lat: "19.0760",
      merchant_long: "72.8777",
    });
    setShowOptional(true);
  };

  const validate = () => {
    if (!form.transaction_id.trim()) return "Transaction ID is required.";
    if (!form.account_id.trim()) return "Account ID is required.";
    if (!form.receiver_id.trim()) return "Receiver ID is required.";
    if (form.receiver_id.trim() === form.account_id.trim()) {
      return "Receiver must be a different account from the sender.";
    }
    const amt = Number(form.amount);
    if (!Number.isFinite(amt) || amt <= 0) return "Amount must be greater than 0.";
    if (!form.timestamp) return "Timestamp is required.";
    // The API rejects times more than a day ahead (allows for time zones).
    if (new Date(form.timestamp).getTime() > Date.now() + 24 * 60 * 60 * 1000) {
      return "Timestamp cannot be in the future.";
    }
    if (!MERCHANT_CATEGORIES.includes(form.merchant_category)) {
      return "Choose a merchant category.";
    }

    if (form.customer_age !== "") {
      const age = Number(form.customer_age);
      if (!Number.isInteger(age) || age < 0 || age > 120) {
        return "Customer age must be a whole number between 0 and 120.";
      }
    }
    if (form.city_pop !== "" && Number(form.city_pop) < 0) {
      return "City population cannot be negative.";
    }
    for (const [label, key, min, max] of [
      ["Customer latitude", "customer_lat", -90, 90],
      ["Merchant latitude", "merchant_lat", -90, 90],
      ["Customer longitude", "customer_long", -180, 180],
      ["Merchant longitude", "merchant_long", -180, 180],
    ]) {
      if (form[key] !== "") {
        const val = Number(form[key]);
        if (!Number.isFinite(val) || val < min || val > max) {
          return `${label} must be between ${min} and ${max}.`;
        }
      }
    }
    return "";
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const validationError = validate();
    if (validationError) {
      setError(validationError);
      return;
    }

    setError("");
    setSubmitting(true);

    const payload = {
      transaction_id: form.transaction_id.trim(),
      account_id: form.account_id.trim(),
      receiver_id: form.receiver_id.trim(),
      amount: Number(form.amount),
      timestamp: form.timestamp.length === 16 ? `${form.timestamp}:00` : form.timestamp,
      merchant_category: form.merchant_category,
      channel: form.channel,
      customer_age: toOptionalNumber(form.customer_age, (v) => parseInt(v, 10)),
      gender: form.gender || null,
      city_pop: toOptionalNumber(form.city_pop, (v) => parseInt(v, 10)),
      customer_lat: toOptionalNumber(form.customer_lat),
      customer_long: toOptionalNumber(form.customer_long),
      merchant_lat: toOptionalNumber(form.merchant_lat),
      merchant_long: toOptionalNumber(form.merchant_long),
    };

    try {
      const scored = await predictFraud(payload);
      setResult(scored);
      setForm((prev) => ({ ...prev, transaction_id: generateTxnId() }));
      if (onScored) onScored(scored);
    } catch (err) {
      setError(formatError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* Left: Scoring Input Studio */}
      <section className="rounded-2xl border border-slate-800/90 bg-slate-900/75 p-6 shadow-xl backdrop-blur-md lg:col-span-7">
        <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-white">Transaction Simulator</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Dispatch a transaction to <span className="font-mono text-cyan-300">/api/v1/predict-fraud</span> and inspect real-time risk telemetry.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setForm(createInitialForm());
              setActiveScenario("");
              setError("");
              setResult(null);
            }}
            className="rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white"
          >
            Reset Form
          </button>
        </div>

        {/* Scenario Cards */}
        <div className="mb-5 grid grid-cols-1 gap-2.5 sm:grid-cols-3">
          {SCENARIOS.map((sc) => {
            const selected = activeScenario === sc.id;
            return (
              <button
                key={sc.id}
                type="button"
                onClick={() => applyPreset(sc.id)}
                className={`rounded-xl border p-3 text-left transition ${
                  selected
                    ? "border-cyan-400/50 bg-cyan-500/10"
                    : `border-slate-800 bg-slate-950/50 ${sc.ring}`
                }`}
              >
                <div className="flex items-center gap-2">
                  <span className={`h-2 w-2 rounded-full ${sc.dot}`} />
                  <span className="text-xs font-semibold text-slate-100">{sc.title}</span>
                </div>
                <p className="mt-1 text-[11px] text-slate-400">{sc.subtitle}</p>
              </button>
            );
          })}
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">
                Transaction ID <span className="text-rose-400">*</span>
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={form.transaction_id}
                  onChange={(e) => updateField("transaction_id", e.target.value)}
                  className={`${INPUT_CLASS} font-mono`}
                  placeholder="TXN0001"
                />
                <button
                  type="button"
                  onClick={() => updateField("transaction_id", generateTxnId())}
                  className="shrink-0 rounded-xl border border-slate-700 bg-slate-800 px-3 text-xs font-semibold text-slate-300 transition hover:bg-slate-700 hover:text-white"
                >
                  New
                </button>
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">
                Amount (USD) <span className="text-rose-400">*</span>
              </label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                value={form.amount}
                onChange={(e) => updateField("amount", e.target.value)}
                className={`${INPUT_CLASS} tabular-nums`}
                placeholder="125.00"
              />
              <p className="mt-1 text-[11px] text-slate-500">
                US dollars: the model was trained on a USD dataset.
              </p>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">
                Sender Account ID <span className="text-rose-400">*</span>
              </label>
              <input
                type="text"
                value={form.account_id}
                onChange={(e) => updateField("account_id", e.target.value)}
                className={INPUT_CLASS}
                placeholder="ACC1001"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">
                Receiver / Merchant ID <span className="text-rose-400">*</span>
              </label>
              <input
                type="text"
                value={form.receiver_id}
                onChange={(e) => updateField("receiver_id", e.target.value)}
                className={INPUT_CLASS}
                placeholder="ACC2002"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">
                Timestamp <span className="text-rose-400">*</span>
              </label>
              <input
                type="datetime-local"
                value={form.timestamp}
                onChange={(e) => updateField("timestamp", e.target.value)}
                className={INPUT_CLASS}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-400">
                  Category <span className="text-rose-400">*</span>
                </label>
                <select
                  required
                  value={form.merchant_category}
                  onChange={(e) => updateField("merchant_category", e.target.value)}
                  className={INPUT_CLASS}
                >
                  {MERCHANT_CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-400">
                  Channel
                </label>
                <select
                  value={form.channel}
                  onChange={(e) => updateField("channel", e.target.value)}
                  className={INPUT_CLASS}
                >
                  {CHANNELS.map((ch) => (
                    <option key={ch} value={ch}>
                      {ch}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/50">
            <button
              type="button"
              onClick={() => setShowOptional((prev) => !prev)}
              className="flex w-full items-center justify-between px-4 py-3 text-left text-xs font-semibold text-slate-300 transition hover:text-white"
            >
              <span>Customer &amp; Geolocation Context (Optional)</span>
              <svg
                className={`h-4 w-4 text-slate-400 transition-transform ${
                  showOptional ? "rotate-180" : ""
                }`}
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth="2"
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
              </svg>
            </button>

            {showOptional && (
              <div className="grid grid-cols-2 gap-3 border-t border-slate-800/80 p-4 sm:grid-cols-4">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Age</label>
                  <input
                    type="number"
                    min="0"
                    max="120"
                    value={form.customer_age}
                    onChange={(e) => updateField("customer_age", e.target.value)}
                    className={INPUT_CLASS}
                    placeholder="34"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Gender</label>
                  <select
                    value={form.gender}
                    onChange={(e) => updateField("gender", e.target.value)}
                    className={INPUT_CLASS}
                  >
                    <option value="">Default</option>
                    <option value="M">M</option>
                    <option value="F">F</option>
                  </select>
                </div>
                <div className="col-span-2">
                  <label className="mb-1 block text-[11px] text-slate-400">City Population</label>
                  <input
                    type="number"
                    min="0"
                    value={form.city_pop}
                    onChange={(e) => updateField("city_pop", e.target.value)}
                    className={INPUT_CLASS}
                    placeholder="150000"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Customer Lat</label>
                  <input
                    type="number"
                    step="any"
                    value={form.customer_lat}
                    onChange={(e) => updateField("customer_lat", e.target.value)}
                    className={INPUT_CLASS}
                    placeholder="17.385"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Customer Long</label>
                  <input
                    type="number"
                    step="any"
                    value={form.customer_long}
                    onChange={(e) => updateField("customer_long", e.target.value)}
                    className={INPUT_CLASS}
                    placeholder="78.4867"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Merchant Lat</label>
                  <input
                    type="number"
                    step="any"
                    value={form.merchant_lat}
                    onChange={(e) => updateField("merchant_lat", e.target.value)}
                    className={INPUT_CLASS}
                    placeholder="19.076"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Merchant Long</label>
                  <input
                    type="number"
                    step="any"
                    value={form.merchant_long}
                    onChange={(e) => updateField("merchant_long", e.target.value)}
                    className={INPUT_CLASS}
                    placeholder="72.8777"
                  />
                </div>
              </div>
            )}
          </div>

          {error && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 via-blue-500 to-cyan-500 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-500/20 transition hover:brightness-110 focus:outline-none focus:ring-2 focus:ring-cyan-400/40 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? (
              <>
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                Evaluating Risk Signals...
              </>
            ) : (
              <>
                <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2.2">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
                Run Fraud Detection Pipeline
              </>
            )}
          </button>
        </form>
      </section>

      {/* Right: Live Risk Telemetry Panel */}
      <aside className="flex flex-col justify-between rounded-2xl border border-slate-800/90 bg-slate-900/75 p-6 shadow-xl backdrop-blur-md lg:col-span-5">
        {!result ? (
          <div className="flex h-full flex-col items-center justify-center py-10 text-center">
            <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-2xl border border-slate-800 bg-slate-950/80 text-cyan-400 shadow-inner">
              <svg className="h-8 w-8" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.6">
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
              </svg>
            </div>
            <h3 className="text-base font-semibold text-white">Live Risk Telemetry</h3>
            <p className="mt-2 max-w-xs text-xs leading-relaxed text-slate-400">
              Pick a preset scenario or customize a transaction on the left to inspect the ensemble Risk Index (<span className="font-mono text-slate-300">R</span>) and all four model signals.
            </p>
            <div className="mt-6 w-full space-y-2 rounded-xl border border-slate-800/80 bg-slate-950/60 p-4 text-left text-xs text-slate-400">
              <div className="flex justify-between">
                <span>Formula</span>
                <span className="font-mono text-slate-200">0.40M + 0.25B + 0.20S + 0.15G</span>
              </div>
              <div className="flex justify-between">
                <span>Live History</span>
                <span className="text-cyan-300">1h burst · 30d ratio · gap</span>
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Scoring Telemetry
              </span>
              <span className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-0.5 font-mono text-xs font-semibold text-cyan-300">
                {result.transaction_id}
              </span>
            </div>

            <RiskGauge
              score={result.risk_score}
              level={result.risk_level}
              action={result.action}
            />

            <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
              {SCORE_COMPONENTS.map((comp) => {
                const value = Number(result.scores?.[comp.key] ?? 0);
                const pct = Math.min(100, Math.max(0, value));
                return (
                  <div key={comp.key}>
                    <div className="mb-1 flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-300">
                        <span className="font-mono font-bold text-white">{comp.key}</span>{" "}
                        {comp.label}{" "}
                        <span className="text-slate-500">({comp.weight})</span>
                      </span>
                      <span className="font-semibold tabular-nums text-white">
                        {value.toFixed(1)}
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className={`h-full rounded-full bg-gradient-to-r transition-all duration-500 ${comp.bar}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="rounded-xl border border-indigo-500/20 bg-indigo-500/5 p-3.5">
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-indigo-300">
                AI Explanation
              </p>
              <p className="text-xs leading-relaxed text-slate-300">{result.summary}</p>
            </div>

            {result.top_drivers?.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {result.top_drivers.map((d) => (
                  <span
                    key={d.feature}
                    className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1 font-mono text-[11px] text-slate-300"
                  >
                    {d.feature}={d.value ?? "—"} ({d.impact >= 0 ? "+" : ""}
                    {d.impact})
                  </span>
                ))}
              </div>
            )}

            <div className="flex flex-wrap gap-2 pt-1">
              {result.risk_level === "Low" && !includeLow ? (
                <button
                  type="button"
                  onClick={onEnableLowAndView}
                  className="w-full rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/20"
                >
                  Auto-approved (Low) — Enable Low Risk &amp; View in Queue →
                </button>
              ) : (
                <button
                  type="button"
                  onClick={onViewAlerts}
                  className="w-full rounded-xl border border-slate-700 bg-slate-800/80 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:bg-slate-800 hover:text-white"
                >
                  View in Alerts Queue →
                </button>
              )}
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
