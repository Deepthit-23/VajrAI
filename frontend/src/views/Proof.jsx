import { useEffect, useRef, useState } from "react";
import Decay from "../components/Decay";
import { getCards } from "../api/client";
import { CATEGORY, LEVELS, LEVEL_COLOR, money, num } from "../lib/format";

const ORDER = [...LEVELS].reverse(); // Critical first

// One square per fraud in the test set, coloured by what VajrAI decided.
function EveryFraud({ counts }) {
  const canvas = useRef(null);
  useEffect(() => {
    const el = canvas.current;
    const total = ORDER.reduce((s, l) => s + counts[l], 0);
    const draw = () => {
      const width = el.parentElement.clientWidth;
      const pitch = width < 600 ? 8 : 11;
      const cols = Math.floor(width / pitch);
      const height = Math.ceil(total / cols) * pitch;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      el.width = width * dpr;
      el.height = height * dpr;
      el.style.height = `${height}px`;
      const ctx = el.getContext("2d");
      ctx.scale(dpr, dpr);
      let i = 0;
      ORDER.forEach((level) => {
        ctx.fillStyle = LEVEL_COLOR[level].dark;
        ctx.strokeStyle = "#a9c9c1";
        for (let k = 0; k < counts[level]; k += 1, i += 1) {
          const left = (i % cols) * pitch;
          const top = Math.floor(i / cols) * pitch;
          // A missed fraud is an empty square: nothing stopped it.
          if (level === "Low") ctx.strokeRect(left + 0.5, top + 0.5, pitch - 3, pitch - 3);
          else ctx.fillRect(left, top, pitch - 2, pitch - 2);
        }
      });
    };
    const observer = new ResizeObserver(draw);
    observer.observe(el.parentElement);
    draw();
    return () => observer.disconnect();
  }, [counts]);
  return (
    <div className="everyfraud">
      <canvas ref={canvas} role="img" aria-label={ORDER.map((l) => `${counts[l]} ${l}`).join(", ")} />
    </div>
  );
}

function Curve({ curve, field, threshold, title, value, color }) {
  const W = 480;
  const H = 150;
  const max = Math.max(...curve.map((c) => c[field]));
  const x = (t) => ((t - 1) / 98) * W;
  const y = (v) => H - (v / max) * (H - 10);
  const path = curve.map((c, i) => `${i ? "L" : "M"}${x(c.threshold).toFixed(1)} ${y(c[field]).toFixed(1)}`).join("");
  const here = curve[threshold - 1];
  return (
    <figure className="curve">
      <figcaption>{title}<b>{value(here)}</b></figcaption>
      <svg viewBox={`0 0 ${W} ${H + 4}`} preserveAspectRatio="none" aria-hidden="true">
        <path d={`${path}L${W} ${H}L0 ${H}Z`} fill={color} opacity="0.14" />
        <path d={path} fill="none" stroke={color} strokeWidth="2.5" vectorEffect="non-scaling-stroke" />
        <line x1={x(threshold)} x2={x(threshold)} y1="0" y2={H} stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      </svg>
    </figure>
  );
}

function RealResult() {
  const [cards, setCards] = useState(null);
  useEffect(() => {
    getCards().then(setCards).catch(() => {});
  }, []);
  if (!cards) return null;
  const t = cards.summary;
  const at = cards.curve[t.line - 1];
  return (
    <section className="panel real-result">
      <div>
        <p className="test-name">Test 1: real card payments</p>
        <h2>It held {at.frauds} of {t.frauds} real frauds, with {at.false_alarms} false alarms</h2>
        <p>
          Measured on {num(t.test)} real payments made after the ones it learned from. It still missed{" "}
          {t.frauds - at.frauds} frauds, so it supports an analyst and does not replace one.
        </p>
      </div>
      <a className="btn primary" href="#/cards">Open the real card test</a>
    </section>
  );
}

