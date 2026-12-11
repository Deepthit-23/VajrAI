// Labels, colours and number formats shared by every screen.

export const LEVELS = ["Low", "Medium", "High", "Critical"];

// light = on white panels, dark = on the storm-coloured stage
export const LEVEL_COLOR = {
  Low: { light: "#2a9d78", dark: "#3fbf95" },
  Medium: { light: "#dba800", dark: "#ffd84a" },
  High: { light: "#e2560f", dark: "#ff7a2e" },
  Critical: { light: "#b3123f", dark: "#f0305c" },
};

export const ACTION = {
  auto_approve: "Approved",
  otp_verification: "Asked for OTP",
  analyst_review: "Held for review",
  freeze_account: "Account frozen",
};

export const CATEGORY = {
  grocery_pos: "Groceries, in store",
  grocery_net: "Groceries, online",
  shopping_pos: "Shopping, in store",
  shopping_net: "Shopping, online",
  misc_pos: "Other, in store",
  misc_net: "Other, online",
  gas_transport: "Fuel and transport",
  food_dining: "Food and dining",
  entertainment: "Entertainment",
  health_fitness: "Health and fitness",
  home: "Home",
  kids_pets: "Kids and pets",
  personal_care: "Personal care",
  travel: "Travel",
};

const FEATURE = {
  amount: "Amount",
  merchant_category: "Type of purchase",
  amount_to_avg_ratio_30d: "Compared with usual spend",
  amount_to_avg_ratio: "Compared with usual spend",
  is_night: "Night-time",
  hour: "Hour of the day",
  day_of_week: "Day of the week",
  distance_km: "Distance to merchant",
  txn_count_1h: "Payments in the last hour",
  txn_count_last_1h: "Payments in the last hour",
  time_delta_seconds: "Time since last payment",
  age: "Customer age",
  gender: "Customer gender",
  city_pop: "City population",
};

export const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export const isHeld = (level) => level === "High" || level === "Critical";

export function money(value, digits) {
  const v = Number(value) || 0;
  const d = digits ?? (Math.abs(v) >= 1000 ? 0 : 2);
  return v.toLocaleString("en-US", {
    style: "currency", currency: "USD", minimumFractionDigits: d, maximumFractionDigits: d,
  });
}

export const num = (v) => Number(v || 0).toLocaleString("en-US");

export function hourLabel(h) {
  if (h === 0) return "midnight";
  if (h === 12) return "noon";
  return h < 12 ? `${h} am` : `${h - 12} pm`;
}

export function duration(seconds) {
  const s = Number(seconds) || 0;
  if (s < 90) return `${Math.round(s)} sec`;
  if (s < 5400) return `${Math.round(s / 60)} min`;
  if (s < 172800) return `${Math.round(s / 3600)} hours`;
  return `${Math.round(s / 86400)} days`;
}

export function when(iso, withYear = false) {
  if (!iso) return "";
  const d = new Date(String(iso).replace(" ", "T"));
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString("en-GB", {
    day: "numeric", month: "short", ...(withYear ? { year: "numeric" } : {}),
    hour: "2-digit", minute: "2-digit",
  });
}

export const featureLabel = (f) =>
  FEATURE[f] || (f?.startsWith("category_") ? "Type of purchase" : String(f).replace(/_/g, " "));

export function featureValue(f, v) {
  if (v === null || v === undefined || v === "") return "";
  if (f === "amount" || f === "amt") return money(v);
  if (f === "merchant_category") return CATEGORY[v] || v;
  if (f.startsWith("amount_to_avg_ratio")) return `${Number(v).toFixed(1)}×`;
  if (f === "is_night") return Number(v) ? "yes" : "no";
  if (f === "hour") return hourLabel(Number(v));
  if (f === "day_of_week") return DAYS[Number(v)] || v;
  if (f === "distance_km") return `${Math.round(v)} km`;
  if (f === "time_delta_seconds") return duration(v);
  if (f === "gender") return typeof v === "number" ? (v ? "M" : "F") : v;
  if (f === "city_pop") return num(Math.round(v));
  return typeof v === "number" && !Number.isInteger(v) ? v.toFixed(2) : String(v);
}

export const WEIGHTS = [
  { key: "M", weight: 0.6, name: "Fraud model", hint: "XGBoost, trained on labelled fraud" },
  { key: "B", weight: 0.2, name: "Unusualness", hint: "Isolation Forest, trained on normal payments only" },
  { key: "S", weight: 0.15, name: "Speed", hint: "Bursts of payments and sudden jumps in amount" },
  { key: "G", weight: 0.05, name: "Network", hint: "Who else has been paying this receiver" },
];

// Same override rules as ml/risk.py. Explains why a level can be higher than its score.
export function overrideReason(scores, riskScore, level) {
  const band = riskScore <= 30 ? 0 : riskScore <= 60 ? 1 : riskScore <= 85 ? 2 : 3;
  if (!scores || LEVELS.indexOf(level) <= band) return "";
  if (level === "Critical") {
    return `Raised to Critical: the fraud model is over 90 and the payment is also ${
      scores.B >= 80 ? "highly unusual" : "part of a fast burst"
    }.`;
  }
  return "Raised to High: the fraud model alone is past its alarm line of 57.";
}

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// Turn a replayed payment or a saved case into the what-if form's input.
export function toLabInput(item) {
  const d = new Date(String(item.timestamp || item.created_at).replace(" ", "T"));
  const driver = (name) => item.top_drivers?.find((x) => x.feature === name)?.value;
  const ratio = item.amount_to_avg_ratio_30d ?? driver("amount_to_avg_ratio_30d");
  const count = item.txn_count_1h ?? driver("txn_count_1h") ?? 1;
  const gap = item.time_delta_seconds ?? driver("time_delta_seconds");
  return {
    amount: item.amount,
    hour: Number.isNaN(d.getTime()) ? 12 : d.getHours(),
    day_of_week: Number.isNaN(d.getTime()) ? 2 : (d.getDay() + 6) % 7,
    merchant_category: item.merchant_category || "shopping_net",
    customer_age: Math.round(item.age ?? item.customer_age ?? driver("age") ?? 35),
    gender: item.gender || "F",
    city_pop: item.city_pop ?? 50000,
    distance_km: item.distance_km ?? driver("distance_km") ?? 75,
    usual_spend: ratio ? clamp(item.amount / ratio, 1, 50000) : 70,
    payments_last_hour: clamp(count - 1, 0, 50),
    minutes_since_last: gap === undefined ? 600 : clamp(gap / 60, 0, 43200),
    graph_score: item.graph_score ?? item.scores?.G ?? 0,
  };
}

// --- real Bitcoin payments ---
export const btc = (v) => `${Number(v || 0).toLocaleString("en-US", { maximumFractionDigits: v >= 1 ? 3 : 6 })} BTC`;
export const rupees = (v) => Number(v || 0).toLocaleString("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
export const short = (id) => (id && id.length > 20 ? `${id.slice(0, 8)}…${id.slice(-6)}` : id);
export const compact = (v) => Number(v || 0).toLocaleString("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 1 });
export const clock = (seconds) => new Date(seconds * 1000).toLocaleTimeString("en-GB");
export const dayTime = (seconds) => new Date(seconds * 1000).toLocaleString("en-GB", {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
});
// What a level means for a live payment. Nobody froze anything: this is advice.
export const ADVICE = {
  Low: "Nothing to look at",
  Medium: "Worth a look",
  High: "Review by an analyst",
  Critical: "Stop and report",
};
