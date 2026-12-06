import axios from "axios";

// One shared Axios instance for every backend call.
const client = axios.create({
  baseURL: "http://localhost:8000/api/v1",
  timeout: 10000,
  headers: { "Content-Type": "application/json" },
});

export const getAlerts = (params = {}) =>
  client.get("/alerts", { params }).then((res) => res.data);

export const predictFraud = (transaction) =>
  client.post("/predict-fraud", transaction).then((res) => res.data);

export const sendFeedback = (transactionId, label, analystNote = null) =>
  client
    .post("/feedback", {
      transaction_id: transactionId,
      label,
      analyst_note: analystNote,
    })
    .then((res) => res.data);

export const getGraph = (accountId, depth = 1) =>
  client
    .get(`/graph/${encodeURIComponent(accountId)}`, { params: { depth } })
    .then((res) => res.data);

export default client;