export default function Proof({ info, error, retry }) {
  const [threshold, setThreshold] = useState(57);
  if (!info) {
    return (
      <div className="page">
        <h1>Test results</h1>
        <p className="notice" role="status">
          <span>{error || "Loading the test results…"}</span>
          {error && <button type="button" className="btn small" onClick={retry}>Try again</button>}
        </p>
      </div>
    );
  }
  const s = info.summary;
  const here = info.curve[threshold - 1];
  const month = (d) => new Date(`${d}T00:00`).toLocaleDateString("en-GB", { month: "long", year: "numeric" });
  const weakest = [...info.by_category].sort((a, b) => a.held / a.frauds - b.held / b.frauds).slice(0, 3);
  const share = (a, b) => `${((a / b) * 100).toFixed(1)}%`;

  return (
    <div className="proof">
      <div className="page">
        <div className="page-head">
          <div>
            <h1>Three tests, two of them on real money</h1>
            <p>Each answers a different question. The limits are listed at the end.</p>
          </div>
        </div>
        <RealResult />
        <Decay />
      </div>
      <section className="stage proof-top">
        <div className="proof-inner">
          <p className="kicker">Test 3: the full card system, on simulated payments</p>
          <h1>{money(s.fraud_usd_held, 0)} of {money(s.fraud_usd, 0)} in fraud was held</h1>
          <p>
            Measured on all {num(s.transactions)} payments of the test set, {month(s.from)} to {month(s.to)},
            which the models never saw in training. Banks do not publish shops, places and accounts, so this
            test uses the Sparkov simulation. The <a href="#/cards">real card test</a> uses real ones. Each square below is one of the {num(s.frauds)} frauds.
          </p>
          <EveryFraud counts={s.frauds_by_level} />
          <ul className="legend">
            {ORDER.map((l) => (
              <li key={l}>
                <i className={l === "Low" ? "hollow" : ""} style={l === "Low" ? undefined : { background: LEVEL_COLOR[l].dark }} />
                <span><b>{num(s.frauds_by_level[l])}</b> {
                  { Critical: "frozen", High: "held for review", Medium: "asked for OTP", Low: "missed" }[l]
                }</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <div className="page">
        <dl className="figures">
          <div><dt>Frauds held</dt><dd>{share(s.frauds_held, s.frauds)}</dd></div>
          <div><dt>Fraud money held</dt><dd>{share(s.fraud_usd_held, s.fraud_usd)}</dd></div>
          <div><dt>Genuine payments held by mistake</dt><dd>{s.genuine_held}<small>of {num(s.genuine)}</small></dd></div>
          <div><dt>Alarms that were really fraud</dt><dd>{share(s.frauds_held, s.frauds_held + s.genuine_held)}</dd></div>
        </dl>

        <section className="panel alarm">
          <div>
            <h2>Move the alarm line</h2>
            <p>
              A lower line catches more fraud but bothers more honest customers. The team chose{" "}
              {Math.round(info.model_threshold)} on separate validation data, before looking at these results.
            </p>
            <label className="slider">
              <span>Fraud model raises an alarm at<b>{threshold}</b></span>
              <input type="range" min="1" max="99" value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} />
            </label>
            <p className="muted">
              At {threshold}: {money(s.fraud_usd - here.fraud_usd, 0)} of fraud gets past the model, and one
              alarm in {((here.frauds + here.false_alarms) / Math.max(1, here.false_alarms)).toFixed(1)} is false.
            </p>
          </div>
          <div className="curves">
            <Curve
              curve={info.curve} field="frauds" threshold={threshold} title="Frauds caught"
              value={(c) => `${num(c.frauds)} of ${num(s.frauds)}`} color={LEVEL_COLOR.Low.light}
            />
            <Curve
              curve={info.curve} field="false_alarms" threshold={threshold} title="False alarms"
              value={(c) => num(c.false_alarms)} color={LEVEL_COLOR.Critical.light}
            />
          </div>
        </section>

        <div className="two">
          <section className="panel">
            <h2>Share of frauds held, by type of purchase</h2>
            <ul className="catbars">
              {info.by_category.map((c) => (
                <li key={c.category}>
                  <span>{CATEGORY[c.category]}</span>
                  <span className="meter"><i style={{ width: `${(c.held / Math.max(1, c.frauds)) * 100}%` }} /></span>
                  <b>{Math.round((c.held / Math.max(1, c.frauds)) * 100)}%</b>
                  <small>{c.held} of {num(c.frauds)}</small>
                </li>
              ))}
            </ul>
          </section>
          <div className="stack">
          <section className="panel">
            <h2>How a payment becomes a decision</h2>
            <ol className="steps">
              <li><b>Describe it.</b> 26 features: amount, hour, distance, and how it compares with this account&apos;s last 30 days.</li>
              <li><b>Score it four ways.</b> A fraud model, an unusualness model, a speed check and a network check.</li>
              <li><b>Combine them.</b> A weighted score from 0 to 100, plus two rules that can only raise the alarm.</li>
              <li><b>Explain it.</b> SHAP finds what pushed the score. A language model only rewords that. It never decides.</li>
            </ol>
          </section>
          <section className="panel limits">
            <h2>What these numbers do not prove</h2>
            <ul>
              <li><b>The data is synthetic.</b> Sparkov simulates card payments, and simulated fraud follows simpler patterns than real criminals. Expect lower results at a real bank.</li>
              <li><b>Some frauds look ordinary.</b> {num(s.frauds_by_level.Low)} of them scored Low and went straight through. The weakest types are {weakest.map((c) => CATEGORY[c.category].toLowerCase()).join(", ")}.</li>
              <li><b>The network score is weak here.</b> Fraud in this data comes from stolen cards, not from suspicious receivers, so it only counts for 5%.</li>
              <li><b>The type of purchase matters a lot.</b> $300 of groceries can look like fraud where $300 of online shopping does not. See it on the risk terrain.</li>
            </ul>
          </section>
          </div>
        </div>
      </div>
    </div>
  );
}
