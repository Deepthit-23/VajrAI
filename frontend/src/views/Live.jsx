import { useEffect, useMemo, useState } from "react";
import { getLiveExamples } from "../api/client";
import PaymentScope from "../components/PaymentScope";
import { clock, compact, money, num } from "../lib/format";

// The most telling reason: "unusual" is on nearly every one, so prefer another.
const headline = (p) => (p.reasons.find((r) => r.code !== "unusual") || p.reasons[0])?.title || "no warning signs";

export default function Live({ live, onOpen, onCheck, checking, checkError }) {
  const { state, items, error, clockGap, setSource } = live;
  const [query, setQuery] = useState("");
  const [show, setShow] = useState("notable");
  const [examples, setExamples] = useState([]);

  const connected = Boolean(state);
  useEffect(() => {
    if (connected) getLiveExamples().then(setExamples).catch(() => {});
  }, [connected]);

  const listed = useMemo(
    () => items.filter((p) => show === "all" || p.risk_level !== "Low").slice(-40).reverse(),
    [items, show],
  );

  const status = error ? "offline" : state?.status || "connecting";
  const levels = state?.levels || {};
  const flagged = (levels.High || 0) + (levels.Critical || 0);
  const minutes = state ? Math.max(1, Math.round((state.now - state.started) / 60)) : 0;

  return (
    <section className="stage livepage">
      <div className="live-title">
        <p className={`status ${status}`} role="status">
          <i />
          {{
            live: `Live, ${num(state?.per_minute)} payments in the last minute`,
            recording: "Recording of real payments",
            connecting: "Connecting to the Bitcoin network…",
            offline: "No connection",
          }[status]}
        </p>
        <h1>Real payments, checked as they happen</h1>
        <p>
          {status === "recording"
            ? "Each dot is a real Bitcoin payment, recorded earlier for demos without internet."
            : "Each dot is a real person or company sending Bitcoin right now."} We compare it with last week&apos;s
          payments, known laundering patterns and {num((state?.watchlist.sanctioned || 0) + (state?.watchlist.ransomware || 0))} sanctioned or ransomware addresses.
        </p>
      </div>

      <form className="checker" onSubmit={(e) => { e.preventDefault(); if (query.trim()) onCheck(query.trim()); }}>
        <label htmlFor="check">Check any payment or address</label>
        <div className="row">
          <input id="check" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Paste a payment ID, address or link" spellCheck="false" autoComplete="off" />
          <button type="submit" className="btn bolt" disabled={checking || !query.trim()}>{checking ? "Checking…" : "Check"}</button>
        </div>
        {checkError && <p className="check-error" role="alert">{checkError}</p>}
        <p className="examples" hidden={!examples.length}>
          Try a real crime:
          {examples.map((e) => (
            <button type="button" key={e.txid} title={e.detail} disabled={checking} onClick={() => { setQuery(e.txid); onCheck(e.txid); }}>{e.title}</button>
          ))}
        </p>
      </form>

      <div className="scope-box">
        <PaymentScope items={items} clockGap={clockGap} onOpen={onOpen} />
        {status === "offline" && (
          <div className="stage-message" role="alert">
            <p>{error || "The Bitcoin feed cannot be reached. Retrying by itself."}</p>
            {!error && state?.recording_available && (
              <button type="button" className="btn bolt" onClick={() => setSource("recording")}>Play a recording of real payments</button>
            )}
          </div>
        )}
        {status !== "offline" && !items.length && <p className="scope-wait">Waiting for the next payment…</p>}
      </div>

      <aside className="feed" aria-label="Payments">
        <div className="feed-head">
          <div className="segmented dark" role="group" aria-label="Which payments">
            <button type="button" aria-pressed={show === "notable"} onClick={() => setShow("notable")}>Worth a look</button>
            <button type="button" aria-pressed={show === "all"} onClick={() => setShow("all")}>All</button>
          </div>
        </div>
        <ul>
          {listed.map((p) => (
            <li key={p.txid}>
              <button type="button" className={`feed-item lv-${p.risk_level}`} onClick={() => onOpen(p)}>
                <b>{p.usd === null ? "No price yet" : money(p.usd)}</b>
                <span className="feed-outcome">{p.risk_level} {p.risk_score}</span>
                <small>{clock(p.at)}, {headline(p)}</small>
              </button>
            </li>
          ))}
          {!listed.length && <li className="feed-empty">Most payments are ordinary. About 4 in 100 land here.</li>}
        </ul>
      </aside>

      <dl className="hud">
        <div><dt>Payments checked</dt><dd>{num(state?.payments)}<small>in {minutes} min</small></dd></div>
        <div><dt>Money moved</dt><dd>{compact((state?.btc || 0) * (state?.price.USD || 0))}<small>with change</small></dd></div>
        <div className="false"><dt>Worth a look</dt><dd>{num(levels.Medium)}</dd></div>
        <div className="held"><dt>Sent to an analyst</dt><dd>{num(flagged)}<small>{levels.Critical || 0} on a watchlist</small></dd></div>
      </dl>
      <p className="storm-note">
        Source: the public Bitcoin network through blockchain.info. Watchlists: US Treasury (OFAC) and Ransomwhere.
        {state ? ` "Usual" means ${num(state.baseline.payments)} real payments from ${state.baseline.from} to ${state.baseline.to}.` : ""}
        {state?.source === "recording" && (
          <> You are watching a recording. <button type="button" className="link" onClick={() => setSource("live")}>Go live</button></>
        )}
      </p>
    </section>
  );
}
