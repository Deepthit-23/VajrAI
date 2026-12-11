import { useCallback, useEffect, useState } from "react";
import { errorText, getLiveCases } from "../api/client";
import { Level } from "../components/CaseFile";
import LiveFile from "../components/LiveFile";
import { btc, dayTime, money } from "../lib/format";

const REVIEW = { waiting: "Waiting", reviewed: "Reviewed", all: "All" };
const DECISION = { suspicious: "Suspicious", cleared: "Cleared" };

// The review queue for real payments: everything the live feed flagged.
export default function LiveCases({ onCheck }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [review, setReview] = useState("waiting");
  const [chosen, setChosen] = useState(null);

  const load = useCallback(() => getLiveCases()
    .then((r) => {
      setRows(r);
      setError("");
    })
    .catch((err) => setError(errorText(err))), []);
  useEffect(() => {
    load();
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, [load]);

  const all = rows || [];
  const waiting = all.filter((r) => !r.review_label).length;
  const list = all.filter((r) => review === "all" || Boolean(r.review_label) === (review === "reviewed"));
  const selected = all.find((r) => r.txid === chosen) || list[0];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{waiting} real {waiting === 1 ? "payment" : "payments"} waiting for a decision</h1>
          <p>The live feed saves every High and Critical payment here. New ones appear by themselves.</p>
        </div>
      </div>
      {error && (
        <p className="notice" role="alert">
          <span>{error}</span>
          <button type="button" className="btn small" onClick={load}>Try again</button>
        </p>
      )}
      <div className="filters live-filters">
        <div className="segmented" role="group" aria-label="Review status">
          {Object.entries(REVIEW).map(([key, name]) => (
            <button type="button" key={key} aria-pressed={review === key} onClick={() => setReview(key)}>{name}</button>
          ))}
        </div>
      </div>
      <div className="desk">
        <ul className="caselist" aria-label="Real payments to review">
          {list.map((r) => (
            <li key={r.txid}>
              <button type="button" aria-current={selected?.txid === r.txid} onClick={() => setChosen(r.txid)}>
                <b className="caselist-amount">{r.usd === null ? btc(r.btc) : money(r.usd)}</b>
                <Level level={r.risk_level} />
                <span className="caselist-what">
                  {r.reasons[0]?.title || "Saved by an analyst"}
                  <small>{dayTime(r.at)}</small>
                </span>
                <small className="caselist-state">{DECISION[r.review_label] || "Waiting"}</small>
              </button>
            </li>
          ))}
          {!list.length && (
            <li className="empty">
              {rows === null && !error ? "Loading…"
                : "Nothing here yet. About 1 payment in 1,000 reaches High. Keep the live page open, or check a payment yourself and save a decision."}
            </li>
          )}
        </ul>
        <div className="desk-file">
          {selected ? (
            <LiveFile
              key={selected.txid} item={selected} onCheck={onCheck}
              onReviewed={() => {
                setChosen(selected.txid);
                load();
              }}
            />
          ) : <p className="empty">Choose a payment to see why it was flagged.</p>}
        </div>
      </div>
    </>
  );
}
