import { useRef, useState } from "react";
import StormMap from "../components/StormMap";
import { CATEGORY, money, num, when } from "../lib/format";
import { thunder } from "../lib/sound";
import { SPEEDS } from "../lib/useReplay";

const OUTCOME = { held: "Held", missed: "Slipped through", false: "False alarm" };

const count = (n) => `${n} ${n === 1 ? "payment" : "payments"}`;

export default function Storm({ replay, onOpen, onNavigate }) {
  const { info, error, playing, setPlaying, speed, setSpeed, tally, done, restart, subscribe, retry } = replay;
  const [sound, setSound] = useState(false);
  const mapArea = useRef(null);
  const lastThunder = useRef(0);

  const onStrike = () => {
    if (!sound || performance.now() - lastThunder.current < 700) return;
    lastThunder.current = performance.now();
    thunder();
  };

  const fraudSeen = tally.held + tally.missed;
  const oneIn = info ? Math.round(1 / info.real_fraud_share) : 0;

  return (
    <section className="stage storm">
      <StormMap dots={info?.dots} subscribe={subscribe} mapArea={mapArea} onStrike={onStrike} />

      <div className="storm-title">
        <h1>Every bolt is a fraud caught</h1>
        <p>
          {info ? num(info.stream_size) : "750"} card payments the models never saw in training, scored
          live as they fall. The map is drawn from the merchants themselves.
        </p>
      </div>

      <div className="storm-map" ref={mapArea}>
        {error && (
          <div className="stage-message" role="alert">
            <p>{error}</p>
            <button type="button" className="btn bolt" onClick={retry}>Try again</button>
          </div>
        )}
        {done && !error && (
          <div className="stage-message">
            <h2>{money(tally.heldUsd, 0)} held out of {money(tally.heldUsd + tally.missedUsd, 0)}</h2>
            <p>{tally.held} of {fraudSeen} frauds stopped, {tally.falseAlarms} genuine payments disturbed.</p>
            <div className="row">
              <button type="button" className="btn bolt" onClick={restart}>Play again</button>
              <button type="button" className="btn ghost" onClick={() => onNavigate("proof")}>See the full test results</button>
            </div>
          </div>
        )}
      </div>

      <aside className="feed" aria-label="Latest events">
        <div className="feed-head">
          <h2>{tally.clock ? when(tally.clock, true) : "Waiting for the first payment"}</h2>
          <div className="row">
            <button type="button" className="btn ghost small" onClick={() => setPlaying(!playing)} disabled={done}>
              {playing ? "Pause" : "Play"}
            </button>
            <label className="sr" htmlFor="speed">Replay speed</label>
            <select id="speed" className="dark-select" value={speed} onChange={(e) => setSpeed(e.target.value)}>
              {Object.keys(SPEEDS).map((s) => <option key={s}>{s}</option>)}
            </select>
            <button type="button" className="btn ghost small" aria-pressed={sound} onClick={() => setSound(!sound)}>
              {sound ? "Thunder on" : "Thunder off"}
            </button>
          </div>
        </div>
        <ul>
          {tally.notable.map((t) => (
            <li key={t.id}>
              <button type="button" className={`feed-item ${t.outcome}`} onClick={() => onOpen(t)}>
                <b>{money(t.amount)}</b>
                <span className="feed-outcome">{OUTCOME[t.outcome]}</span>
                <small>{CATEGORY[t.merchant_category]}, {t.city}, {t.state}</small>
              </button>
            </li>
          ))}
          {!tally.notable.length && <li className="feed-empty">Frauds and alarms appear here. Open one to see why.</li>}
        </ul>
      </aside>

      <dl className="hud">
        <div className="held"><dt>Fraud held</dt><dd>{money(tally.heldUsd, 0)}<small>{count(tally.held)}</small></dd></div>
        <div className="missed"><dt>Slipped through</dt><dd>{money(tally.missedUsd, 0)}<small>{count(tally.missed)}</small></dd></div>
        <div className="false"><dt>False alarms</dt><dd>{tally.falseAlarms}<small>of {num(tally.seen - fraudSeen)} genuine</small></dd></div>
        <div><dt>Payments scored</dt><dd>{num(tally.seen)}<small>of {num(info?.stream_size)}</small></dd></div>
      </dl>
      {info && (
        <p className="storm-note">
          A random sample with extra fraud added: 1 in {Math.round(1 / info.stream_fraud_share)} here,
          1 in {oneIn} in the full test set. The data is synthetic (Sparkov).
        </p>
      )}
    </section>
  );
}
