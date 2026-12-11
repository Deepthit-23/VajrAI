import { useState } from "react";
import { errorText, predictFraud } from "../api/client";
import { CATEGORY } from "../lib/format";

const pad = (n) => String(n).padStart(2, "0");
const newId = () => `TXN${Date.now().toString(36).toUpperCase()}`;

// A local date and time for <input type="datetime-local">.
function localTime(daysAgo, hour, minute) {
  const d = new Date();
  d.setDate(d.getDate() - daysAgo);
  if (hour !== undefined) d.setHours(hour, minute);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

const blank = () => ({
  transaction_id: newId(), account_id: "ACC1001", receiver_id: "SHOP2002", amount: "125",
  timestamp: localTime(0), merchant_category: "shopping_net", channel: "online",
  customer_age: "", gender: "", city_pop: "",
  customer_lat: "", customer_long: "", merchant_lat: "", merchant_long: "",
});

const PRESETS = {
  "Weekday groceries": () => ({
    account_id: "ACC1004", receiver_id: "GROCER_12", amount: "45", timestamp: localTime(1, 14, 30),
    merchant_category: "grocery_pos", channel: "pos", customer_age: "34", gender: "F",
  }),
  "Late-night online spree": () => ({
    account_id: "ACC1009", receiver_id: "WEBSHOP_7", amount: "1050", timestamp: localTime(1, 23, 15),
    merchant_category: "shopping_net", channel: "online", customer_age: "61", gender: "F",
  }),
  "Cloned card at a till": () => ({
    account_id: "ACC1015", receiver_id: "GROCER_88", amount: "320", timestamp: localTime(1, 1, 40),
    merchant_category: "grocery_pos", channel: "pos", customer_age: "70", gender: "M",
  }),
};

const NUMBERS = [
  ["customer_age", "Customer age", 0, 120, 1], ["city_pop", "City population", 0, undefined, 1],
  ["customer_lat", "Customer latitude", -90, 90, "any"], ["customer_long", "Customer longitude", -180, 180, "any"],
  ["merchant_lat", "Merchant latitude", -90, 90, "any"], ["merchant_long", "Merchant longitude", -180, 180, "any"],
];

// Sends a payment through the full live pipeline and saves it as a case.
export default function ScoreForm({ onScored, onClose }) {
  const [form, setForm] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (name) => (e) => setForm((p) => ({ ...p, [name]: e.target.value }));

  const submit = (e) => {
    e.preventDefault();
    if (form.account_id.trim() === form.receiver_id.trim()) {
      setError("The sender and the receiver must be different accounts.");
      return;
    }
    const payload = { ...form, amount: Number(form.amount), gender: form.gender || null };
    NUMBERS.forEach(([name]) => {
      payload[name] = form[name] === "" ? null : Number(form[name]);
    });
    setBusy(true);
    setError("");
    predictFraud(payload)
      .then((result) => onScored(result))
      .catch((err) => setError(errorText(err)))
      .finally(() => setBusy(false));
  };

  return (
    <form className="scoreform" onSubmit={submit}>
      <header>
        <h2>Score a payment</h2>
        <button type="button" className="close" aria-label="Close form" onClick={onClose}>×</button>
      </header>
      <p className="muted">Runs the full pipeline and saves the result as a case. Amounts are in US dollars.</p>
      <div className="row">
        {Object.entries(PRESETS).map(([name, make]) => (
          <button
            type="button" className="btn small" key={name}
            onClick={() => setForm({ ...blank(), ...make() })}
          >
            {name}
          </button>
        ))}
      </div>
      <div className="fields">
        <label>Amount (USD)
          <input required type="number" min="0.01" step="0.01" value={form.amount} onChange={set("amount")} />
        </label>
        <label>Type of purchase
          <select value={form.merchant_category} onChange={set("merchant_category")}>
            {Object.entries(CATEGORY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label>Paid from
          <input required value={form.account_id} onChange={set("account_id")} />
        </label>
        <label>Paid to
          <input required value={form.receiver_id} onChange={set("receiver_id")} />
        </label>
        <label>Date and time
          <input required type="datetime-local" value={form.timestamp} onChange={set("timestamp")} />
        </label>
        <label>Transaction ID
          <input required value={form.transaction_id} onChange={set("transaction_id")} />
        </label>
      </div>
      <details>
        <summary>Customer and location details (optional)</summary>
        <div className="fields">
          <label>Gender
            <select value={form.gender} onChange={set("gender")}>
              <option value="">Not given</option>
              <option value="F">F</option>
              <option value="M">M</option>
            </select>
          </label>
          <label>Channel
            <select value={form.channel} onChange={set("channel")}>
              {["online", "pos", "atm", "mobile"].map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          {NUMBERS.map(([name, label, min, max, step]) => (
            <label key={name}>{label}
              <input type="number" min={min} max={max} step={step} value={form[name]} onChange={set(name)} />
            </label>
          ))}
        </div>
      </details>
      {error && <p className="error" role="alert">{error}</p>}
      <button type="submit" className="btn primary" disabled={busy}>
        {busy ? "Scoring…" : "Score this payment"}
      </button>
    </form>
  );
}
