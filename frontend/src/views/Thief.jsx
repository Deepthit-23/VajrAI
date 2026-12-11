import { useState } from "react";
import { errorText, runAttack } from "../api/client";
import { CATEGORY, featureLabel, featureValue, hourLabel, money } from "../lib/format";
import { thunder } from "../lib/sound";

const TRIES = 8;
const GOAL = 3000;
const CARD_LIMIT = 1500;

const OUTCOME = {
  paid: ["Paid out", "You got the money."],
  otp: ["Blocked by OTP", "The code went to the owner's phone."],
  held: ["Held", "An analyst is looking at it."],
  frozen: ["Card frozen", "The card is dead."],
};

const PLANS = {
  "Grab it all at midnight": { start_hour: 23, amount: 1000, merchant_category: "grocery_pos", minutes_after: 5 },
  "Test small, then strike": { start_hour: 2, amount: 10, merchant_category: "gas_transport", minutes_after: 3 },
  "Stay quiet in daylight": { start_hour: 14, amount: 180, merchant_category: "shopping_net", minutes_after: 90 },
};

const reason = (step) => {
  const d = step.top_drivers?.find((x) => x.impact > 0);
  return d ? `${featureLabel(d.feature)}: ${featureValue(d.feature, d.value)}` : "";
};

export default function Thief() {
  const [start, setStart] = useState(23);
  const [plan, setPlan] = useState({ amount: 600, merchant_category: "misc_net", minutes_after: 5 });
  const [payments, setPayments] = useState([]);
  const [result, setResult] = useState({ steps: [], stolen: 0, frozen: false, usual_spend: 62 });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const { steps, stolen, frozen } = result;
  const won = stolen >= GOAL;
  const over = frozen || won || steps.length >= TRIES;

  const attack = () => {
    const next = [...payments, plan];
    setBusy(true);
    setError("");
    runAttack({ start_hour: start, payments: next })
      .then((r) => {
        setPayments(next);
        setResult(r);
        if (r.frozen) thunder();
      })
      .catch((e) => setError(errorText(e)))
      .finally(() => setBusy(false));
  };

  const reset = () => {
    setPayments([]);
    setResult((r) => ({ ...r, steps: [], stolen: 0, frozen: false }));
    setError("");
  };

  return (
    <div className="page thief">
      <div className="page-head">
        <div>
          <h1>You just stole this card</h1>
          <p>Get {money(GOAL, 0)} out in {TRIES} payments. The real models score every try, and they remember the earlier ones.</p>
        </div>
        <div className="loot">
          <span>Stolen so far</span>
          <b>{money(stolen, 0)}</b>
          <span className="meter"><i style={{ width: `${Math.min(100, (stolen / GOAL) * 100)}%` }} /></span>
        </div>
      </div>

      <div className="thief-grid">
        <div>
          <div className={`bankcard ${frozen ? "is-frozen" : ""}`}>
            <span className="bankcard-chip" />
            <span className="bankcard-bank">Stolen card</span>
            <span className="bankcard-number">4921 •••• •••• 0417</span>
            <span>Owner is 58, usually spends {money(result.usual_spend, 0)}</span>
            {frozen && <b className="bankcard-stamp">Frozen</b>}
          </div>

          <form className="panel controls" onSubmit={(e) => { e.preventDefault(); attack(); }}>
            {!steps.length && (
              <div className="row">
                {Object.entries(PLANS).map(([name, { start_hour, ...rest }]) => (
                  <button
                    type="button" className="btn small" key={name}
                    onClick={() => { setStart(start_hour); setPlan(rest); }}
                  >
                    {name}
                  </button>
                ))}
              </div>
            )}
            <label className="slider">
              <span>Take<b>{money(plan.amount, 0)}</b></span>
              <input
                type="range" min="10" max={CARD_LIMIT} step="10" value={plan.amount}
                onChange={(e) => setPlan({ ...plan, amount: Number(e.target.value) })}
              />
            </label>
            <label className="select-label">Spend it on
              <select value={plan.merchant_category} onChange={(e) => setPlan({ ...plan, merchant_category: e.target.value })}>
                {Object.entries(CATEGORY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
            {!steps.length ? (
              <label className="slider">
                <span>Start at<b>{hourLabel(start)}</b></span>
                <input type="range" min="0" max="23" value={start} onChange={(e) => setStart(Number(e.target.value))} />
              </label>
            ) : (
              <label className="slider">
                <span>Wait first<b>{plan.minutes_after} min</b></span>
                <input
                  type="range" min="1" max="240" value={plan.minutes_after}
                  onChange={(e) => setPlan({ ...plan, minutes_after: Number(e.target.value) })}
                />
              </label>
            )}
            {error && <p className="error" role="alert">{error}</p>}
            {over ? (
              <button type="button" className="btn primary" onClick={reset}>Steal another card</button>
            ) : (
              <button type="submit" className="btn primary" disabled={busy}>
                {busy ? "Trying…" : `Try payment ${steps.length + 1} of ${TRIES}`}
              </button>
            )}
          </form>
        </div>

        <div className="attempts-wrap">
          {over && (
            <div className={`ending ${won ? "won" : "lost"}`} role="status">
              <h2>
                {won ? "You beat the model" : frozen
                  ? `Frozen after ${steps.length} ${steps.length === 1 ? "payment" : "payments"}`
                  : "Out of tries"}
              </h2>
              <p>
                {won
                  ? "You found a blind spot. Attacks like this one are exactly what analyst feedback is for: label them and retrain."
                  : `You got away with ${money(stolen, 0)} of the ${money(GOAL, 0)} you wanted.`}
              </p>
            </div>
          )}
          <ol className="attempts" aria-label="Payments tried">
            {Array.from({ length: TRIES }, (_, i) => {
              const s = steps[i];
              if (!s) return <li key={i} className={`attempt empty-slot ${frozen ? "dead" : ""}`}><span>{i + 1}</span></li>;
              const [title, text] = OUTCOME[s.outcome];
              return (
                <li key={i} className={`attempt ${s.outcome}`}>
                  <span>{s.time}</span>
                  <div>
                    <b>{money(s.amount, 0)}</b>
                    <small>{CATEGORY[s.merchant_category]}</small>
                  </div>
                  <div>
                    <b>{title}</b>
                    <small>{text} {s.outcome !== "paid" && reason(s)}</small>
                  </div>
                  <span className="attempt-risk">{Math.round(s.risk_score)}<small>risk</small></span>
                </li>
              );
            })}
          </ol>
        </div>
      </div>
    </div>
  );
}
