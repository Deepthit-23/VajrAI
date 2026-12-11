import { useMemo, useState } from "react";
import CaseFile, { Level } from "../components/CaseFile";
import LiveCases from "./LiveCases";
import { ACTION, CATEGORY, LEVELS, money, when } from "../lib/format";

const REVIEW = { waiting: "Waiting", reviewed: "Reviewed", all: "All" };
const SORTS = {
  newest: ["Newest first", () => 0],
  risk: ["Highest risk first", (a, b) => b.risk_score - a.risk_score],
  amount: ["Largest amount first", (a, b) => b.amount - a.amount],
};

// A cell that starts with = + - or @ would run as a formula in Excel.
const csvCell = (v) => {
  const s = String(v ?? "");
  return `"${(/^[=+\-@]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`;
};

function downloadCsv(rows) {
  const columns = ["transaction_id", "timestamp", "account_id", "receiver_id", "merchant_category",
    "amount", "risk_score", "risk_level", "action", "review_label", "review_note", "summary"];
  const text = [columns.join(","), ...rows.map((r) => columns.map((c) => csvCell(r[c])).join(","))].join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["﻿", text], { type: "text/csv" }));
  link.download = "vajrai-cases.csv";
  link.click();
  URL.revokeObjectURL(link.href);
}

export default function Cases({ desk, setDesk, onCheck, ...card }) {
  return (
    <div className="page cases">
      <div className="segmented desk-tabs" role="group" aria-label="Queue">
        <button type="button" aria-pressed={desk === "live"} onClick={() => setDesk("live")}>Real Bitcoin payments</button>
        <button type="button" aria-pressed={desk === "cards"} onClick={() => setDesk("cards")}>Card payments you enter</button>
      </div>
      {desk === "live" ? <LiveCases onCheck={onCheck} /> : <CardCases {...card} />}
    </div>
  );
}

function CardCases({ cases, offline, loading, selectedId, onSelect, onScore, onTerrain, onReviewed, onReload }) {
  const [review, setReview] = useState("waiting");
  const [level, setLevel] = useState("flagged");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("newest");

  const flagged = cases.filter((c) => c.risk_level !== "Low");
  const waiting = flagged.filter((c) => !c.review_label);
  const atStake = waiting.reduce((sum, c) => sum + c.amount, 0);

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return cases
      .filter((c) => (level === "flagged" ? c.risk_level !== "Low" : level === "any" || c.risk_level === level))
      .filter((c) => review === "all" || Boolean(c.review_label) === (review === "reviewed"))
      .filter((c) => !q || `${c.transaction_id} ${c.account_id} ${c.receiver_id}`.toLowerCase().includes(q))
      .sort(SORTS[sort][1]);
  }, [cases, level, review, search, sort]);

  // Keep showing a chosen case even after a decision moves it out of the list.
  const selected = cases.find((c) => c.transaction_id === selectedId) || rows[0];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{waiting.length} {waiting.length === 1 ? "case" : "cases"} waiting, {money(atStake, 0)} at stake</h1>
          <p>Payments typed into the form and scored by the card model. Your decisions become training labels.</p>
        </div>
        <div className="row">
          <button type="button" className="btn" disabled={!rows.length} onClick={() => downloadCsv(rows)}>Export CSV</button>
          <button type="button" className="btn primary" onClick={onScore}>Score a payment</button>
        </div>
      </div>

      {offline && (
        <p className="notice" role="alert">
          <span>The scoring server is not running. This page will reconnect by itself. Start it with <code>uvicorn backend.app.main:app</code>.</span>
          <button type="button" className="btn small" onClick={onReload}>Try again</button>
        </p>
      )}

      <div className="filters">
        <div className="segmented" role="group" aria-label="Review status">
          {Object.entries(REVIEW).map(([key, label]) => (
            <button type="button" key={key} aria-pressed={review === key} onClick={() => setReview(key)}>{label}</button>
          ))}
        </div>
        <input
          type="search" aria-label="Search cases" placeholder="Search by ID or account"
          value={search} onChange={(e) => setSearch(e.target.value)}
        />
        <select aria-label="Risk level" value={level} onChange={(e) => setLevel(e.target.value)}>
          <option value="flagged">Flagged only</option>
          <option value="any">Every level</option>
          {[...LEVELS].reverse().map((l) => <option key={l}>{l}</option>)}
        </select>
        <select aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value)}>
          {Object.entries(SORTS).map(([key, [label]]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </div>

      <div className="desk">
        <ul className="caselist" aria-label="Cases">
          {rows.map((c) => (
            <li key={c.transaction_id}>
              <button
                type="button" aria-current={selected?.transaction_id === c.transaction_id}
                onClick={() => onSelect(c.transaction_id)}
              >
                <b className="caselist-amount">{money(c.amount)}</b>
                <Level level={c.risk_level} />
                <span className="caselist-what">
                  {CATEGORY[c.merchant_category] || "Payment"}
                  <small>{c.account_id}, {when(c.timestamp || c.created_at)}</small>
                </span>
                <small className="caselist-state">
                  {c.review_label ? (c.review_label === "fraud" ? "Fraud confirmed" : "Genuine") : ACTION[c.action]}
                </small>
              </button>
            </li>
          ))}
          {!rows.length && (
            <li className="empty">
              {loading ? "Loading cases…" : cases.length
                ? "Nothing matches these filters."
                : "No payments scored yet. Score one to open the first case."}
            </li>
          )}
        </ul>
        <div className="desk-file">
          {selected ? (
            <CaseFile item={selected} onTerrain={onTerrain} onReviewed={offline ? null : onReviewed} />
          ) : (
            <p className="empty">Choose a case to see why it was flagged.</p>
          )}
        </div>
      </div>
    </>
  );
}
