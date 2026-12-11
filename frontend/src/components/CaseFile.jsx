import { useEffect, useState } from "react";
import { errorText, sendFeedback } from "../api/client";
import {
  ACTION, CATEGORY, LEVEL_COLOR, WEIGHTS, featureLabel, featureValue, isHeld, money,
  overrideReason, when,
} from "../lib/format";
import { speak } from "../lib/sound";
import GraphViewer from "./GraphViewer";

export function Level({ level, dark = false }) {
  return (
    <span className="level">
      <i style={{ background: LEVEL_COLOR[level]?.[dark ? "dark" : "light"] }} />
      {level}
    </span>
  );
}

// SHAP values as bars left and right of a centre line.
export function Drivers({ drivers }) {
  if (!drivers?.length) return <p className="muted">No drivers were saved for this payment.</p>;
  const max = Math.max(...drivers.map((d) => Math.abs(d.impact)), 0.001);
  return (
    <div className="drivers">
      <div className="drivers-head">
        <span>Safer</span>
        <span>More suspicious</span>
      </div>
      {drivers.map((d) => {
        const width = `${(Math.abs(d.impact) / max) * 50}%`;
        const up = d.impact > 0;
        return (
          <div
            className="driver"
            key={d.feature}
            title={`SHAP value ${up ? "+" : ""}${d.impact.toFixed(2)} (log-odds)`}
          >
            <span className="driver-name">
              {featureLabel(d.feature)} <b>{featureValue(d.feature, d.value)}</b>
            </span>
            <span className="driver-track">
              <i
                style={{
                  width,
                  [up ? "left" : "right"]: "50%",
                  background: LEVEL_COLOR[up ? "Critical" : "Low"].light,
                  borderRadius: up ? "0 4px 4px 0" : "4px 0 0 4px",
                }}
              />
            </span>
            <span className="driver-value">{up ? "+" : "−"}{Math.abs(d.impact).toFixed(1)}</span>
          </div>
        );
      })}
    </div>
  );
}

// How the four scores add up to the final one.
export function Recipe({ scores, risk, level }) {
  if (!scores) return null;
  const reason = overrideReason(scores, risk, level);
  return (
    <div className="recipe">
      {WEIGHTS.map(({ key, weight, name, hint }) => (
        <div className="recipe-row" key={key} title={hint}>
          <span>{name}</span>
          <span className="meter"><i style={{ width: `${scores[key]}%` }} /></span>
          <span className="recipe-score">{Math.round(scores[key])}</span>
          <span className="recipe-points">× {weight} = {(scores[key] * weight).toFixed(1)}</span>
        </div>
      ))}
      <div className="recipe-total">
        <span>Risk score</span>
        <b>{Number(risk).toFixed(1)}</b>
      </div>
      {reason && <p className="muted">{reason}</p>}
    </div>
  );
}

function Review({ item, onReviewed }) {
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [changing, setChanging] = useState(false);

  const save = (label) => {
    setSaving(true);
    setMessage("");
    sendFeedback(item.transaction_id, label, note.trim() || null)
      .then(() => {
        setChanging(false);
        setNote("");
        onReviewed(item.transaction_id, label, note.trim() || null);
      })
      .catch((e) => setMessage(errorText(e)))
      .finally(() => setSaving(false));
  };

  if (item.review_label && !changing) {
    return (
      <div className="reviewed">
        <p>
          <b>{item.review_label === "fraud" ? "Confirmed as fraud" : "Marked genuine"}</b>
          {item.review_note ? `: ${item.review_note}` : ""}
        </p>
        <button type="button" className="btn small" onClick={() => setChanging(true)}>
          Change decision
        </button>
      </div>
    );
  }
  return (
    <div className="review">
      <label htmlFor="review-note">Note for the record (optional)</label>
      <input
        id="review-note"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder="Called the customer, card was stolen"
      />
      <div className="row">
        <button type="button" className="btn danger" disabled={saving} onClick={() => save("fraud")}>
          Confirm fraud
        </button>
        <button type="button" className="btn safe" disabled={saving} onClick={() => save("genuine")}>
          Mark genuine
        </button>
        {changing && (
          <button type="button" className="btn quiet" onClick={() => setChanging(false)}>Cancel</button>
        )}
      </div>
      <p className="muted" role="status">
        {message || "Your decision becomes a training label the next time the model is retrained."}
      </p>
    </div>
  );
}

// Everything known about one payment. Used for saved cases and for replayed
// test payments (which come with the true answer instead of a review).
export default function CaseFile({ item, onTerrain, onReviewed, onClose }) {
  const id = item.transaction_id || item.id;
  const replay = item.is_fraud !== undefined;
  const held = isHeld(item.risk_level);

  useEffect(() => () => window.speechSynthesis?.cancel(), [id]);

  const spoken = () => {
    const top = (item.top_drivers || []).filter((d) => d.impact > 0).slice(0, 2)
      .map((d) => `${featureLabel(d.feature)}, ${featureValue(d.feature, d.value)}`);
    speak(
      `Payment of ${money(item.amount, 0)}. Risk ${Math.round(item.risk_score)} out of 100, ${item.risk_level}. ` +
      `${ACTION[item.action]}. ${item.summary || (top.length ? `Main reasons: ${top.join("; ")}.` : "")}`,
    );
  };

  return (
    <article className="casefile">
      <header>
        <div>
          <p className="muted">{id} · {when(item.timestamp || item.created_at, true)}</p>
          <h2>{money(item.amount)}</h2>
          <p>
            {CATEGORY[item.merchant_category] || "Payment"}
            {replay ? `, ${item.merchant}` : ""}
          </p>
        </div>
        <div className="case-score" style={{ "--level": LEVEL_COLOR[item.risk_level].light }}>
          <b>{Math.round(item.risk_score)}</b>
          <span>{item.risk_level}</span>
        </div>
        {onClose && (
          <button type="button" className="close" aria-label="Close case file" onClick={onClose}>×</button>
        )}
      </header>

      <p className="case-action">
        {ACTION[item.action]}
        <span>
          {replay
            ? `${item.card}, ${item.city}, ${item.state}. Customer aged ${item.age}.`
            : `${item.account_id} paid ${item.receiver_id}`}
        </span>
      </p>

      {replay && (
        <p className={`truth ${item.is_fraud === held ? "right" : "wrong"}`}>
          <b>{item.is_fraud ? "This was fraud." : "This was genuine."}</b>{" "}
          {item.is_fraud === held
            ? "VajrAI made the right call."
            : item.is_fraud ? "VajrAI missed it." : "VajrAI raised a false alarm."}
        </p>
      )}

      {item.summary && <p className="summary">{item.summary}</p>}

      <div className="row no-print">
        <button type="button" className="btn small" onClick={() => onTerrain(item)}>Show on the risk terrain</button>
        <button type="button" className="btn small" onClick={spoken}>Read aloud</button>
        <button type="button" className="btn small" onClick={() => window.print()}>Print case file</button>
      </div>

      <section>
        <h3>What pushed the score</h3>
        <Drivers drivers={item.top_drivers} />
      </section>
      <section>
        <h3>How the score adds up</h3>
        <Recipe scores={item.scores} risk={item.risk_score} level={item.risk_level} />
      </section>
      {!replay && (
        <section>
          <h3>Who else is connected</h3>
          <GraphViewer accountId={item.account_id} receiverId={item.receiver_id} />
        </section>
      )}
      {!replay && onReviewed && (
        <section>
          <h3>Your decision</h3>
          <Review key={id} item={item} onReviewed={onReviewed} />
        </section>
      )}
    </article>
  );
}
