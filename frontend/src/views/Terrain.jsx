import { useEffect, useRef, useState } from "react";
import { errorText, getTerrain, simulate } from "../api/client";
import { Drivers, Recipe } from "../components/CaseFile";
import TerrainCanvas from "../components/TerrainCanvas";
import { ACTION, CATEGORY, LEVEL_COLOR, hourLabel, isHeld, money } from "../lib/format";

export const START = {
  amount: 980, hour: 23, day_of_week: 2, merchant_category: "shopping_net", customer_age: 58,
  gender: "F", city_pop: 42000, distance_km: 75, usual_spend: 60, payments_last_hour: 0,
  minutes_since_last: 840,
};

// Amounts run from $1 to $5,000 on a log scale, so small ones are easy to set too.
const toSlider = (amount) => Math.round((Math.log(Math.max(1, amount)) / Math.log(5000)) * 1000);
const fromSlider = (v) => {
  const a = 5000 ** (v / 1000);
  return a < 20 ? Math.round(a * 2) / 2 : Math.round(a);
};

function flipText({ field, value, others }, input) {
  switch (field) {
    case "amount": return `${value < input.amount ? "Lower" : "Raise"} the amount to ${money(value, 0)}`;
    case "hour": return `Make it at ${hourLabel(value)}`;
    case "merchant_category":
      return `Buy from “${CATEGORY[value]}” instead${others > 1 ? ` (${others - 1} other types also work)` : ""}`;
    case "payments_last_hour": return `Have ${value} other ${value === 1 ? "payment" : "payments"} in the last hour`;
    case "usual_spend": return `Usually spend ${money(value, 0)} per payment`;
    case "customer_age": return `Be ${value} years old`;
    default: return `${field}: ${value}`;
  }
}

function Slider({ label, text, value, ...rest }) {
  return (
    <label className="slider">
      <span>{label}<b>{text}</b></span>
      <input type="range" value={value} {...rest} />
    </label>
  );
}

export default function Terrain({ input, setInput, source }) {
  const [surface, setSurface] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const wanted = useRef({ surface: 0, result: 0 });
  const set = (changes) => setInput((p) => ({ ...p, ...changes }));

  // The landscape does not depend on the hour or the amount: those are its axes.
  const { hour, amount, ...shape } = input;
  const shapeKey = JSON.stringify(shape);

  useEffect(() => {
    const ticket = ++wanted.current.surface;
    const timer = setTimeout(() => {
      getTerrain(input)
        .then((s) => ticket === wanted.current.surface && setSurface(s))
        .catch((e) => ticket === wanted.current.surface && setError(errorText(e)));
    }, 120);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shapeKey, attempt]);

  useEffect(() => {
    const ticket = ++wanted.current.result;
    const timer = setTimeout(() => {
      simulate(input)
        .then((r) => {
          if (ticket !== wanted.current.result) return;
          setResult(r);
          setError("");
        })
        .catch((e) => ticket === wanted.current.result && setError(errorText(e)));
    }, 90);
    return () => clearTimeout(timer);
  }, [input, attempt]);

  const held = result && isHeld(result.risk_level);

  return (
    <div className="page terrain">
      <div className="page-head">
        <div>
          <h1>Walk through the model&apos;s mind</h1>
          <p>
            Height is risk. Every point is a real score for that hour and amount, so you can see the cliffs
            where a normal payment turns into a suspected fraud.
          </p>
        </div>
        {source && <p className="source">Started from {source}</p>}
      </div>

      {error && (
        <p className="notice" role="alert">
          <span>{error}</span>
          <button type="button" className="btn small" onClick={() => setAttempt(attempt + 1)}>Try again</button>
        </p>
      )}

      <div className="terrain-grid">
        <form className="panel controls" onSubmit={(e) => e.preventDefault()}>
          <Slider
            label="Amount" text={money(amount, amount < 20 ? 2 : 0)} value={toSlider(amount)} min="0" max="1000"
            onChange={(e) => set({ amount: fromSlider(Number(e.target.value)) })}
          />
          <Slider
            label="Hour" text={hourLabel(hour)} value={hour} min="0" max="23"
            onChange={(e) => set({ hour: Number(e.target.value) })}
          />
          <label className="select-label">Type of purchase
            <select value={input.merchant_category} onChange={(e) => set({ merchant_category: e.target.value })}>
              {Object.entries(CATEGORY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <Slider
            label="Customer usually spends" text={money(input.usual_spend, 0)} value={Math.min(500, input.usual_spend)}
            min="5" max="500" step="5" onChange={(e) => set({ usual_spend: Number(e.target.value) })}
          />
          <Slider
            label="Payments in the last hour" text={input.payments_last_hour} value={Math.min(10, input.payments_last_hour)}
            min="0" max="10" onChange={(e) => set({ payments_last_hour: Number(e.target.value) })}
          />
          <Slider
            label="Customer age" text={input.customer_age} value={Math.max(18, input.customer_age)} min="18" max="95"
            onChange={(e) => set({ customer_age: Number(e.target.value) })}
          />
          <button type="button" className="btn small" onClick={() => setInput(START)}>Reset</button>
        </form>

        <div className="stage terrain-stage">
          <TerrainCanvas
            data={surface} hour={hour} amount={amount} score={result?.risk_score} level={result?.risk_level}
            onPick={(h, a) => set({ hour: h, amount: a })}
          />
          <p className="terrain-hint">Drag to turn. Click the surface to move the payment.</p>
        </div>
      </div>

      {result && (
        <div className="terrain-facts">
          <section className="panel verdict" style={{ "--level": LEVEL_COLOR[result.risk_level].light }}>
            <h2><b>{Math.round(result.risk_score)}</b> {result.risk_level}</h2>
            <p>{ACTION[result.action]}</p>
            <Recipe scores={result.scores} risk={result.risk_score} level={result.risk_level} />
          </section>
          <section className="panel">
            <h3>{held ? "One change that would let it through" : "One change that would get it held"}</h3>
            {result.flips.length ? (
              <ul className="flips">
                {result.flips.map((f) => (
                  <li key={f.field}>
                    <button type="button" onClick={() => set({ [f.field]: f.value })}>
                      <span>{flipText(f, input)}</span>
                      <small>{Math.round(f.risk_score)}, {f.risk_level}</small>
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">No single change flips this decision. It would take two or more together.</p>
            )}
          </section>
          <section className="panel">
            <h3>What pushed the score</h3>
            <Drivers drivers={result.top_drivers} />
          </section>
        </div>
      )}
    </div>
  );
}
