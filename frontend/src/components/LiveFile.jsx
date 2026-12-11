import { useState } from "react";
import { errorText, reviewLive } from "../api/client";
import { ADVICE, LEVEL_COLOR, btc, clock, dayTime, money, num, rupees, short } from "../lib/format";
import { Level } from "./CaseFile";

const DECISION = { suspicious: "Marked suspicious", cleared: "Cleared" };

function Parties({ title, side, onCheck }) {
  return (
    <div>
      <h4>{num(side.count)} {side.count === 1 ? title : `${title}s`}</h4>
      <ul>
        {side.top.slice(0, 6).map((p) => (
          <li key={p.address} className={p.watchlist ? "listed" : ""}>
            {p.address.includes(" ") ? <span>{p.address}</span> : (
              <button type="button" title={`Check ${p.address}`} onClick={() => onCheck(p.address)}>{short(p.address)}</button>
            )}
            <b>{btc(p.btc)}</b>
            {p.watchlist && <small>{p.watchlist}</small>}
          </li>
        ))}
        {side.count > 6 && <li className="muted">and {num(side.count - 6)} more</li>}
      </ul>
    </div>
  );
}

// Everything known about one real payment, and the analyst's decision.
export default function LiveFile({ item, onClose, onCheck, onReviewed }) {
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [decided, setDecided] = useState(null);
  const [editing, setEditing] = useState(false);
  const label = decided?.label || item.review_label;
  const kept = decided ? decided.note : item.review_note;
  const total = item.reasons.reduce((s, r) => s + r.points, 0);

  const decide = (value) => {
    setSaving(true);
    setError("");
    reviewLive(item.txid, value, note.trim() || null)
      .then(() => {
        setDecided({ label: value, note: note.trim() || null });
        setEditing(false);
        onReviewed?.();
      })
      .catch((err) => setError(errorText(err)))
      .finally(() => setSaving(false));
  };

  return (
    <article className="casefile livefile" style={{ "--level": LEVEL_COLOR[item.risk_level].light }}>
      <header>
        <div>
          <Level level={item.risk_level} />
          <h2>{item.usd === null ? btc(item.btc) : money(item.usd)}</h2>
          <p className="muted">
            {btc(item.btc)}{item.inr ? `, ${rupees(item.inr)}` : ""}
            {item.confirmed && item.usd !== null ? ", valued on the day" : ""}
          </p>
        </div>
        <div className="case-score"><b>{item.risk_score}</b><span>of 100</span></div>
        {onClose && <button type="button" className="close no-print" aria-label="Close" onClick={onClose}>×</button>}
      </header>

      <p className="case-action">
        {ADVICE[item.risk_level]}
        <span>
          {item.confirmed
            ? `Confirmed ${dayTime(item.at)}, block ${num(item.block)}`
            : `Broadcast ${Date.now() / 1000 - item.at > 80000 ? dayTime(item.at) : `at ${clock(item.at)}`}, not yet in a block when we checked`}
        </span>
      </p>

      <section>
        <h3>Why this score</h3>
        {item.reasons.length ? (
          <ul className="reasons">
            {item.reasons.map((r) => (
              <li key={r.title + r.detail}>
                <b>+{r.points}</b>
                <div>{r.title}<small>{r.detail}</small></div>
              </li>
            ))}
          </ul>
        ) : (
          <p>No warning signs. Its size and shape are like most recent payments.</p>
        )}
        {total > 100 && <p className="muted">The score stops at 100.</p>}
        {!item.watchlist_hits.length && item.reasons.length > 0 && (
          <p className="muted">These are signs to check, not proof of a crime. Neither side is on a watchlist.</p>
        )}
        {item.parents_checked !== undefined && (
          <p className="muted">
            Also looked one step back, at {item.parents_checked} {item.parents_checked === 1 ? "payment" : "payments"} that funded the sender.
          </p>
        )}
      </section>

      <section>
        <h3>Where the money went</h3>
        <div className="flow">
          <Parties title="sender" side={item.senders} onCheck={onCheck} />
          <i aria-hidden="true">→</i>
          <Parties title="receiver" side={item.receivers} onCheck={onCheck} />
        </div>
        {item.fee_usd !== null && <p className="muted">Network fee {money(item.fee_usd)}. Choose an address to see its history.</p>}
      </section>

      <section>
        <h3>Check it yourself</h3>
        <p className="txid">{item.txid}</p>
        <div className="row no-print">
          <a className="btn small" href={`https://blockstream.info/tx/${item.txid}`} target="_blank" rel="noreferrer">Open on the public ledger</a>
          <button type="button" className="btn small" onClick={() => navigator.clipboard.writeText(item.txid)}>Copy ID</button>
          <button type="button" className="btn small" onClick={() => window.print()}>Print</button>
        </div>
      </section>

      <section className="no-print">
        <h3>Your decision</h3>
        {label && !editing ? (
          <div className="reviewed">
            <p><b>{DECISION[label]}</b>{kept ? `: ${kept}` : ""}</p>
            <button type="button" className="btn small" onClick={() => { setNote(kept || ""); setEditing(true); }}>Change decision</button>
          </div>
        ) : (
          <div className="review">
            <input aria-label="Note" placeholder="Note (optional)" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
            <div className="row">
              <button type="button" className="btn danger" disabled={saving} onClick={() => decide("suspicious")}>Mark suspicious</button>
              <button type="button" className="btn safe" disabled={saving} onClick={() => decide("cleared")}>Clear it</button>
            </div>
          </div>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </section>
    </article>
  );
}
