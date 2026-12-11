import axios from "axios";

// One shared Axios instance for every backend call.
const client = axios.create({
  baseURL: "http://localhost:8000/api/v1",
  // Scoring may wait for the LLM summary (up to 5 s per provider).
  timeout: 20000,
  headers: { "Content-Type": "application/json" },
});

const data = (res) => res.data;

export const getAlerts = (params = {}) => client.get("/alerts", { params }).then(data);

export const predictFraud = (transaction) =>
  client.post("/predict-fraud", transaction).then(data);

export const sendFeedback = (transactionId, label, analystNote = null) =>
  client
    .post("/feedback", { transaction_id: transactionId, label, analyst_note: analystNote })
    .then(data);

export const getGraph = (accountId, depth = 1) =>
  client.get(`/graph/${encodeURIComponent(accountId)}`, { params: { depth } }).then(data);

// Scoring without saving (backend/app/routers/lab.py)
export const simulate = (input) => client.post("/simulate", input).then(data);
export const getTerrain = (input) => client.post("/terrain", input).then(data);
export const getLabInput = (transactionId) =>
  client.get(`/lab-input/${encodeURIComponent(transactionId)}`).then(data);
export const runAttack = (attack) => client.post("/attack", attack).then(data);

// Held-out test transactions (backend/app/routers/replay.py)
export const getReplayInfo = () => client.get("/replay").then(data);
export const getReplayStream = (offset, limit = 25) =>
  client.get("/replay/stream", { params: { offset, limit } }).then(data);
export const getDuel = (rounds = 8) =>
  client.get("/replay/duel", { params: { rounds } }).then(data);

// Real Bitcoin payments (backend/app/routers/live.py)
export const getLive = (after = 0) => client.get("/live", { params: { after } }).then(data);
export const setLiveSource = (source) => client.post("/live/source", { source }).then(data);
export const getLiveExamples = () => client.get("/live/examples").then(data);
export const getLiveCases = () => client.get("/live/cases").then(data);
export const checkLedger = (q) => client.get("/live/check", { params: { q }, timeout: 60000 }).then(data);
export const reviewLive = (txid, label = null, note = null) =>
  client.post("/live/review", { txid, label, note }, { timeout: 60000 }).then(data);

// Real card payments with known answers (backend/app/routers/cards.py)
export const getCards = () => client.get("/cards").then(data);
export const getCard = (id) => client.get(`/cards/${id}`).then(data);
export const getDecay = () => client.get("/cards/decay").then(data);

export function errorText(err) {
  const detail = err?.response?.data?.detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => `${d.loc?.slice(-1)[0] || "field"}: ${d.msg}`).join("; ");
  }
  if (typeof detail === "string") return detail;
  return "The scoring server did not answer. Is the backend running on port 8000?";
}

export default client;
